"""Static checks for stage 9.1 Docker packaging and compose configuration."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_api_dockerfile_runs_non_root_with_healthcheck() -> None:
    content = _read("docker/api.Dockerfile")
    assert "FROM python:3.11-slim" in content
    assert "g++" in content
    assert "git" in content
    assert "pip install --no-cache-dir ." in content
    assert "PYTHONPATH=/app/src" in content
    assert "USER appuser" in content
    assert "HEALTHCHECK" in content
    assert "/health" in content
    assert 'CMD ["agentic-rag-api"]' in content
    copy_lines = [line for line in content.splitlines() if line.lstrip().startswith("COPY ")]
    assert all("data/eval" not in line for line in copy_lines)


def test_web_dockerfile_uses_standalone_multistage_non_root() -> None:
    content = _read("docker/web.Dockerfile")
    assert "FROM node:20-slim AS deps" in content
    assert "FROM node:20-slim AS builder" in content
    assert "FROM node:20-slim AS runner" in content
    assert "ARG NEXT_PUBLIC_API_URL=" in content
    assert ".next/standalone" in content
    assert ".next/static" in content
    assert "USER nextjs" in content
    assert 'CMD ["node", "server.js"]' in content


def test_next_config_enables_standalone_output() -> None:
    content = _read("web/next.config.ts")
    assert 'output: "standalone"' in content


def test_compose_wires_api_web_and_profiled_index() -> None:
    content = _read("docker-compose.yml")
    assert "api:" in content
    assert "web:" in content
    assert "index:" in content
    assert 'profiles: ["index"]' in content
    assert "required: false" in content
    assert "./data/index:/app/data/index:ro" in content
    assert "./data/checkpoints:/app/data/checkpoints" in content
    assert "CHECKPOINT_PATH=/app/data/checkpoints/checkpoints.sqlite" in content
    assert "condition: service_healthy" in content
    assert "scripts/download_data.py" in content
    assert "agentic-rag-index --index-dir /tmp/index-build/index" in content


def test_dockerignore_excludes_secrets_eval_and_heavy_artifacts() -> None:
    lines = {
        line.strip()
        for line in _read(".dockerignore").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for entry in ("data/raw", "data/eval", "data/index", "node_modules", ".venv", ".env"):
        assert entry in lines
