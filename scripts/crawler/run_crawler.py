"""Execute a saved CustomCrawler task and import its completed Markdown into RAWKI."""

from __future__ import annotations

import argparse
import base64
import contextlib
import fcntl
import json
import os
import re
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from crawler_contract import (
    Endpoint,
    ImportFailure,
    artifact,
    digest,
    external_job_directory,
    check_shared_file,
    identifier,
    poll,
    profile_config,
    select,
    select_pages,
)

# Direct script execution adds only this file's directory to the import path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.local_api_client import ServiceTokenError, api_url, service_headers  # noqa: E402

STATE = Path(__file__).resolve().parents[2] / ".local-runtime" / "crawler-imports"


def arguments(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--profile", help="Saved profile ID or name (required to start).")
    cli.add_argument("--task", help="Saved task ID or exact name within the profile.")
    cli.add_argument(
        "--dataset-id", help="Active RAWKI destination dataset (required for import)."
    )
    cli.add_argument(
        "--job-id",
        help="Resume a recorded run or import a completed external job (use --profile for its scope).",
    )
    cli.add_argument(
        "--crawl-only",
        action="store_true",
        help="Wait for the crawl without contacting RAWKI.",
    )
    cli.add_argument(
        "--dry-run",
        action="store_true",
        help="Check selection, connectivity and applicable grants without starting work.",
    )
    cli.add_argument(
        "--wait", action="store_true", help="Poll RAWKI tasks until indexed."
    )
    cli.add_argument(
        "--max-import-pages",
        type=int,
        help="Cap distinct selected pages after filtering (crawler settings are preserved).",
    )
    cli.add_argument(
        "--require-pages",
        type=int,
        help="Minimum selected pages before any submission (default 1).",
    )
    cli.add_argument(
        "--exclude-seed",
        action="store_true",
        default=None,
        help="Exclude the starting URL and its redirect target.",
    )
    cli.add_argument(
        "--list-profiles",
        action="store_true",
        help="Show live profile IDs and their saved tasks.",
    )
    cli.add_argument(
        "--timeout",
        type=int,
        default=3600,
        help="Polling deadline in seconds per crawl or RAWKI task (default 3600).",
    )
    a = cli.parse_args(argv)
    if a.list_profiles:
        if any(
            (
                a.profile,
                a.task,
                a.job_id,
                a.dataset_id,
                a.wait,
                a.crawl_only,
                a.max_import_pages is not None,
                a.require_pages is not None,
                a.exclude_seed,
            )
        ):
            cli.error("--list-profiles is a standalone action")
        return a
    if not a.job_id and not a.profile:
        cli.error("specify --profile or --job-id")
    if not a.crawl_only and not a.dataset_id:
        cli.error("--dataset-id is required for import")
    if a.crawl_only and any(
        (
            a.wait,
            a.dataset_id,
            a.require_pages is not None,
            a.max_import_pages is not None,
            a.exclude_seed,
        )
    ):
        cli.error("--crawl-only cannot be combined with import options")
    if (
        a.timeout <= 0
        or a.max_import_pages is not None
        and a.max_import_pages < 1
        or a.require_pages is not None
        and a.require_pages < 0
    ):
        cli.error("invalid polling or page limit")
    if a.dataset_id:
        identifier(a.dataset_id)
    if a.job_id:
        identifier(a.job_id)
    return a


def save(path: Path, state: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        try:
            json.dump(state, out, sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


@contextlib.contextmanager
def run_lock():
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if STATE.is_symlink() or STATE.stat().st_mode & 0o077:
        raise ImportFailure(
            "The crawler run-state directory must be private (mode 0700)."
        )
    with (STATE / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ImportFailure(
                "Another import is using this run-state directory."
            ) from None
        yield


def crawler_endpoint() -> Endpoint:
    base = os.getenv("EXTERNAL_SCRAPER_URL") or os.getenv("CUSTOM_CRAWLER_URL")
    if not base:
        raise ImportFailure("Set EXTERNAL_SCRAPER_URL to the crawler HTTP(S) endpoint.")
    token = os.getenv("EXTERNAL_SCRAPER_TOKEN")
    return Endpoint(
        base,
        "CustomCrawler",
        lambda: {"Authorization": "Bearer " + token} if token else {},
    )


class Destination:
    """Bind renewable JWTs to one client and tenant. RAWKI authenticates every request."""

    def __init__(self, dataset: str):
        self.dataset = dataset
        self.identity = None
        self.check_existing_query_grant = False
        self.api = Endpoint(api_url(), "RAWKI", self.headers)
        grant = self.api.request("POST", f"/datasets/{dataset}/ingest-grants/self", {})
        if (
            grant.get("success") is not True
            or grant.get("replayed") is not True
            or grant.get("dataset_id") != dataset
            or grant.get("ingest_access", {}).get("granted") is not True
        ):
            raise ImportFailure(
                "RAWKI did not confirm an existing dataset ingest grant."
            )
        # Document lists silently omit inaccessible datasets. An empty list cannot
        # distinguish an empty destination from a missing query grant.
        visible = self.api.request("GET", "/query/datasets")["datasets"]
        if not any(row["dataset_id"] == dataset for row in visible):
            # A new collection may not exist yet. For a service token without
            # management scope this route can only confirm an existing grant.
            self.check_existing_query_grant = True
            grant = self.api.request(
                "POST", f"/datasets/{dataset}/query-grants/self", {}
            )
            if (
                grant.get("dataset_id") != dataset
                or grant.get("query_access", {}).get("granted") is not True
            ):
                raise ImportFailure("RAWKI did not confirm the dataset query grant.")
            self.check_existing_query_grant = False

    def headers(self) -> dict:
        try:
            headers = service_headers("ingest")
        except ServiceTokenError as exc:
            raise ImportFailure(str(exc)) from None
        try:
            jwt = headers["Authorization"].split()[1].split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(jwt + "=" * (-len(jwt) % 4)))
            tenant = claims[os.getenv("RAG_BACKEND_AUTH_TENANT_CLAIM", "tenant_id")]
            if (
                self.check_existing_query_grant
                and "rag:datasets:manage" in claims["scope"].split()
            ):
                raise ImportFailure(
                    "Cannot confirm visibility of this dataset. Use an ingest/query-only JWT with existing grants."
                )
            identity = digest(
                [
                    claims["iss"],
                    claims["sub"],
                    claims.get("azp") or claims["client_id"],
                    tenant,
                ]
            )
        except (KeyError, IndexError, ValueError, TypeError):
            raise ImportFailure("Invalid local service JWT identity.") from None
        if self.identity is not None and identity != self.identity:
            raise ImportFailure("Service JWT renewal changed the import principal.")
        self.identity = identity
        return headers

    def documents(self, limit, q="") -> list:
        params = urlencode(dict(dataset_id=self.dataset, limit=limit, q=q))
        result = self.api.request("GET", "/documents?" + params)
        if result.get("success") is not True or not isinstance(
            result.get("documents"), list
        ):
            raise ImportFailure("Invalid RAWKI document list.")
        return result["documents"]

    def current(self, url, stem):
        rows = self.documents(250, url[:255])
        matches = [
            r
            for r in rows
            if r.get("dataset_id") == self.dataset and r.get("source_url") == url
        ]
        if len(rows) >= 250 or len(matches) > 1:
            raise ImportFailure("Document lookup is ambiguous or truncated.")
        if matches and matches[0].get("original_filename") != stem + ".md":
            raise ImportFailure(
                "The source URL already belongs to a different document."
            )
        return matches[0] if matches else None

    def verify_receipt(
        self, receipt: dict, url: str, checksum: str, *, indexed: bool = False
    ) -> None:
        doc_id = identifier(receipt["document_id"])
        doc = self.api.request("GET", "/documents/" + doc_id)["document"]
        if (
            doc.get("document_id") != doc_id
            or doc.get("dataset_id") != self.dataset
            or doc.get("source_url") != url
            or doc.get("latest_task_id") != receipt["task_id"]
            or doc.get("status") not in {"processing", "indexed", "pending"}
        ):
            raise ImportFailure(
                "The recorded document is unavailable, failed or superseded."
            )
        if (
            doc.get("status") == "indexed"
            and doc.get("source_checksum_sha256") != checksum
        ):
            raise ImportFailure(
                "The published document checksum differs from the selected page."
            )
        if indexed and doc.get("status") != "indexed":
            raise ImportFailure("Task completed without a matching indexed document.")

    def wait(self, task, timeout):
        def fetch():
            row = self.api.request("GET", "/pipeline/tasks/" + identifier(task))["task"]
            if (
                row.get("task_id") != task
                or row.get("dataset_id") != self.dataset
                or row.get("owner") != "managed"
            ):
                raise ImportFailure("Indexing task identity mismatch.")
            return row

        poll(fetch, timeout, crawler=False)


def submit_page(dest, job, state, path, url, row, text, wait_timeout):
    identity = digest([dest.dataset, url])
    stem = "crawler-" + identity
    receipts = state["pages"]
    saved = receipts.get(identity, {})
    if saved.get("task_id"):
        dest.verify_receipt(saved, url, row["content_hash"])
        return saved, False
    metadata = {
        "source_type": "crawler",
        "crawler_job_id": job,
        "crawled_at": row["fetched_at"],
    }
    if state["submitted_here"]:
        metadata.update(crawler_profile=state["profile"], crawler_task=state["task"])
    fetched = datetime.fromisoformat(row["fetched_at"])
    if fetched.tzinfo is None:
        fetched = fetched.replace(
            tzinfo=timezone.utc
        )  # RAWKI's convention for naive timestamps.
    body = dict(
        dataset_id=dest.dataset,
        external_document_id=stem,
        source_url=url,
        text=text,
        content_format="markdown",
        graph=False,
        metadata=metadata,
        source_updated_at=row["fetched_at"],
        display_name=(row.get("title") or url)[:255],
    )
    if not saved:
        current = dest.current(url, stem)
        doc_id = identifier(current["document_id"]) if current else None
        if current and current.get("status") not in {"indexed", "failed"}:
            raise ImportFailure(
                "The existing document is changing. Resume after its pending operation finishes."
            )
        if current and current.get("source_checksum_sha256") == row["content_hash"]:
            if current.get("status") == "failed":
                raise ImportFailure("The matching RAWKI document has failed indexing.")
            receipt = {
                "document_id": doc_id,
                "task_id": identifier(current["latest_task_id"]),
            }
            receipts[identity] = receipt
            save(path, state)
            return receipt, False
        if current and current.get("source_updated_at"):
            if fetched <= datetime.fromisoformat(current["source_updated_at"]):
                raise ImportFailure(
                    "An equal or newer version of this URL has already been published."
                )
        # The create key also fences competing crawls of this URL for the same service.
        # A replacement is a distinct immutable request against the returned document ID.
        key = (
            stem
            if not doc_id
            else "crawler-update-" + digest([doc_id, job, row["content_hash"]])
        )
        saved = receipts[identity] = {"target": doc_id, "key": key}
        save(path, state)
    doc_id = saved["target"]
    target = "/documents/" + identifier(doc_id) if doc_id else "/documents"
    deadline = time.monotonic() + wait_timeout
    while True:
        reply = dest.api.request(
            "PUT" if doc_id else "POST", target, body, key=saved["key"]
        )
        document = reply["document"]
        if (
            reply.get("success") is not True
            or document.get("dataset_id") != dest.dataset
            or doc_id
            and document.get("document_id") != doc_id
        ):
            raise ImportFailure("RAWKI document receipt mismatch.")
        operation = reply["operation"]
        if operation.get("status") != "pending" or not doc_id:
            break
        operation_id = identifier(operation["operation_id"])
        if operation_id != saved.get("operation_id", operation_id):
            raise ImportFailure("Pending replacement operation ID changed.")
        if "operation_id" not in saved:
            saved["operation_id"] = operation_id
            save(path, state)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ImportFailure(
                "Replacement is pending. Resume this job to reconcile the same PUT."
            )
        time.sleep(min(2, remaining))
    if operation.get("status") != "accepted":
        raise ImportFailure(
            "RAWKI did not accept this revision (it may be older than the stored version)."
        )
    saved.update(
        document_id=identifier(document["document_id"]),
        task_id=identifier(reply["pipeline"]["task_id"]),
        job_id=identifier(reply["pipeline"]["job_id"]),
        source_id=identifier(reply["pipeline"]["source_id"]),
    )
    save(path, state)
    return saved, True


def catalog(client):
    profiles = client.request("GET", "/ui/api/profiles")["profiles"]
    tasks = client.request("GET", "/ui/api/tasks")
    if not isinstance(profiles, list) or not isinstance(tasks["tasks"], list):
        raise ImportFailure("Invalid crawler catalog.")
    return profiles, tasks


def resolve_run(a, profiles, tasks, client, job, state):
    selector = a.profile or state.get("profile")
    untracked = bool(a.job_id and not state)
    if untracked:
        # UI IDs suggest an import scope. Neither registry nor manifest attests a task.
        if a.task:
            raise ImportFailure("An unrecorded job has no verifiable task ID.")
        if not selector:
            match = re.fullmatch(r"([A-Za-z0-9._-]+)_[0-9]{13}", job)
            if not match:
                raise ImportFailure("Supply --profile to scope this unrecorded job.")
            selector = match[1]
    entries = [dict(row, display=row["profile"].get("name")) for row in profiles]
    profile = profile_config(select(entries, selector, ("name", "display"), "profile"))
    selected = None
    if not a.job_id:
        available = [t for t in tasks["tasks"] if t["profileId"] == profile.name]
        manual = "manual-" + profile.name
        if (
            (not available or a.task == manual)
            and manual not in {t["id"] for t in available}
            and manual not in tasks.get("deletedTaskIds", [])
        ):
            available.append({"id": manual, "name": profile.name + " Manual Crawl"})
        selected = select(available, a.task, ("id", "name"), "task")
    task = state.get("task") or (identifier(selected["id"]) if selected else None)
    if state and a.task and a.task not in (task, state.get("task_name")):
        raise ImportFailure("Task differs from the saved run.")
    scope = digest(
        [profile.config["url"], profile.allowed, profile.forbidden, profile.patterns]
    )
    if state and (profile.name != state["profile"] or scope != state["scope"]):
        raise ImportFailure("Import scope differs from the recorded crawl.")
    if not state:
        state.update(
            job=job,
            crawler=client.base,
            profile=profile.name,
            scope=scope,
            task=task,
            task_name=selected["name"] if selected else None,
            submitted_here=not untracked,
            pages={},
        )
    return profile


def bind_destination(a, state, dest):
    options = dict(
        max_import_pages=a.max_import_pages,
        require_pages=a.require_pages,
        exclude_seed=a.exclude_seed,
    )
    previous = state.get("destination")
    binding = [dest.api.base, dest.identity, dest.dataset]
    if previous and previous != binding:
        raise ImportFailure(
            "Resume requires the recorded RAWKI endpoint, principal and dataset."
        )
    for k, v in (state.get("options") or {}).items():
        if options[k] is not None and options[k] != v:
            raise ImportFailure("Import options differ from the saved run.")
        options[k] = v
    if options["require_pages"] is None:
        options["require_pages"] = 1
    options["exclude_seed"] = bool(options["exclude_seed"])
    if (
        options["max_import_pages"] is not None
        and options["max_import_pages"] < options["require_pages"]
    ):
        raise ImportFailure("Import limit is below the required page count.")
    state.update(destination=binding, options=options)


def crawl_status(client, job):
    row = client.request("GET", "/status/" + job)
    if row.get("job_id") != job:
        raise ImportFailure("Crawler status job ID mismatch.")
    return row


def run(a, client, profiles, tasks):
    job = a.job_id or "rawki-import-" + uuid.uuid4().hex
    path = STATE / (job + ".json")
    state = (
        json.loads(path.read_text(encoding="utf-8"))
        if a.job_id and path.exists()
        else {}
    )
    if a.job_id and path.exists() and not state:
        raise ImportFailure("Recorded run state is empty.")
    if state and (state["job"] != job or state["crawler"] != client.base):
        raise ImportFailure("Saved run belongs to a different crawler or job.")
    if state.get("submitted_here") and not re.fullmatch(
        r"rawki-import-[0-9a-f]{32}", job
    ):
        raise ImportFailure("Recorded CLI submission has an invalid job identity.")
    profile = resolve_run(a, profiles, tasks, client, job, state)
    dest = None if a.crawl_only else Destination(a.dataset_id)
    if dest:
        bind_destination(a, state, dest)
    print("RAWKI External Crawler Import")
    print(
        "Profile:",
        profile.name,
        "  Task:",
        ascii(state.get("task_name") or state["task"] or "unrecorded"),
        "  Dataset:",
        a.dataset_id or "(crawl only)",
    )

    if a.dry_run:
        if a.job_id:
            status = crawl_status(client, job)
            if dest and not state["submitted_here"] and status["status"] == "completed":
                external_job_directory(job)
            print("Crawler job:", job, "  Status:", ascii(status["status"]))
        print(
            "Crawler page limit:",
            profile.config.get("max_pages", 100),
            "  Result: DRY RUN",
        )
        return 0
    save(path, state)
    print("Crawler job:", job, flush=True)
    if not a.job_id:
        try:
            reply = client.request("POST", "/crawl", dict(profile.config, job_id=job))
            if reply.get("job_id") != job or reply.get("event") != "job_submitted":
                raise ImportFailure("Crawler submission receipt mismatch.")
        except ImportFailure as exc:
            raise ImportFailure(
                f"{exc} Check --job-id {job}; submission was not retried."
            ) from None

    def registered_status():
        row = crawl_status(client, job)
        started = row.get("started_at")
        if not started or started != state.get("started_at", started):
            raise ImportFailure(
                "Crawler registry entry differs from the recorded execution."
            )
        if "started_at" not in state:
            state["started_at"] = started
            save(path, state)
        return row

    completed = poll(registered_status, a.timeout, crawler=True)
    if completed["completed_at"] != state.get(
        "completed_at", completed["completed_at"]
    ):
        raise ImportFailure("Crawler completion differs from the recorded execution.")
    if "completed_at" not in state:
        state["completed_at"] = completed["completed_at"]
        save(path, state)
    print("Crawler status: completed")
    if a.crawl_only:
        print("Result: CRAWL COMPLETED")
        return 0
    job_dir = None if state["submitted_here"] else external_job_directory(job)
    return import_completed(a, client, dest, state, path, profile, completed, job_dir)


def import_completed(a, client, dest, state, path, profile, completed, job_dir):
    job = state["job"]
    options = state["options"]
    if job_dir:
        check_shared_file(job_dir, "completed_urls.json")
    manifest = client.request("GET", f"/jobs/{job}/files/completed_urls.json")
    snapshot = digest([completed["started_at"], completed["completed_at"], manifest])
    if state.get("snapshot", snapshot) != snapshot:
        raise ImportFailure(
            "Completed crawler output changed since the recorded import."
        )
    state["snapshot"] = snapshot
    save(path, state)
    pages, excluded = select_pages(
        manifest, job, profile, options["exclude_seed"], options["max_import_pages"]
    )
    print(
        "Manifest pages:",
        len(manifest["records"]),
        "  Excluded seed:",
        excluded,
        "  Selected pages:",
        len(pages),
    )
    if len(pages) < options["require_pages"]:
        raise ImportFailure(
            f"Only {len(pages)} eligible pages; {options['require_pages']} required."
        )
    submitted = indexed = present = failed = 0
    # Stage only verified bytes, privately and temporarily. A corrupt last artifact
    # cannot cause a partial import that falls short of --require-pages.
    with tempfile.TemporaryFile() as staging:
        sizes = []
        for _, row in pages:
            if job_dir:
                check_shared_file(job_dir, row["content_path"])
            sizes.append(staging.write(artifact(client, job, row)))
        final = crawl_status(client, job)
        if any(
            final.get(k) != completed.get(k)
            for k in ("status", "started_at", "completed_at")
        ):
            raise ImportFailure("Crawler job changed during artifact download.")
        staging.seek(0)
        for (url, row), size in zip(pages, sizes, strict=True):
            text = staging.read(size).decode("utf-8")
            try:
                receipt, new = submit_page(
                    dest, job, state, path, url, row, text, a.timeout if a.wait else 0
                )
                submitted += int(new)
                present += int(not new)
                print(
                    "Document:",
                    receipt["document_id"],
                    "  RAWKI task:",
                    receipt["task_id"],
                )
                if a.wait:
                    dest.wait(receipt["task_id"], a.timeout)
                    dest.verify_receipt(receipt, url, row["content_hash"], indexed=True)
                    indexed += 1
            except ImportFailure as exc:
                failed += 1
                print(f"Page {row['url_hash'][:12]}: {exc}", file=sys.stderr)
    print(
        "Submitted:",
        submitted,
        "  Indexed (confirmed):",
        indexed,
        "  Already present:",
        present,
        "  Failed:",
        failed,
    )
    print("Result:", "FAILED" if failed else "SUCCESS")
    return int(bool(failed))


def main(argv=None):
    try:
        a = arguments(argv)
        client = crawler_endpoint()
        profiles, tasks = catalog(client)
        if a.list_profiles:
            for profile in profiles:
                print(
                    ascii(profile["name"]),
                    "(example)" if profile.get("readonlyExample") else "",
                )
                for t in tasks["tasks"]:
                    if t["profileId"] == profile["name"]:
                        print(" ", ascii(t["id"]), ascii(t["name"]))
            return 0
        with contextlib.nullcontext() if a.dry_run else run_lock():
            return run(a, client, profiles, tasks)
    except ImportFailure as exc:
        print("Result: FAILED.", exc, file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        print(
            "Result: FAILED. Invalid API data, configuration or local run state.",
            file=sys.stderr,
        )
    except KeyboardInterrupt:
        print("Interrupted. Use the recorded --job-id to resume.", file=sys.stderr)
        return 130
    return 1


if __name__ == "__main__":
    sys.exit(main())
