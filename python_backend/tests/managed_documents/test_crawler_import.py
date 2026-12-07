"""External crawler wire fixtures and the real inline document admission contract."""

import base64
import hashlib
import io
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest

from hawki_backend.managed_documents.schema import documents, revisions
from hawki_backend.persistence.schema import dataset_grants

from .conftest import send
from .test_lifecycle import count, ready, released, revision

ROOT = Path(__file__).resolve().parents[3]
TASK = "site-1780413064471"
PROFILE = {
    "name": "site",
    "containerPath": "/var/www/html/profiles/site.json",
    "match_hosts": ["example.org"],
    "readonlyExample": False,
    "profile": {
        "name": "Example University",
        "max_pages": 20,
        "max_concurrency": 2,
        "max_rpm": 60,
        "skip_images": False,
        "discovery_mode": False,
        "max_images_per_page": 17,
        "max_link_density": 0.4,
        "rescrape_failed": False,
        "discovery": {"allowed_hosts": ["example.org"]},
        "forbidden": {"hosts": ["admin.example.org"], "url_patterns": ["/private"]},
        "sitemap": {"enabled": True, "base_url": "https://www.example.org/site.xml"},
    },
}


def page(number, text=None):
    url = f"https://www.example.org/p/{number}" if number else "https://example.org/"
    h = hashlib.sha256(url.encode()).hexdigest()
    raw = (text or f"# Synthetic private page {number}").encode()
    return {
        "url": url,
        "source_url": url,
        "canonical_url": url,
        "url_hash": h,
        "content_hash": hashlib.sha256(raw).hexdigest(),
        "content_path": "/".join(("pages", *h[:4], h, "content.md")),
        "title": f"Page {number}",
        "content_status": "success",
        "source_type": "sitemap" if number else "seed",
        "http_status": 200,
        "fetched_at": "2026-10-01T10:00:00",
    }, raw


class Crawler:
    base = "https://crawler.example"

    def __init__(self):
        self.rows = [page(i) for i in range(12)]
        self.profiles = [PROFILE]
        self.tasks = [{"id": TASK, "name": "Saved task", "profileId": "site"}]
        self.submissions = []
        self.status = "completed"
        self.downloads = []
        self.submission_error = None

    def request(self, method, path, body=None, **kwargs):
        if path == "/ui/api/profiles":
            return {"profiles": self.profiles}
        if path == "/ui/api/tasks":
            return {"tasks": self.tasks, "deletedTaskIds": []}
        if path == "/crawl":
            assert method == "POST"
            self.submissions.append(body)
            if self.submission_error:
                raise self.submission_error
            return {
                "event": "job_submitted",
                "job_id": body["job_id"],
                "data": {"status": "pending"},
            }
        assert method == "GET"
        if path.startswith("/status/"):
            return {
                "job_id": path.split("/")[-1],
                "status": self.status,
                "started_at": "2026-10-01T09:00:00",
                "completed_at": "2026-10-01T11:00:00",
            }
        _, jobs, job, files, filename = path.split("/", 4)
        assert (jobs, files) == ("jobs", "files")
        self.downloads.append(filename)
        if filename == "completed_urls.json":
            return {
                "job_id": job,
                "total_completed": len(self.rows),
                "records": [r for r, _ in self.rows],
            }
        assert kwargs["binary"]
        return next(raw for row, raw in self.rows if row["content_path"] == filename)


@pytest.fixture
def runner(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts" / "crawler"))
    import crawler_contract as contract
    import run_crawler as cli

    mock = Crawler()
    monkeypatch.setattr(cli, "STATE", tmp_path / "runs")
    monkeypatch.setattr(cli, "crawler_endpoint", lambda: mock)
    monkeypatch.setattr(contract, "public_host", lambda host: None)
    return cli, contract, mock


@pytest.fixture
def backend(env, runner, monkeypatch):
    cli, _, _ = runner
    monkeypatch.setenv("RAWKI_API_BASE_URL", "https://rawki.example/v1")
    claims = dict(
        azp="client",
        sub="client",
        tenant_id="default",
        iss="test",
        scope="rag:query rag:ingest",
    )
    token = (
        "test."
        + base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
        + ".redacted"
    )
    monkeypatch.setattr(
        cli, "service_headers", lambda access: {"Authorization": "Bearer " + token}
    )
    env.authenticator.authenticate.return_value = replace(
        env.principal, scopes=frozenset({"rag:ingest", "rag:query"})
    )
    with env.engine.begin() as conn:
        conn.execute(
            dataset_grants.insert().values(
                tenant_id="default",
                dataset_id="files",
                principal_type="user",
                principal_id="42",
                permission="query",
            )
        )
    calls = []

    def request(self, method, path, body=None, *, key=None):
        self.headers()
        calls.append((method, path, key, body))
        if path == "/datasets/files/ingest-grants/self":
            assert body == {}
            return {
                "success": True,
                "replayed": True,
                "dataset_id": "files",
                "ingest_access": {"granted": True},
            }
        if path == "/query/datasets":
            return {"success": True, "datasets": [{"dataset_id": "files"}]}
        if path.startswith("/pipeline/tasks/"):
            task = path.rsplit("/", 1)[1]
            return {
                "task": {
                    "task_id": task,
                    "dataset_id": "files",
                    "owner": "managed",
                    "status": "completed",
                }
            }
        response = send(env, path="/v1" + path, method=method, key=key, json=body)
        assert response.status_code in {200, 202}, response.text
        result = response.json()
        if method in {"POST", "PUT"}:
            row = revision(env, result)
            if row["status"] != "ready":
                released(env, row)
                ready(env, row, event_id="ready-" + row["task_id"])
        return result

    monkeypatch.setattr(cli.Endpoint, "request", request)
    return env, calls


def start(cli, *options):
    return cli.main(["--profile", "site", "--dataset-id", "files", *options])


def test_ten_pages_repeat_resume_and_replacement(runner, backend, capsys):
    cli, _, crawler = runner
    env, calls = backend
    args = [
        "--exclude-seed",
        "--max-import-pages",
        "10",
        "--require-pages",
        "10",
        "--wait",
    ]
    assert start(cli, *args) == 0
    assert "Indexed (confirmed): 10" in capsys.readouterr().out
    job = crawler.submissions[0]["job_id"]
    assert crawler.submissions == [
        dict(
            job_id=job,
            url="https://example.org/",
            site_profile_path=PROFILE["containerPath"],
            sitemap=True,
            sitemap_base="https://www.example.org/site.xml",
            max_pages=20,
            max_concurrency=2,
            max_rpm=60,
            skip_images=False,
            max_images_per_page=17,
            max_link_density=0.4,
            rescrape_failed=False,
            discovery_mode=False,
        )
    ]
    assert cli.main(["--job-id", job, "--dataset-id", "files", "--wait"]) == 0
    assert len(crawler.submissions) == 1
    assert start(cli, *args) == 0
    assert len(crawler.submissions) == 2
    writes = [c for c in calls if c[1] == "/documents"]
    assert len(writes) == 10
    body = writes[0][3]
    assert (
        body["source_url"] == "https://www.example.org/p/1" and body["graph"] is False
    )
    assert body["metadata"] == dict(
        source_type="crawler",
        crawler_profile="site",
        crawler_task=TASK,
        crawler_job_id=job,
        crawled_at="2026-10-01T10:00:00",
    )
    row, data = page(1, "# Changed synthetic content")
    row["fetched_at"] = "2026-10-02T10:00:00"
    crawler.rows = [(row, data)]
    assert start(cli, "--wait") == 0
    assert count(env, documents) == 10 and count(env, revisions) == 11
    original = json.loads((cli.STATE / (job + ".json")).read_text())
    identity = cli.digest(["files", body["source_url"]])
    assert [c[1] for c in calls if c[0] == "PUT"] == [
        "/documents/" + original["pages"][identity]["document_id"]
    ]
    state = cli.STATE / (job + ".json")
    assert state.stat().st_mode & 0o777 == 0o600
    assert (
        "Synthetic private page" not in state.read_text()
        and "Bearer" not in state.read_text()
    )


def test_interrupted_after_admission_reuses_exact_request(
    runner, backend, monkeypatch, capsys
):
    cli, _, crawler = runner
    env, calls = backend
    original = cli.Endpoint.request
    fail = True

    def uncertain(self, method, path, *args, **kwargs):
        nonlocal fail
        result = original(self, method, path, *args, **kwargs)
        if fail and path == "/documents":
            fail = False
            raise cli.ImportFailure("Connection lost after admission.")
        return result

    monkeypatch.setattr(cli.Endpoint, "request", uncertain)
    assert start(cli, "--max-import-pages", "2") == 1
    assert "Failed: 1" in capsys.readouterr().out
    job = crawler.submissions[0]["job_id"]
    assert cli.main(["--job-id", job, "--dataset-id", "files", "--wait"]) == 0
    writes = [c for c in calls if c[1] == "/documents"]
    assert len(writes) == 3 and writes[0] == writes[2]
    assert len(crawler.submissions) == 1 and count(env, documents) == 2


def test_catalog_dry_run_and_ambiguity(runner, backend, capsys):
    cli, _, crawler = runner
    crawler.tasks.append({"id": "two", "name": "Other task", "profileId": "site"})
    assert cli.main(["--list-profiles"]) == 0
    assert start(cli) == 1
    assert TASK in capsys.readouterr().err
    assert (
        cli.main(
            [
                "--profile",
                "Example University",
                "--task",
                "Other task",
                "--dataset-id",
                "files",
                "--dry-run",
            ]
        )
        == 0
    )
    assert start(cli, "--task", "absent") == 1
    assert cli.main(["--profile", "missing", "--crawl-only"]) == 1
    crawler.profiles *= 2
    assert start(cli) == 1
    assert not crawler.submissions and not backend[1][-1][1] == "/documents"
    assert not list(cli.STATE.glob("*.json"))


@pytest.mark.parametrize("reason", ["timeout", "HTTP 422"])
def test_failed_submission_saves_id_and_never_reposts(runner, reason):
    cli, _, crawler = runner
    original = crawler.request

    def observe(method, path, body=None, **kwargs):
        if path == "/crawl":
            saved = json.loads((cli.STATE / (body["job_id"] + ".json")).read_text())
            assert saved["job"] == body["job_id"] and saved["task"] == TASK
            assert saved["profile"] == "site" and saved["submitted_here"] is True
        return original(method, path, body, **kwargs)

    crawler.request = observe
    crawler.submission_error = cli.ImportFailure(reason)
    assert cli.main(["--profile", "site", "--crawl-only"]) == 1
    job = crawler.submissions[0]["job_id"]
    assert (cli.STATE / (job + ".json")).exists()
    assert cli.main(["--job-id", job, "--crawl-only"]) == 0
    assert len(crawler.submissions) == 1


@pytest.mark.parametrize("status", ["failed", "cancelled", "paused", "unknown"])
def test_non_success_status_never_reads_files(runner, backend, status):
    cli, _, crawler = runner
    crawler.status = status
    assert start(cli) == 1
    assert not crawler.downloads


@pytest.mark.parametrize("code", [401, 403, 404])
def test_preflight_fails_before_crawl(runner, monkeypatch, code):
    cli, _, crawler = runner
    monkeypatch.setenv("RAWKI_API_BASE_URL", "https://rawki.example/v1")

    def denied(self, method, path, *args):
        raise cli.ImportFailure(f"RAWKI HTTP {code}")

    monkeypatch.setattr(cli.Endpoint, "request", denied)
    assert start(cli) == 1
    assert not crawler.submissions


def test_filter_before_limit_and_minimum(runner, backend):
    cli, _, crawler = runner
    row, raw = page(1)
    crawler.rows = [
        page(0),
        (dict(row, url="https://admin.example.org/p"), raw),
        (dict(row, source_url="https://other.example.net"), raw),
        (dict(row, url="https://example.org/private"), raw),
        (dict(row, content_status="partial"), raw),
        (row, raw),
        (row, raw),
    ]
    assert start(cli, "--require-pages", "2", "--exclude-seed") == 1
    assert crawler.downloads == ["completed_urls.json"]
    assert not [c for c in backend[1] if c[1] == "/documents"]


@pytest.mark.parametrize(
    "damage",
    [
        "traversal",
        "foreign",
        "absolute",
        "suffix",
        "checksum",
        "oversized",
        "empty",
        "binary",
    ],
)
def test_corrupt_selected_artifact_prevents_all_writes(runner, backend, damage):
    cli, _, crawler = runner
    row, raw = page(2)
    if damage in {"traversal", "foreign", "absolute", "suffix"}:
        row["content_path"] = {
            "traversal": "../content.md",
            "foreign": "pages/other/content.md",
            "absolute": "/etc/test.md",
            "suffix": "content.html",
        }[damage]
    else:
        raw = {
            "checksum": b"changed",
            "oversized": b"x" * 1_048_577,
            "empty": b" ",
            "binary": b"\x00",
        }[damage]
        if damage != "checksum":
            row["content_hash"] = hashlib.sha256(raw).hexdigest()
    crawler.rows = [page(1), (row, raw)]
    assert start(cli) == 1
    assert not [c for c in backend[1] if c[1] == "/documents"]


def test_poll_progress_timeout_and_mismatched_manifest(runner, monkeypatch):
    _, contract, _ = runner
    monkeypatch.setattr(contract.time, "sleep", lambda delay: None)
    fetch = Mock(
        side_effect=[
            {"status": "pending"},
            {"status": "running"},
            {"status": "completed", "completed_at": "now"},
        ]
    )
    assert contract.poll(fetch, 10, crawler=True)["status"] == "completed"
    with pytest.raises(contract.ImportFailure, match="timed out"):
        contract.poll(lambda: {"status": "running"}, 0, crawler=True)
    with pytest.raises(contract.ImportFailure, match="manifest"):
        contract.select_pages(
            {"records": [], "job_id": "wrong", "total_completed": 0},
            "job",
            None,
            False,
            None,
        )


def test_external_reservations_symlinks_and_scoped_import(
    runner, backend, tmp_path, monkeypatch
):
    cli, contract, crawler = runner
    shared = tmp_path / "shared"
    registry = shared / ".crawler-runtime"
    registry.mkdir(parents=True)
    archive = registry / "legacy-archive"
    job = "site_1780413192022"
    args = ["--job-id", job, "--dataset-id", "files", "--max-import-pages", "1"]
    monkeypatch.setenv("RAG_TEMPORAL_SHARED_ROOT", str(shared))
    archive.write_text(json.dumps({"version": 1, "records": {job: {}}}))
    assert cli.main([*args, "--dry-run"]) == 1
    assert cli.main(args) == 1
    assert not crawler.downloads
    archive.write_text(json.dumps({"version": 1, "records": {}}))
    directory = shared / job
    directory.mkdir()
    (directory / "completed_urls.json").touch()
    target = directory / crawler.rows[0][0]["content_path"]
    target.parent.mkdir(parents=True)
    target.symlink_to(archive)
    assert cli.main(args) == 1
    target.unlink()
    target.touch()
    assert cli.main(args) == 0
    assert not crawler.submissions
    body = next(c[3] for c in backend[1] if c[1] == "/documents")
    assert (
        "crawler_profile" not in body["metadata"]
        and "crawler_task" not in body["metadata"]
    )
    with pytest.raises(contract.ImportFailure):
        contract.identifier("../another-job")


def test_transport_redacts_http_body_and_refuses_redirects(runner):
    _, contract, _ = runner
    endpoint = contract.Endpoint(
        "https://crawler.example",
        "crawler",
        lambda: {"Authorization": "Bearer private-secret"},
    )
    endpoint.opener = Mock()
    endpoint.opener.open.side_effect = HTTPError(
        "https://private.example",
        403,
        "private response",
        {},
        io.BytesIO(b"private-secret"),
    )
    with pytest.raises(contract.ImportFailure, match="HTTP 403") as exc:
        endpoint.request("GET", "/status/job")
    assert "private" not in str(exc.value)
    assert (
        contract.NoRedirect().redirect_request(None, None, None, None, None, None)
        is None
    )
    endpoint.opener.open.side_effect = URLError("private-secret")
    with pytest.raises(contract.ImportFailure) as exc:
        endpoint.request("POST", "/crawl", {})
    assert "private" not in str(exc.value)


@pytest.mark.parametrize(
    "cwd,script",
    [
        (ROOT, "scripts/crawler/run_crawler.py"),
        (ROOT / "scripts" / "crawler", "run_crawler.py"),
    ],
)
def test_cli_entrypoint(cwd, script):
    result = subprocess.run(
        [sys.executable, script, "--help"], cwd=cwd, capture_output=True, check=True
    )
    assert b"--profile" in result.stdout and b"--job-id" in result.stdout


def test_restricted_origin_and_closed_registry(runner, backend, monkeypatch, capsys):
    cli, contract, crawler = runner
    for url in (
        "file:///tmp/x",
        "https://user:pass@example.org/x",
        "http://localhost/x",
    ):
        with pytest.raises(contract.ImportFailure):
            contract.page_url(url)
    assert cli.main(["--profile", "site", "--crawl-only"]) == 0
    job = crawler.submissions[0]["job_id"]
    original = crawler.request

    def missing(method, path, *args, **kwargs):
        if path.startswith("/status/"):
            raise contract.ImportFailure(
                "Crawler HTTP 404: completion cannot be confirmed."
            )
        return original(method, path, *args, **kwargs)

    monkeypatch.setattr(crawler, "request", missing)
    assert cli.main(["--job-id", job, "--dataset-id", "files"]) == 1
    assert len(crawler.submissions) == 1 and not crawler.downloads
    assert "completion cannot be confirmed" in capsys.readouterr().err


def test_query_visibility_and_renewed_identity(runner, monkeypatch):
    cli, _, _ = runner
    claims = dict(
        azp="client",
        sub="client",
        tenant_id="test",
        iss="issuer",
        scope="rag:ingest rag:query",
    )

    def credentials(access):
        assert access == "ingest"
        token = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
        return {"Authorization": f"Bearer example.{token}.private"}

    monkeypatch.setattr(cli, "service_headers", credentials)
    monkeypatch.setenv("RAWKI_API_BASE_URL", "https://rawki.example/v1")
    requests = []

    def request(self, method, path, body=None):
        self.headers()
        requests.append(path)
        if path == "/query/datasets":
            return {"datasets": []}
        return dict(
            success=True,
            replayed=True,
            dataset_id="files",
            ingest_access={"granted": True},
            query_access={"granted": True},
        )

    monkeypatch.setattr(cli.Endpoint, "request", request)
    dest = cli.Destination("files")
    assert requests[-1] == "/datasets/files/query-grants/self"
    claims["exp"] = 1_900_000_000
    dest.headers()
    claims["sub"] = "other"
    with pytest.raises(cli.ImportFailure, match="principal"):
        dest.headers()
    claims["scope"] += " rag:datasets:manage"
    requests.clear()
    with pytest.raises(cli.ImportFailure, match="visibility"):
        cli.Destination("files")
    assert "/datasets/files/query-grants/self" not in requests


def test_readiness_overlay_keeps_base_worker_required():
    import yaml

    overlay = yaml.safe_load((ROOT / "docker/compose/external-crawler.yml").read_text())
    assert overlay == {
        "services": {"scraper_worker": {"profiles": ["managed-crawler"]}}
    }
    assert (
        "profiles"
        not in yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"][
            "scraper_worker"
        ]
    )


@pytest.mark.parametrize("changed", ["started_at", "completed_at"])
def test_crawl_only_journal_rejects_replaced_job_before_reading_artifacts(
    runner, backend, monkeypatch, changed
):
    cli, _, crawler = runner
    assert cli.main(["--profile", "site", "--crawl-only"]) == 0
    job = crawler.submissions[0]["job_id"]
    original = crawler.request

    def replaced(method, path, *args, **kwargs):
        result = original(method, path, *args, **kwargs)
        if path.startswith("/status/"):
            result[changed] = "2026-11-15T10:00:00"
        return result

    monkeypatch.setattr(crawler, "request", replaced)
    assert cli.main(["--job-id", job, "--dataset-id", "files"]) == 1
    assert len(crawler.submissions) == 1 and not crawler.downloads


def test_wait_advances_only_confirmed_pending_replacement(runner, backend, monkeypatch):
    cli, _, crawler = runner
    crawler.rows = [page(1)]
    assert start(cli) == 0
    row, raw = page(1, "# Updated content")
    row["fetched_at"] = "2026-10-02T10:00:00"
    crawler.rows = [(row, raw)]
    original = cli.Endpoint.request
    replacements = []

    def pending(self, method, path, body=None, *, key=None):
        if method == "PUT":
            replacements.append((path, body, key))
            if len(replacements) == 1:
                return {
                    "success": True,
                    "document": {
                        "dataset_id": "files",
                        "document_id": path.split("/")[-1],
                    },
                    "operation": {"status": "pending", "operation_id": "update-1"},
                }
        return original(self, method, path, body, key=key)

    monkeypatch.setattr(cli.Endpoint, "request", pending)
    monkeypatch.setattr(cli.time, "sleep", lambda delay: None)
    assert start(cli, "--wait") == 0
    assert len(replacements) == 2 and replacements[0] == replacements[1]
    assert len(crawler.submissions) == 2


def test_cli_crawler_url_precedence_and_credential_scope(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts" / "crawler"))
    import run_crawler as cli

    monkeypatch.setenv("CUSTOM_CRAWLER_URL", "https://old.example")
    monkeypatch.setenv("CUSTOM_CRAWLER_API_KEY", "worker-only")
    monkeypatch.delenv("EXTERNAL_SCRAPER_URL", raising=False)
    monkeypatch.delenv("EXTERNAL_SCRAPER_TOKEN", raising=False)
    old = cli.crawler_endpoint()
    assert old.base == "https://old.example"
    assert old.headers() == {}
    monkeypatch.setenv("EXTERNAL_SCRAPER_URL", "https://new.example")
    monkeypatch.setenv("EXTERNAL_SCRAPER_TOKEN", "cli-token")
    new = cli.crawler_endpoint()
    assert new.base == "https://new.example"
    assert new.headers() == {"Authorization": "Bearer cli-token"}
