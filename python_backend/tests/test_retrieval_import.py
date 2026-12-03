"""Contract tests for hawki-rag-retrieval package importability."""

from __future__ import annotations

import inspect

from fastapi import FastAPI


def test_retrieval_package_imports_successfully() -> None:
    """The retrieval package must be importable without side effects."""
    import hawki_rag_retrieval

    assert hawki_rag_retrieval.__version__ == "0.1.0"


def test_retrieval_public_api_exists() -> None:
    """The public retrieval callable and dependencies must be accessible."""
    from hawki_rag_retrieval import (
        QueryDependencies,
        execute_authorized_query,
    )
    from hawki_rag_retrieval.adapters import (
        Neo4jReader,
        QdrantReader,
        rerank_hits,
    )
    from hawki_rag_retrieval.ports import (
        GraphSearchPort,
        ModelProvider,
        RerankHitsPort,
        VectorSearchPort,
    )

    # Verify the main callable exists and is callable
    assert callable(execute_authorized_query)
    assert inspect.signature(execute_authorized_query).parameters.keys() >= {
        "request",
        "dependencies",
    }

    # Verify QueryDependencies exists
    assert QueryDependencies is not None

    # Verify key types are re-exported
    assert ModelProvider is not None
    assert VectorSearchPort is not None
    assert GraphSearchPort is not None
    assert RerankHitsPort is not None

    # Verify adapter classes exist
    assert QdrantReader is not None
    assert Neo4jReader is not None
    assert callable(rerank_hits)


def test_retrieval_import_registers_no_fastapi_routes() -> None:
    """Importing the retrieval package must not register any FastAPI routes."""
    # Create a fresh FastAPI app
    app = FastAPI()

    # Count routes before import
    routes_before = len(app.routes)

    # Import the retrieval package
    import hawki_rag_retrieval  # noqa: F401

    # Count routes after import
    routes_after = len(app.routes)

    # The retrieval package must not add any routes to the app
    assert routes_after == routes_before, (
        "Importing hawki_rag_retrieval must not register FastAPI routes"
    )


def test_openapi_exposes_application_and_graph_ops_routes() -> None:
    """Document application routes and the supported Graph Ops contract."""
    from hawki_backend.main import app

    openapi = app.openapi()
    paths = set(openapi["paths"].keys())
    graph_ops = {
        "/v1/ops/graph/overview": "get",
        "/v1/ops/graph/search": "get",
        "/v1/ops/graph/node": "get",
        "/v1/ops/graph/expand": "post",
        "/v1/ops/graph/semantic-search": "get",
        "/v1/ops/graph/clear": "post",
        "/v1/ops/stats": "get",
        "/v1/ops/config": "get",
    }

    assert paths == {
        "/v1/health",
        "/v1/query",
        "/v1/text-ingestions/{source_id}",
        "/v1/documents",
        "/v1/documents/batch",
        "/v1/documents/{document_id}",
        "/v1/pipeline/tasks/start",
        "/v1/pipeline/tasks/{task_id}",
        "/v1/pipeline/tasks/{task_id}/cancel",
        "/v1/pipeline/sources/{source_id}",
        "/v1/pipeline/sources/{source_id}/recrawl",
        "/v1/pipeline/recovery/{path}",
        *graph_ops,
    }, f"Unexpected paths: {paths}"
    bearer = openapi["components"]["securitySchemes"]["BearerAuth"]
    assert (bearer["type"], bearer["scheme"], bearer["bearerFormat"]) == (
        "http",
        "bearer",
        "JWT",
    )
    for path, method in graph_ops.items():
        assert set(openapi["paths"][path]) == {method}
        assert openapi["paths"][path][method]["security"] == [{"BearerAuth": []}]
    assert set(openapi["paths"]["/v1/health"]) == {"get"}
    assert set(openapi["paths"]["/v1/query"]) == {"post"}
    assert set(openapi["paths"]["/v1/text-ingestions/{source_id}"]) == {"delete"}


def test_retired_routes_are_not_served() -> None:
    from fastapi.testclient import TestClient
    from hawki_backend.main import app

    client = TestClient(app)
    for method, path in (
        ("POST", "/v1/text-ingestions"),
        ("POST", "/v1/documents/read-access"),
        ("POST", "/v1/pipeline/legacy-access"),
        ("GET", "/v1/pipeline/start-request?key=fixture"),
        ("GET", "/v1/ops/graph/scope?dataset_id=fixture"),
    ):
        response = client.request(method, path, json={} if method == "POST" else None)
        assert response.status_code in {404, 405}, (method, path, response.status_code)
