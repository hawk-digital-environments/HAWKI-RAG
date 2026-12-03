"""Tests for environment-backed Temporal worker settings."""

from unittest.mock import patch

from hawki_scraper_worker.settings import ScraperWorkerSettings


def test_crawler_defaults_match_external_crawler_contract() -> None:
    with patch.dict(
        "os.environ",
        {
            "RAG_WORKER_CALLBACK_URL": "http://laravel.test/api/internal/pipeline/worker-events",
            "RAG_WORKER_CALLBACK_SECRET": "test-secret",
        },
        clear=True,
    ):
        settings = ScraperWorkerSettings.from_environment()

    assert settings.scraper_url == "http://crawl4ai-service"
    assert settings.scraper_start_path == "/crawl"
    assert settings.scraper_status_path == "/status/{job_id}"


def test_crawler_canonical_endpoint_and_token_take_precedence(monkeypatch):
    monkeypatch.setenv("CUSTOM_CRAWLER_URL", "https://legacy.example")
    monkeypatch.setenv("CUSTOM_CRAWLER_API_KEY", "old-key")
    monkeypatch.delenv("EXTERNAL_SCRAPER_URL", raising=False)
    monkeypatch.delenv("EXTERNAL_SCRAPER_TOKEN", raising=False)
    old = ScraperWorkerSettings.from_environment()
    assert (old.scraper_url, old.scraper_token) == ("https://legacy.example", "old-key")
    monkeypatch.setenv("EXTERNAL_SCRAPER_URL", "https://crawler.example")
    monkeypatch.setenv("EXTERNAL_SCRAPER_TOKEN", "worker-key")
    monkeypatch.setenv("CUSTOM_CRAWLER_TASK_UI_URL", "https://catalog.example")
    new = ScraperWorkerSettings.from_environment()
    assert (new.scraper_url, new.scraper_token) == (
        "https://crawler.example",
        "worker-key",
    )
