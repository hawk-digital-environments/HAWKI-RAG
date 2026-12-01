import asyncio
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from temporalio.client import ScheduleAlreadyRunningError

from hawki_workflow_worker import model_warmup
from hawki_workflow_worker.workflows import model_warmup as workflow_module


def test_enabled_model_warmup_runs_only_configured_kinds(monkeypatch):
    monkeypatch.setenv("MODEL_WARMUP_ENABLED", "true")
    monkeypatch.setenv("MODEL_WARMUP_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_EMBED_MODEL", "bge-m3")
    monkeypatch.setenv("MODEL_WARMUP_INCLUDE_VISION", "false")
    monkeypatch.setenv("OLLAMA_VISION_MODEL", "vision")
    infer = Mock()
    monkeypatch.setattr(model_warmup, "_infer", infer)
    assert asyncio.run(model_warmup.warm_model("embed"))["status"] == "ok"
    assert asyncio.run(model_warmup.warm_model("vision"))["status"] == "skipped"
    monkeypatch.setenv("MODEL_WARMUP_ENABLED", "false")
    assert asyncio.run(model_warmup.warm_model("embed"))["status"] == "skipped"
    infer.assert_called_once_with("ollama", "embed", "bge-m3")


def test_bootstrap_updates_existing_schedule_and_starts_once(monkeypatch):
    monkeypatch.setattr(
        model_warmup, "configured_models", lambda: ("ollama", {"embed": "model"})
    )
    client = Mock(
        create_schedule=AsyncMock(side_effect=ScheduleAlreadyRunningError()),
        start_workflow=AsyncMock(),
    )
    handle = client.get_schedule_handle.return_value
    handle.update = AsyncMock()
    asyncio.run(model_warmup.bootstrap(client, "workflow-queue"))
    client.create_schedule.assert_awaited_once()
    handle.update.assert_awaited_once()
    client.start_workflow.assert_awaited_once()
    assert client.start_workflow.await_args.args == (
        "RawkiModelWarmupWorkflow",
        ["embed"],
    )
    assert client.start_workflow.await_args.kwargs["task_queue"] == "workflow-queue"


def test_workflow_runs_models_in_input_order(monkeypatch):
    execute = AsyncMock(
        side_effect=[{"status": "ok"}, {"status": "skipped"}, {"status": "ok"}]
    )
    monkeypatch.setattr(workflow_module.workflow, "execute_activity", execute)
    result = asyncio.run(
        workflow_module.ModelWarmupWorkflow().run(["chat", "embed", "retrieval"])
    )
    assert [call.args for call in execute.await_args_list] == [
        ("rawki_warm_model", "chat"),
        ("rawki_warm_model", "embed"),
        ("rawki_warm_retrieval", "retrieval"),
    ]
    assert result == [{"status": "ok"}, {"status": "skipped"}, {"status": "ok"}]


@pytest.mark.parametrize("status", [200, 302, 401])
def test_retrieval_warmup_uses_logical_dataset_and_reloads_service_jwt(
    monkeypatch, tmp_path, status
):
    credential = tmp_path / "warmup.jwt"
    credential.write_text("jwt.first.signature\n")
    monkeypatch.setenv("MODEL_WARMUP_ENABLED", "true")
    monkeypatch.setenv("MODEL_WARMUP_DATASET_ID", "approved-dataset")
    monkeypatch.setenv("MODEL_WARMUP_SERVICE_JWT_FILE", str(credential))
    monkeypatch.setenv("MODEL_WARMUP_QUERY", "Find a handbook entry")
    session = MagicMock()
    session.__enter__.return_value = session
    session.post.return_value = Mock(status_code=status, json=lambda: {"ok": True})
    monkeypatch.setattr(model_warmup.requests, "Session", lambda: session)

    if status == 200:
        assert asyncio.run(model_warmup.warm_retrieval("retrieval"))["status"] == "ok"
        credential.write_text("jwt.second.signature\n")
        assert asyncio.run(model_warmup.warm_retrieval("retrieval"))["status"] == "ok"
        assert session.post.call_args.kwargs["headers"] == {
            "Authorization": "Bearer jwt.second.signature"
        }
    else:
        with pytest.raises(RuntimeError, match="Retrieval warmup failed"):
            asyncio.run(model_warmup.warm_retrieval("retrieval"))
        session.post.assert_called_once()
    assert session.trust_env is False
    assert session.post.call_args.args == ("http://rag_backend/v1/query",)
    assert session.post.call_args.kwargs["allow_redirects"] is False
    assert session.post.call_args.kwargs["json"] == {
        "dataset_id": "approved-dataset",
        "query": "Find a handbook entry",
        "top_k": 1,
        "fast_mode": True,
        "generate": False,
    }
