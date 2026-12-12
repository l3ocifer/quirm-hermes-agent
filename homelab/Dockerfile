# quirm-hermes-agent/homelab/Dockerfile
#
# Builds the Hermes-Agent image for **Quirm**, Leo's research /
# benchmarking / capability-expansion agent (Leonardo of Quirm).
# Builds the pinned upstream source with the checked-in homelab adapter patch.
# Run from this repository root with `docker build -f homelab/Dockerfile .`.

# syntax=docker/dockerfile:1

FROM python:3.14-slim-bookworm@sha256:b295aff0442bf828c71e01c8e6f4eab2076635fd84acc31099132efda6baffb7 AS system

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl wget tini git \
      build-essential cmake pkg-config \
      libssl-dev libffi-dev \
      sqlite3 \
      postgresql-client \
      jq ripgrep unzip \
      ffmpeg \
      gnupg lsb-release \
 && rm -rf /var/lib/apt/lists/*

# Upstream Hermes requires a SQLite build with the WAL-reset fix and FTS5.
FROM system AS sqlite-build
RUN curl -fsSL --retry 3 --connect-timeout 15 --max-time 120 \
        https://sqlite.org/2026/sqlite-autoconf-3530400.tar.gz -o /tmp/sqlite.tar.gz \
 && printf '%s  %s\n' '0e9483900e92cd5de8fd48d16bf9200145a61f7fd5be542a5ac81d8a9516eb9c' /tmp/sqlite.tar.gz | sha256sum -c - \
 && tar -xzf /tmp/sqlite.tar.gz -C /tmp \
 && cd /tmp/sqlite-autoconf-3530400 \
 && CFLAGS="-O2 -DSQLITE_ENABLE_FTS3 -DSQLITE_ENABLE_FTS4 -DSQLITE_ENABLE_FTS5 -DSQLITE_ENABLE_RTREE -DSQLITE_ENABLE_COLUMN_METADATA -DSQLITE_ENABLE_MATH_FUNCTIONS" \
    ./configure --prefix=/opt/sqlite-fixed --disable-static \
 && make -j2 && make install

FROM system
COPY --from=sqlite-build /opt/sqlite-fixed/lib/libsqlite3.so.3.53.4 /usr/local/lib/
RUN ln -sf libsqlite3.so.3.53.4 /usr/local/lib/libsqlite3.so.0 \
 && ldconfig \
 && python -c 'import sqlite3; assert sqlite3.sqlite_version_info >= (3, 51, 3); sqlite3.connect(":memory:").execute("CREATE VIRTUAL TABLE smoke USING fts5(text)")'

# kubectl matched to current K3s cluster
ARG KUBECTL_VERSION=v1.34.0
RUN curl -fsSL "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
      -o /usr/local/bin/kubectl \
 && chmod +x /usr/local/bin/kubectl

# Bitwarden CLI (`bw`) — credential lookups against the cluster's
# Vaultwarden (https://warden.leopaska.xyz). Persistent Quirm creds
# arrive via SealedSecrets → envFrom; `bw` is here for ad-hoc lookups
# inside benchmarking / capability-research skills.
ARG BW_VERSION=2026.4.1
RUN ARCH="$(dpkg --print-architecture)" \
 && case "$ARCH" in \
      amd64) BW_ARCH=linux ;; \
      arm64) BW_ARCH=linux-arm64 ;; \
      *) echo "unsupported arch: $ARCH" >&2; exit 1 ;; \
    esac \
 && curl -fsSL "https://github.com/bitwarden/clients/releases/download/cli-v${BW_VERSION}/bw-oss-${BW_ARCH}-${BW_VERSION}.zip" \
        -o /tmp/bw.zip \
 && unzip -q /tmp/bw.zip -d /usr/local/bin \
 && chmod +x /usr/local/bin/bw \
 && rm -f /tmp/bw.zip

# Upstream v1.0.2 peels to this commit. Verify archive bytes before extracting.
# Install editable because upstream intentionally disallows wheel/sdist builds.
RUN pip install --no-cache-dir uv
WORKDIR /opt/hermes
COPY homelab/image/bluebubbles-proxy.patch /tmp/hermes-bluebubbles.patch
RUN commit=750c82d8c6ea29fe0d431cd71d4baef86692eb64 \
 && curl -fsSL --retry 3 --connect-timeout 15 --max-time 180 \
        "https://codeload.github.com/NousResearch/hermes-agent/tar.gz/$commit" -o /tmp/hermes.tar.gz \
 && printf '%s  %s\n' 'c971defd8955161b63197c7b24b775c63b339630572416ea4ebb5baa46737803' /tmp/hermes.tar.gz | sha256sum -c - \
 && tar -xzf /tmp/hermes.tar.gz --strip-components=1 \
      --exclude='*/tests' --exclude='*/apps/docs' --exclude='*/apps/desktop' --exclude='*/.github' \
 && git apply --check /tmp/hermes-bluebubbles.patch \
 && git apply /tmp/hermes-bluebubbles.patch \
 && python scripts/write_install_stamp.py --output install-stamp.json --base-version 1.0.2 \
      --commit "$commit" --distance 0 --source homelab --distribution docker --update-mechanism external \
 && rm -f /tmp/hermes.tar.gz /tmp/hermes-bluebubbles.patch

# Matrix and E2EE follow the release's Linux pins. Keep the existing specialist tools.
# The release lock records required upstream resolver overrides (for example Pillow).
RUN uv sync --python /usr/local/bin/python --frozen --no-default-groups --extra matrix --extra matrix-e2ee \
 && uv export --frozen --no-default-groups --extra matrix --extra matrix-e2ee \
      --no-hashes --no-emit-project --output-file /tmp/hermes-constraints.txt \
 && uv pip install --python .venv/bin/python --no-cache --constraint /tmp/hermes-constraints.txt \
      pgvector psycopg2-binary \
      pandas numpy matplotlib scikit-learn \
 && rm -f /tmp/hermes-constraints.txt

ENV PATH="/opt/hermes/.venv/bin:${PATH}" \
    HERMES_PYTHON=/opt/hermes/.venv/bin/python

COPY homelab/image/smoke_release.py /tmp/hermes-smoke.py
RUN HERMES_HOME=/tmp/hermes-smoke-home PYTHONPATH=/opt/hermes python /tmp/hermes-smoke.py \
 && rm -f /tmp/hermes-smoke.py \
 && rm -rf /tmp/hermes-smoke-home

# Create hermes user
RUN useradd -m -u 1000 -s /bin/bash hermes \
 && mkdir -p /home/hermes/.hermes/workspace /home/hermes/.hermes/skills /data \
 && chown -R hermes:hermes /home/hermes /data

USER hermes
WORKDIR /home/hermes

EXPOSE 3001 9100

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
  CMD curl -fsS http://localhost:3001/health || exit 1

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["hermes", "gateway", "run"]
