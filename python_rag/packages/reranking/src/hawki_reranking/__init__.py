"""Reusable synchronous reranking clients; no service dependencies."""

import os

# SDK import must work without contacting the price-map service.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
