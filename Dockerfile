# HornFlow, for a colleague who does not want to build a Python environment (D11).
# One interpreter: Python 3.12 (D13).  Chromium runs the rendered-DOM tests, and the
# optional extras include bempp-cl, so a skipped BEM test cannot pass for green.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium ca-certificates git \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt requirements-dev.txt requirements-optional.txt ./
# tools/check.sh insists on .venv/bin/python3, so the image has the same layout a
# developer's checkout does.
RUN python3 -m venv /app/.venv \
 && /app/.venv/bin/python3 -m pip install --no-cache-dir --upgrade pip \
 && /app/.venv/bin/python3 -m pip install --no-cache-dir \
        -r requirements.txt -r requirements-dev.txt -r requirements-optional.txt

COPY . .
# The check service bind-mounts the repository, which is owned by the host user
# while the container runs as root; git refuses such a repository without this.
RUN git config --system --add safe.directory '*'

EXPOSE 8765
CMD ["/app/.venv/bin/python3", "-m", "hornflow.app", "--run-root", "runs", "--port", "8765"]
