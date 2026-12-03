"""Contract tests for ESPET backend production deployment artifacts."""

from pathlib import Path

import yaml

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent


def test_dockerfile_arm64_and_layer_caching():
    dockerfile = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")

    assert "FROM python:3.11-slim-bookworm" in dockerfile
    assert "OMP_NUM_THREADS=2" in dockerfile
    assert "CT2_NUM_THREADS=2" in dockerfile
    assert "HF_HOME=/root/.cache/huggingface" in dockerfile
    assert "FASTEMBED_CACHE_PATH=/root/.cache/fastembed" in dockerfile
    assert "ffmpeg" in dockerfile
    assert "curl" in dockerfile
    assert "libgles2" in dockerfile
    assert "libegl1" in dockerfile

    # Dependencies must be copied and installed before application source for layer cache reuse
    req_pos = dockerfile.index("COPY requirements.txt .")
    src_pos = dockerfile.index("COPY . .")
    assert req_pos < src_pos

    assert "--proxy-headers" in dockerfile
    assert "--forwarded-allow-ips" in dockerfile


def test_compose_single_service_loopback_and_persistence():
    compose = yaml.safe_load((BACKEND_DIR / "docker-compose.yml").read_text(encoding="utf-8"))

    services = compose["services"]
    assert list(services.keys()) == ["backend"]

    svc = services["backend"]
    assert svc["container_name"] == "espet-backend"
    assert svc["restart"] == "unless-stopped"
    assert svc["ports"] == ["127.0.0.1:8000:8000"]
    assert ".env" in svc["env_file"]

    volumes = set(svc["volumes"])
    assert "./data:/app/data" in volumes
    assert "./db:/app/db" in volumes
    assert "./.env:/app/.env:ro" in volumes
    assert "./.cache:/root/.cache" in volumes
    assert "./.cache/insightface:/root/.insightface" in volumes

    reqs = (BACKEND_DIR / "requirements.txt").read_text(encoding="utf-8")
    for pkg in ("insightface", "onnxruntime", "opencv-python-headless", "mediapipe"):
        assert any(
            line.strip().startswith(pkg) for line in reqs.splitlines()
        ), f"{pkg} must be enabled in requirements.txt"

    hc_cmd = svc["healthcheck"]["test"]
    assert "http://127.0.0.1:8000/health" in hc_cmd


def test_dockerignore_excludes_local_state_and_secrets():
    ignore_lines = {
        line.strip()
        for line in (BACKEND_DIR / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for required in {".env", "venv/", ".venv/", "node_modules/", "tests/", "db/*.db", "data/", ".cache/"}:
        assert required in ignore_lines


def test_caddyfile_reverse_proxy_and_streaming():
    caddyfile = (BACKEND_DIR / "deploy" / "Caddyfile").read_text(encoding="utf-8")

    assert "encode zstd gzip" in caddyfile
    assert "reverse_proxy 127.0.0.1:8000" in caddyfile
    assert "flush_interval -1" in caddyfile
    assert "header_up X-Real-IP {remote_host}" in caddyfile


def test_deploy_workflow_triggers_secrets_and_healthcheck():
    workflow = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "deploy-backend.yml").read_text(encoding="utf-8"))

    # PyYAML 1.1 parses unquoted `on:` key as True
    triggers = workflow.get("on") or workflow.get(True)
    assert "workflow_dispatch" in triggers
    assert triggers["push"]["branches"] == ["main"]
    assert "espet-backend/**" in triggers["push"]["paths"]
    assert ".github/workflows/deploy-backend.yml" in triggers["push"]["paths"]

    step = workflow["jobs"]["deploy"]["steps"][0]
    with_cfg = step["with"]
    assert with_cfg["host"] == "${{ secrets.ORACLE_VM_HOST }}"
    assert with_cfg["username"] == "${{ secrets.ORACLE_VM_USER }}"
    assert with_cfg["key"] == "${{ secrets.ORACLE_VM_SSH_KEY }}"

    script = with_cfg["script"]
    assert "kiri compose up -d --build" in script
    assert "http://127.0.0.1:8000/health" in script
    assert "kiri logs espet-backend --tail 50" in script


def test_deployment_runbook_exists():
    assert (REPO_ROOT / "docs" / "ORACLE_KIRI_DEPLOYMENT.md").is_file()



