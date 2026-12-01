"""Cohere-compatible HTTP surface for the local reranking model."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import asynccontextmanager
import hmac
import logging
import os

from fastapi import FastAPI, Header, HTTPException
from hawki_rag_contracts.retrieval.rerank import (
    RerankRequest,
    RerankResponse,
    RerankResult,
)

from hawki_reranker.errors import InvalidRerankRequest
from hawki_reranker.model import LazyCrossEncoder, RerankingModel
from hawki_reranker.settings import RerankerSettings, load_settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _lifespan(application: FastAPI):
    model = application.state.reranking_model
    enabled = os.environ.get("HAWKI_RERANKER_PRELOAD", "").strip().lower()
    if enabled in {"1", "on", "true", "yes"} and isinstance(model, LazyCrossEncoder):
        try:
            await asyncio.to_thread(model.preload)
        except Exception as exc:
            logger.warning("Reranker preload failed (%s)", type(exc).__name__)
    yield


def create_app(
    *,
    settings: RerankerSettings | None = None,
    model_factory: Callable[[str], RerankingModel] = LazyCrossEncoder,
) -> FastAPI:
    active_settings = settings or load_settings()
    application = FastAPI(title="HAWKI Reranker", version="0.1.0", lifespan=_lifespan)
    application.state.reranking_model = model_factory(active_settings.model_name)

    @application.get("/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    @application.post("/v1/rerank", response_model=RerankResponse)
    def rerank(
        request: RerankRequest, authorization: str = Header(default="")
    ) -> RerankResponse:
        if active_settings.api_key and not hmac.compare_digest(
            authorization.encode(), ("Bearer " + active_settings.api_key).encode()
        ):
            raise HTTPException(401, "Invalid reranker credential")
        if request.model is not None and request.model != active_settings.model_name:
            raise HTTPException(422, "Configured reranker model unavailable")
        query = request.query.strip()
        documents = [str(document) for document in request.documents]
        if (
            not query
            or not documents
            or any(not document.strip() for document in documents)
        ):
            raise InvalidRerankRequest()

        pairs = [[query, document] for document in documents]
        scores = application.state.reranking_model.predict(pairs)
        ranked = sorted(
            enumerate(scores), key=lambda item: float(item[1]), reverse=True
        )
        limit = request.top_n or len(ranked)
        return RerankResponse(
            model=active_settings.model_name,
            results=[
                RerankResult(
                    index=index,
                    document=documents[index],
                    relevance_score=float(score),
                )
                for index, score in ranked[:limit]
            ],
        )

    return application


app = create_app()


def run() -> None:
    import uvicorn

    settings = load_settings()
    uvicorn.run("hawki_reranker.main:app", host=settings.host, port=settings.port)


__all__ = ["app", "create_app", "run"]
