"""Warm configured inference models sequentially on the workflow queue."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

# The headless workflow uses a different input contract from the source branch.
WORKFLOW_NAME = "RawkiModelWarmupWorkflow"
ACTIVITY_NAME = "rawki_warm_model"
RETRIEVAL_ACTIVITY_NAME = "rawki_warm_retrieval"


@workflow.defn(name=WORKFLOW_NAME)
class ModelWarmupWorkflow:
    @workflow.run
    async def run(self, kinds: list[str]) -> list[dict[str, str]]:
        results = []
        for kind in kinds:
            name = RETRIEVAL_ACTIVITY_NAME if kind == "retrieval" else ACTIVITY_NAME
            result = await workflow.execute_activity(
                name,
                kind,
                start_to_close_timeout=timedelta(minutes=10),
                schedule_to_close_timeout=timedelta(minutes=15),
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=15),
                    maximum_interval=timedelta(minutes=5),
                    maximum_attempts=3,
                ),
            )
            results.append(result)
        return results
