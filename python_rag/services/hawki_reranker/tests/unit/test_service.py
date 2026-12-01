"""HTTP and lazy-loading contracts for the standalone reranker service."""

from __future__ import annotations

from typing import Any
import pytest

from hawki_rag_contracts.retrieval.rerank import RerankRequest as ContractRerankRequest
from hawki_reranker import main
from hawki_reranker.schemas import RerankRequest as ServiceRerankRequest
from hawki_reranker.settings import RerankerSettings

create_app = main.create_app


class FakeModel:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self.calls: list[list[list[str]]] = []

    def predict(self, pairs: list[list[str]]) -> list[float]:
        self.calls.append(pairs)
        return [0.2, 0.9, 0.4]


def test_service_reexports_the_canonical_reranker_contract() -> None:
    assert ServiceRerankRequest is ContractRerankRequest
    assert main.RerankRequest is ContractRerankRequest


def test_health_does_not_invoke_the_model(
    asgi_test_client_class: type[Any],
) -> None:
    model = FakeModel("test-model")
    app = create_app(
        settings=RerankerSettings(model_name="test-model"),
        model_factory=lambda _name: model,
    )

    response = asgi_test_client_class(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert model.calls == []


def test_preload_runs_synthetic_inference_when_enabled(
    monkeypatch, asgi_test_client_class
):
    calls = []

    class Model(main.LazyCrossEncoder):
        def predict(self, pairs):
            calls.extend(pairs)
            return [0.7]

    monkeypatch.setenv("HAWKI_RERANKER_PRELOAD", "true")
    response = asgi_test_client_class(create_app(model_factory=Model)).get("/health")
    assert response.json() == {"ok": True}
    assert calls == [["warmup query", "warmup document"]]


def test_rerank_preserves_document_indices_and_applies_top_n(
    asgi_test_client_class: type[Any],
) -> None:
    model = FakeModel("test-model")
    app = create_app(
        settings=RerankerSettings(model_name="test-model"),
        model_factory=lambda _name: model,
    )

    response = asgi_test_client_class(app).post(
        "/v1/rerank",
        json={
            "query": "authorization",
            "documents": ["first", "best", "middle"],
            "top_n": 2,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "model": "test-model",
        "results": [
            {"index": 1, "document": "best", "relevance_score": 0.9},
            {"index": 2, "document": "middle", "relevance_score": 0.4},
        ],
    }
    assert model.calls == [
        [
            ["authorization", "first"],
            ["authorization", "best"],
            ["authorization", "middle"],
        ]
    ]


def test_whitespace_only_content_returns_a_client_error(
    asgi_test_client_class: type[Any],
) -> None:
    app = create_app(
        settings=RerankerSettings(model_name="test-model"),
        model_factory=FakeModel,
    )

    response = asgi_test_client_class(app).post(
        "/v1/rerank",
        json={"query": "question", "documents": ["  "]},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "query and documents are required"}


@pytest.mark.parametrize(
    "key,model,status",
    [
        ("valid", "test-model", 200),
        ("wrong", "test-model", 401),
        ("valid", "missing", 422),
    ],
)
def test_model_and_credential_are_checked_before_inference(
    asgi_test_client_class, key, model, status
):
    class OneModel(FakeModel):
        def predict(self, pairs):
            self.calls.append(pairs)
            return [0.9] * len(pairs)

    instance = OneModel("test-model")
    app = create_app(
        settings=RerankerSettings(model_name="test-model", api_key="valid"),
        model_factory=lambda _: instance,
    )
    response = asgi_test_client_class(app).post(
        "/v1/rerank",
        headers={"Authorization": "Bearer " + key},
        json={"query": "readiness", "documents": ["fixture"], "model": model},
    )
    assert response.status_code == status
    assert bool(instance.calls) == (status == 200)
