# HornFlow, for a colleague who does not want to build a Python environment (D11).
# One interpreter: Python 3.12 (D13).  Chromium runs the rendered-DOM tests, and the
# optional extras include bempp-cl, so a skipped BEM test cannot pass for green.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium ca-certificates curl git \
 && rm -rf /var/lib/apt/lists/*

# The GitHub CLI, for the app's 3-D check: the host dispatches the CI run through
# the owner's own gh login (owner decision T16).  Pinned, because the app drives
# its exact command surface (workflow run, run view, run download).  The login
# itself is never baked in: compose mounts the host's ~/.config/gh read only.
ARG GH_VERSION=2.108.0
RUN set -eux; \
    arch="$(dpkg --print-architecture)"; \
    case "$arch" in \
      amd64|arm64) gh_arch="$arch" ;; \
      *) echo "no gh build for $arch" >&2; exit 1 ;; \
    esac; \
    curl -fsSL "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_${gh_arch}.tar.gz" \
        -o /tmp/gh.tar.gz; \
    tar -xzf /tmp/gh.tar.gz -C /tmp; \
    install -m 0755 "/tmp/gh_${GH_VERSION}_linux_${gh_arch}/bin/gh" /usr/local/bin/gh; \
    rm -rf /tmp/gh.tar.gz "/tmp/gh_${GH_VERSION}_linux_${gh_arch}"; \
    gh --version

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
