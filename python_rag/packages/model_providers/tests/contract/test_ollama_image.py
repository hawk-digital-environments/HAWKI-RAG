"""Compose contracts for the pinned Ollama image and GPU acceleration."""

from __future__ import annotations

from pathlib import Path
import yaml


PYTHON_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "uv.lock").is_file()
)
REPOSITORY_ROOT = PYTHON_ROOT.parent
BASE_COMPOSE_FILE = REPOSITORY_ROOT / "docker-compose.yml"
GPU_OVERRIDE = REPOSITORY_ROOT / "docker-compose-gpu-override.yml"
COMMON = REPOSITORY_ROOT / "docker/compose/runtime.yml"


def test_gpu_ollama_uses_the_pinned_official_image_without_a_source_build() -> None:
    base = yaml.safe_load(BASE_COMPOSE_FILE.read_text())["services"]["ollama"]
    gpu = yaml.safe_load(COMMON.read_text())["services"]["gpu_ollama"]
    assert base["image"] == "ollama/ollama:0.32.1"
    override = yaml.safe_load(GPU_OVERRIDE.read_text())["services"]["ollama"]
    assert base["extends"]["service"] == "ollama"
    assert override["extends"]["service"] == "gpu_ollama"
    assert base["profiles"] == ["ollama"]
    assert "image" not in override
    assert "build" not in override
    assert "entrypoint" not in base
    assert override["entrypoint"] == ["/usr/local/bin/gpu_guard.sh", "ollama"]
    assert "build" not in base
    assert set(gpu) == {"extends", "deploy"}
    assert gpu["extends"] == {"service": "ollama"}
    assert gpu["deploy"]["resources"]["reservations"]["devices"] == [
        {"driver": "nvidia", "count": 1, "capabilities": ["gpu"]}
    ]
