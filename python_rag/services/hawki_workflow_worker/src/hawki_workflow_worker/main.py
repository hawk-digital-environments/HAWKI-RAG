"""Process entrypoint for the Temporal workflow worker."""

from __future__ import annotations

import asyncio
import logging

from temporalio.client import Client
from temporalio.worker import Worker

from hawki_workflow_worker import model_warmup
from hawki_workflow_worker.settings import WorkflowWorkerSettings
from hawki_workflow_worker.workflows import (
    IngestSourceWorkflow,
    IngestTextWorkflow,
    DeleteManagedDocumentWorkflow,
)
from hawki_workflow_worker.workflows.model_warmup import ModelWarmupWorkflow


async def run_worker(settings: WorkflowWorkerSettings | None = None) -> None:
    """Connect to Temporal and run the deterministic workflow worker."""

    resolved_settings = settings or WorkflowWorkerSettings.from_environment()
    client = await Client.connect(
        resolved_settings.temporal_address,
        namespace=resolved_settings.temporal_namespace,
    )
    worker = Worker(
        client,
        task_queue=resolved_settings.workflow_task_queue,
        workflows=[
            IngestSourceWorkflow,
            IngestTextWorkflow,
            DeleteManagedDocumentWorkflow,
            ModelWarmupWorkflow,
        ],
        activities=[model_warmup.warm_model, model_warmup.warm_retrieval],
    )
    await model_warmup.bootstrap(client, resolved_settings.workflow_task_queue)
    await worker.run()


def main() -> None:
    """Configure process logging and run until the worker is stopped."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()


__all__ = ["main", "run_worker"]
