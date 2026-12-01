"""The Docker path for a colleague (plan task 0.9, decision D11).

One image, two services: the app, published on 127.0.0.1 only, and the checks.
The build is slow, so this is a static test; the pull request carries one real
``docker compose run --rm check`` and its last lines.

Run standalone:   python3 tests/test_packaging.py
Run under pytest: python3 -m pytest tests/test_packaging.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

COMPOSE = ROOT / "docker-compose.yml"
DOCKERFILE = ROOT / "Dockerfile"
README = ROOT / "README.md"
OPTIONAL = ROOT / "requirements-optional.txt"


def test_the_compose_app_binds_loopback_only_and_check_runs_the_check():
    data = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    services = data["services"]
    assert set(services) == {"app", "check"}
    assert services["app"]["ports"] == ["127.0.0.1:8765:8765"]
    assert services["check"]["command"] == ["tools/check.sh"]
    assert services["check"]["volumes"] == [".:/src"]
    assert services["check"]["working_dir"] == "/src"
    assert services["check"]["environment"]["HORNFLOW_PYTHON"] == \
        "/app/.venv/bin/python3"
    for name in services:
        assert services[name]["build"] == "."


def test_the_image_is_python_312_and_installs_the_optional_extras():
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in text
    assert "chromium" in text, "the rendered-DOM tests need a browser"
    assert "requirements-optional.txt" in text, "bempp-cl must be installed"
    assert "/app/.venv/bin/python3" in text, "tools/check.sh expects .venv"


def test_bempp_is_the_optional_extra_of_this_phase():
    lines = [ln.strip() for ln in OPTIONAL.read_text(encoding="utf-8").splitlines()]
    assert "bempp-cl==0.4.2" in lines


def test_the_readme_has_the_three_line_docker_path():
    text = README.read_text(encoding="utf-8")
    assert "docker compose build" in text
    assert "docker compose run --rm app" in text
    assert "docker compose run --rm check" in text
    assert "127.0.0.1" in text
