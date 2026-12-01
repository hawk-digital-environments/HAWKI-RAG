"""Optional startup and daily inference for deployment-configured models."""

import asyncio
import logging
from datetime import timedelta
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from temporalio import activity
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
    ScheduleUpdate,
    ScheduleUpdateInput,
)

from hawki_model_providers.configuration import (
    ProviderModelSelection,
    configure_provider_models,
)
from hawki_model_providers.factory import create_model_provider

from hawki_workflow_worker.settings import _environment_value
from hawki_workflow_worker.workflows.model_warmup import (
    ACTIVITY_NAME,
    RETRIEVAL_ACTIVITY_NAME,
    WORKFLOW_NAME,
)

_SCHEDULE_ID = "rawki-model-warmup"
_RPC_TIMEOUT = timedelta(seconds=10)
_PROMPT = "Reply with OK."
_MODEL_SETTINGS = {
    "ollama": {
        "embed": "OLLAMA_EMBED_MODEL",
        "chat": "OLLAMA_RAG_MODEL",
        "vision": "OLLAMA_VISION_MODEL",
    },
    "litellm": {
        "embed": "LITELLM_EMBED_MODEL",
        "chat": "LITELLM_CHAT_MODEL",
        "vision": "LITELLM_VISION_MODEL",
    },
}
_MODEL_FIELDS = {
    "embed": "embedding_model",
    "chat": "chat_model",
    "vision": "vision_model",
}
_TRUE_VALUES = {"1", "on", "true", "yes"}
logger = logging.getLogger(__name__)


def _enabled() -> bool:
    return _environment_value("MODEL_WARMUP_ENABLED", "false").lower() in _TRUE_VALUES


def configured_models() -> tuple[str, dict[str, str]]:
    """Use explicit operator settings, including when a schedule already exists."""
    if not _enabled():
        return "", {}
    provider = _environment_value("MODEL_WARMUP_PROVIDER", "ollama").lower()
    if provider not in _MODEL_SETTINGS:
        raise ValueError("MODEL_WARMUP_PROVIDER must be ollama or litellm")
    include_vision = (
        _environment_value("MODEL_WARMUP_INCLUDE_VISION", "true").lower()
        in _TRUE_VALUES
    )
    models = {
        kind: value
        for kind, setting in _MODEL_SETTINGS[provider].items()
        if (kind != "vision" or include_vision)
        and (value := _environment_value(setting, ""))
    }
    return provider, models


def _retrieval_settings() -> tuple[str, Path] | None:
    if not _enabled():
        return None
    dataset = _environment_value("MODEL_WARMUP_DATASET_ID", "")
    credential = _environment_value("MODEL_WARMUP_SERVICE_JWT_FILE", "")
    if bool(dataset) != bool(credential):
        raise ValueError("Warmup requires both a dataset ID and a service JWT file")
    return (dataset, Path(credential)) if dataset else None


def _query(dataset: str, credential: Path) -> None:
    base_url = _environment_value("MODEL_WARMUP_API_URL", "http://rag_backend").rstrip(
        "/"
    )
    url = urlsplit(base_url)
    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username is not None
        or url.password is not None
        or url.query
        or url.fragment
    ):
        raise ValueError("Warmup requires an HTTP(S) backend URL")
    with credential.open(encoding="utf-8") as stream:
        token = stream.read(8193).strip()
    if len(token) > 8192 or not re.fullmatch(
        r"[\w-]+\.[\w-]+\.[\w-]+", token, re.ASCII
    ):
        raise ValueError("Warmup credential file must contain one service JWT")
    with requests.Session() as session:
        session.trust_env = False
        response = session.post(
            base_url + "/v1/query",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "dataset_id": dataset,
                "query": _environment_value(
                    "MODEL_WARMUP_QUERY", "Show an example from the handbook."
                ),
                "generate": False,
                "fast_mode": True,
                "top_k": 1,
            },
            timeout=(3, 60),
            allow_redirects=False,
        )
    if not 200 <= response.status_code < 300 or response.json().get("ok") is not True:
        raise RuntimeError("Authorized warmup query failed")


@activity.defn(name=RETRIEVAL_ACTIVITY_NAME)
async def warm_retrieval(kind: str) -> dict[str, str]:
    """Use FastAPI's public logical dataset contract with a provisioned service JWT."""
    try:
        settings = _retrieval_settings()
        if settings is None:
            return {"kind": kind, "status": "skipped"}
        await asyncio.to_thread(_query, *settings)
    except Exception as exc:
        raise RuntimeError(f"Retrieval warmup failed ({type(exc).__name__})") from None
    return {"kind": kind, "status": "ok"}


def _infer(provider_name: str, kind: str, model: str) -> None:
    provider = create_model_provider(provider_name)
    selection = ProviderModelSelection(**{_MODEL_FIELDS[kind]: model})
    configure_provider_models(provider, selection)
    if kind == "embed":
        result = provider.embed(_PROMPT)
    elif kind == "vision":
        result = provider.vision_chat(_PROMPT, "OK?")
    else:
        result = provider.chat(_PROMPT, [{"role": "user", "content": "OK?"}])
    if not result:
        raise RuntimeError("Warmup inference returned an empty response")


@activity.defn(name=ACTIVITY_NAME)
async def warm_model(kind: str) -> dict[str, str]:
    """Run synthetic inference only for models currently enabled on this worker."""
    provider, models = configured_models()
    model = models.get(kind)
    if not model:
        return {"kind": kind, "status": "skipped"}
    try:
        await asyncio.to_thread(_infer, provider, kind, model)
    except Exception as exc:
        raise RuntimeError(f"Warmup {kind} failed ({type(exc).__name__})") from None
    return {"kind": kind, "status": "ok"}


async def bootstrap(client: Client, task_queue: str) -> None:
    """Reconcile the daily schedule and submit one run using bounded RPCs."""
    try:
        _, models = configured_models()
        kinds = list(models)
        if _retrieval_settings() is not None:
            kinds.append("retrieval")
        if not kinds:
            return
        schedule = Schedule(
            action=ScheduleActionStartWorkflow(
                WORKFLOW_NAME, kinds, id=_SCHEDULE_ID, task_queue=task_queue
            ),
            spec=ScheduleSpec(
                cron_expressions=[
                    _environment_value("MODEL_WARMUP_SCHEDULE_CRON", "0 6 * * *")
                ],
                time_zone_name=_environment_value(
                    "MODEL_WARMUP_SCHEDULE_TZ", "Europe/Berlin"
                ),
            ),
            policy=SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP),
        )
        try:
            await client.create_schedule(
                _SCHEDULE_ID, schedule, rpc_timeout=_RPC_TIMEOUT
            )
        except ScheduleAlreadyRunningError:

            def update(existing: ScheduleUpdateInput) -> ScheduleUpdate:
                schedule.state = existing.description.schedule.state
                return ScheduleUpdate(schedule=schedule)

            await client.get_schedule_handle(_SCHEDULE_ID).update(
                update, rpc_timeout=_RPC_TIMEOUT
            )
        await client.start_workflow(
            WORKFLOW_NAME,
            kinds,
            id=f"{_SCHEDULE_ID}-startup-{uuid4().hex}",
            task_queue=task_queue,
            rpc_timeout=_RPC_TIMEOUT,
        )
    except Exception as exc:
        logger.warning("Model warmup setup failed (%s)", type(exc).__name__)
