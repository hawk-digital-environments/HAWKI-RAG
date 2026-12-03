"""Client for CustomCrawler's JSON catalog, crawl API and saved Markdown format."""

from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class ImportFailure(Exception):
    """A safe message for the operator. Never include remote response bodies."""


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._:-]{0,159}", value
    ):
        raise ImportFailure("Invalid identifier.")
    return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Endpoint:
    def __init__(self, base: str, label: str, headers=dict):
        parts = urlsplit(base)
        if (
            parts.scheme not in {"https", "http"}
            or not parts.hostname
            or parts.port == 0
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or "\\" in base
            or any(ord(c) < 33 or ord(c) == 127 for c in base)
        ):
            raise ImportFailure(f"Invalid {label} HTTP(S) base URL.")
        self.base = base.rstrip("/")
        self.label = label
        self.headers = headers
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(
        self, method, path, body=None, *, key=None, binary=False, limit=8 << 20
    ):
        headers = self.headers()
        raw = None
        if body is not None:
            raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
            headers["Content-Type"] = "application/json"
            if self.label == "RAWKI" and len(raw) > 4_300_000:
                raise ImportFailure("Document exceeds the RAWKI JSON request limit.")
        if key:
            headers["Idempotency-Key"] = key
        request = Request(self.base + path, data=raw, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=30) as response:
                data = response.read(limit + 1)
        except HTTPError as exc:
            exc.close()
            hint = (
                " Completion cannot be confirmed from saved files alone."
                if path.startswith("/status/") and exc.code == 404
                else ""
            )
            raise ImportFailure(
                f"{self.label} {method} returned HTTP {exc.code}.{hint}"
            ) from None
        except (URLError, OSError, http.client.HTTPException):
            raise ImportFailure(
                f"{self.label} {method} connection failed or timed out."
            ) from None
        if len(data) > limit:
            raise ImportFailure(f"{self.label} response exceeds the size limit.")
        if binary:
            return data
        try:
            result = json.loads(data)
            if isinstance(result, dict):
                return result
        except (ValueError, RecursionError):
            pass
        raise ImportFailure(f"Invalid {self.label} JSON response.")


def page_url(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 2048
        or "\\" in unquote(value)
        or any(ord(c) < 33 or ord(c) == 127 for c in value)
    ):
        raise ImportFailure("Invalid page URL.")
    parts = urlsplit(value)
    host = parts.hostname
    if (
        parts.scheme not in {"http", "https"}
        or not host
        or parts.username is not None
        or "%" in host
        or parts.port not in (None, 443 if parts.scheme == "https" else 80)
    ):
        raise ImportFailure("Invalid page URL.")
    host = host.encode("idna").decode().lower().rstrip(".")
    if (
        not re.fullmatch(r"[a-z0-9.-]+", host)
        or "." not in host
        or host.endswith((".local", ".internal", ".localhost"))
    ):
        raise ImportFailure("Page host must be a public DNS name.")
    return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, ""))


@lru_cache(maxsize=256)
def public_host(host: str) -> None:
    try:
        addresses = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        for row in addresses:
            ip = ipaddress.ip_address(row[4][0])
            if (
                not ip.is_global
                or ip.is_multicast
                or str(ip) == "168.63.129.16"
                or isinstance(ip, ipaddress.IPv6Address)
                and (ip.ipv4_mapped or ip.sixtofour or ip.teredo)
            ):
                raise ImportFailure("Page host resolves to a restricted address.")
        if not addresses:
            raise ImportFailure("Page host did not resolve.")
    except OSError:
        raise ImportFailure("Cannot resolve in-scope page host.") from None


def host_matches(host: str, rule: str) -> bool:
    rule = rule.lower()
    if rule.startswith("*."):
        return host.endswith(rule[1:])
    return host == rule or host.endswith("." + rule)


@dataclass
class Profile:
    name: str
    config: dict
    allowed: list[str]
    forbidden: list[str]
    patterns: list[str]

    def permits(self, url: str) -> bool:
        host = urlsplit(url).hostname
        return (
            any(host_matches(host, rule) for rule in self.allowed)
            and not any(host_matches(host, rule) for rule in self.forbidden)
            and not any(rule.lower() in unquote(url).lower() for rule in self.patterns)
        )


def profile_config(row: dict) -> Profile:
    name = identifier(row["name"])
    path = PurePosixPath(row["containerPath"])
    if (
        row.get("readonlyExample")
        or not path.is_absolute()
        or ".." in path.parts
        or path.name != name + ".json"
    ):
        raise ImportFailure("Select a saved, executable crawler profile.")
    p = row["profile"]
    sitemap = p.get("sitemap") or {}
    entries = p.get("entrypoints") or []
    if entries:
        hosts = [e for e in entries if e["type"] == "host"]
        seed = (
            (hosts[0].get("protocol", "https") + "://" + hosts[0]["src"])
            if hosts
            else None
        )
        sitemap_url = next((e["src"] for e in entries if e["type"] == "sitemap"), None)
    else:
        host = next((h for h in row["match_hosts"] if not h.startswith("*.")), None)
        seed = "https://" + host if host else None
        sitemap_url = sitemap.get("base_url") if sitemap.get("enabled", True) else None
    seed = page_url(seed or sitemap_url)
    config = {
        "url": seed,
        "site_profile_path": str(path),
        "sitemap": bool(sitemap_url),
        "max_concurrency": p.get("max_concurrency", 1),
    }
    if sitemap_url:
        config["sitemap_base"] = page_url(sitemap_url)
    for field in (
        "max_pages",
        "max_images_per_page",
        "skip_images",
        "max_concurrency",
        "max_rpm",
        "max_link_density",
        "discovery_mode",
        "rescrape_failed",
        "min_word_count",
        "max_link_density_words",
        "request_delay",
        "sitemap_only",
        "date_selector",
        "image_exceptions",
        "wait_until",
        "page_timeout_ms",
    ):
        if field in p:
            config[field] = p[field]
    allowed = p.get("discovery", {}).get("allowed_hosts") or [urlsplit(seed).hostname]
    forbidden = p.get("forbidden") or {}
    profile = Profile(
        name,
        config,
        allowed,
        forbidden.get("hosts", []),
        forbidden.get("url_patterns", []),
    )
    for url in (seed, config.get("sitemap_base")):
        if url:
            if not profile.permits(url):
                raise ImportFailure(
                    "Configured entrypoint is outside the profile's import scope."
                )
            public_host(urlsplit(url).hostname)
    return profile


def select(rows: list, selector: str | None, fields: tuple, kind: str) -> dict:
    matches = [
        r for r in rows if selector is None or selector in [r.get(f) for f in fields]
    ]
    if len(matches) != 1:
        choices = ", ".join(
            ascii(r.get(fields[0]))
            + (" (" + ascii(r["name"]) + ")" if fields[0] == "id" else "")
            for r in rows
        )
        raise ImportFailure(f"Select one {kind}. Available: {choices or 'none'}")
    return matches[0]


def poll(fetch, timeout: int, *, crawler: bool) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        row = fetch()
        status = row.get("status")
        if status == "completed":
            if crawler and not row.get("completed_at"):
                raise ImportFailure("Crawler completion timestamp is missing.")
            return row
        if status in {"failed", "cancelled", "paused"}:
            raise ImportFailure(
                f"{'Crawler' if crawler else 'Indexing'} status: {status}."
            )
        if status not in {"running", "pending"}:
            raise ImportFailure("Unrecognized job status.")
        left = deadline - time.monotonic()
        if left <= 0:
            raise ImportFailure("Polling timed out. Resume with --job-id.")
        time.sleep(min(2, left))


def select_pages(
    manifest: dict, job: str, profile: Profile, exclude_seed: bool, limit: int | None
):
    rows = manifest["records"]
    if (
        manifest.get("job_id") != job
        or not isinstance(rows, list)
        or manifest.get("total_completed") != len(rows)
    ):
        raise ImportFailure("Inconsistent completed-page manifest.")
    seeds = {profile.config["url"]}
    candidates = []
    for row in rows:
        final = page_url(row["url"])
        original = page_url(row.get("source_url") or final)
        if row.get("source_type") == "seed" or original == profile.config["url"]:
            seeds.update((original, final))
        if (
            row.get("content_status") != "success"
            or not all(profile.permits(url) for url in (final, original))
            or row.get("http_status") is not None
            and not 200 <= row["http_status"] < 400
        ):
            continue
        candidates.append((final, original, row))
    chosen = []
    seen = set()
    hashes = set()
    excluded = 0
    for final, original, row in candidates:
        if exclude_seed and (final in seeds or original in seeds):
            excluded += 1
            continue
        if final in seen or original in seen or row.get("content_hash") in hashes:
            continue
        if limit is not None and len(chosen) >= limit:
            continue
        public_host(urlsplit(original).hostname)
        public_host(urlsplit(final).hostname)
        h = row["url_hash"]
        if not isinstance(h, str) or not re.fullmatch("[0-9a-f]{64}", h):
            raise ImportFailure("Invalid crawler page hash.")
        path = "/".join(("pages", *h[:4], h, "content.md"))
        if path != row["content_path"] or not re.fullmatch(
            "[0-9a-f]{64}", row["content_hash"]
        ):
            raise ImportFailure("Invalid manifest artifact path or checksum.")
        chosen.append((final, row))
        hashes.add(row["content_hash"])
        seen.update((original, final))
    return chosen, excluded


def artifact(client: Endpoint, job: str, row: dict) -> bytes:
    raw = client.request(
        "GET", f"/jobs/{job}/files/{row['content_path']}", binary=True, limit=4 << 20
    )
    if hashlib.sha256(raw).hexdigest() != row["content_hash"]:
        raise ImportFailure("Markdown checksum differs from the completed manifest.")
    value = raw.decode("utf-8")
    if not value.strip() or "\x00" in value or len(value) > 1_048_576:
        raise ImportFailure("Invalid or oversized Markdown document.")
    return raw


def external_job_directory(job: str) -> Path:
    """Check the deployment's read-only reservations before adopting external output."""
    configured = os.getenv("RAG_TEMPORAL_SHARED_ROOT")
    if not configured or not Path(configured).is_absolute():
        raise ImportFailure(
            "Unrecorded jobs require RAG_TEMPORAL_SHARED_ROOT pointing to the crawler's shared volume."
        )
    root = Path(configured).resolve(strict=True)
    job_dir = root / identifier(job)
    if root == Path("/"):
        raise ImportFailure("Invalid shared storage root.")
    registry = root / ".crawler-runtime"
    archive = registry / "legacy-archive"
    if registry.is_symlink() or archive.is_symlink() or not archive.is_file():
        raise ImportFailure("Cannot verify the crawler's historical job reservations.")
    record = json.loads(archive.read_bytes())
    if record.get("version") != 1 or not isinstance(record.get("records"), dict):
        raise ImportFailure("Invalid crawler reservation archive.")
    if job in record["records"] or os.path.lexists(registry / (job + ".json")):
        raise ImportFailure(
            "Job ID is reserved by the managed or historical crawler runtime."
        )
    if job.startswith(("ingest_", "source_", "job_")):
        raise ImportFailure(
            "Managed job identities cannot be used for external imports."
        )
    if not job_dir.is_dir() or job_dir.is_symlink():
        raise ImportFailure("Job directory is missing or is a symbolic link.")
    return job_dir


def check_shared_file(directory: Path, relative: str) -> None:
    candidate = directory / relative
    if candidate.resolve(strict=True) != candidate or not candidate.is_file():
        raise ImportFailure("Saved artifact is missing or follows a symbolic link.")
