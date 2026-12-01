"""Document text extraction shared by reranker adapters."""

from typing import Any
import math

from hawki_rag_text.safety import strip_control_characters


def extract_rerank_documents(candidates: list[dict[str, Any]]) -> list[str]:
    """Extract one complete document per candidate in input order."""
    documents: list[str] = []
    for hit in candidates:
        payload = hit.get("payload") or {}
        text = (
            payload.get("snippet")
            or payload.get("content")
            or payload.get("title")
            or ""
        )
        documents.append(strip_control_characters(text))
    return documents


def response_scores(response: object, count: int) -> list[float]:
    """Require one finite score per input and restore the original input order."""
    from litellm.types.rerank import RerankResponse

    if not isinstance(response, RerankResponse) or response.results is None:
        raise ValueError("Expected a complete rerank response")
    scores: dict[int, float] = {}
    for result in response.results:
        index = result["index"]
        score = result["relevance_score"]
        if (
            type(index) is not int
            or not 0 <= index < count
            or index in scores
            or isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(score)
        ):
            raise ValueError("Invalid rerank index or score")
        scores[index] = float(score)
    if len(scores) != count:
        raise ValueError("Rerank response omitted candidates")
    return [scores[index] for index in range(count)]
