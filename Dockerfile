FROM codercom/code-server:4.146.0-ubuntu

ARG PYTHON_DEB_VERSION=3.12.3-1ubuntu0.18

USER root

ENV DEBIAN_FRONTEND=noninteractive \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:${PATH} \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CODE_SERVER_VERSION=4.146.0 \
    PYTHON_VERSION=3.12.3

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        ca-certificates \
        curl \
        python3.12=${PYTHON_DEB_VERSION} \
        python3.12-venv=${PYTHON_DEB_VERSION} \
    && rm -rf /var/lib/apt/lists/*

# The pinned code-server base bundles GitHub Copilot Chat. It has no verified
# global setting to disable its panel, so remove that built-in AI extension.
RUN rm -rf /usr/lib/code-server/lib/vscode/extensions/copilot

COPY requirements-runtime.txt /tmp/requirements-runtime.txt
RUN python3.12 -m venv /opt/venv \
    && /opt/venv/bin/python -m pip install --no-cache-dir -r /tmp/requirements-runtime.txt \
    && rm /tmp/requirements-runtime.txt

ARG PYTHON_EXTENSION_VERSION=2026.4.0
ARG JUPYTER_EXTENSION_VERSION=2025.9.1
ARG PYTHON_EXTENSION_SHA256=232aeafb01f069824fdd92d3e628c1c442bbcfa1d3cc945ff97076340bb2b4a6
ARG JUPYTER_EXTENSION_SHA256=110660656944c4ab0ff687db488c2e8c59c67ec121dcf09bcaa54b6edd9ce71f

RUN set -eu; \
    mkdir -p /tmp/extensions; \
    curl --fail --location --retry 3 \
      "https://open-vsx.org/api/ms-python/python/${PYTHON_EXTENSION_VERSION}/file/ms-python.python-${PYTHON_EXTENSION_VERSION}.vsix" \
      --output /tmp/extensions/python.vsix; \
    curl --fail --location --retry 3 \
      "https://open-vsx.org/api/ms-toolsai/jupyter/${JUPYTER_EXTENSION_VERSION}/file/ms-toolsai.jupyter-${JUPYTER_EXTENSION_VERSION}.vsix" \
      --output /tmp/extensions/jupyter.vsix; \
    echo "${PYTHON_EXTENSION_SHA256}  /tmp/extensions/python.vsix" | sha256sum --check --strict; \
    echo "${JUPYTER_EXTENSION_SHA256}  /tmp/extensions/jupyter.vsix" | sha256sum --check --strict

USER coder
RUN code-server --install-extension /tmp/extensions/python.vsix \
    && code-server --install-extension /tmp/extensions/jupyter.vsix

USER root
RUN rm -rf /tmp/extensions

COPY scripts/register-kernel.sh /usr/local/bin/register-kernel
RUN chmod 0755 /usr/local/bin/register-kernel \
    && /usr/local/bin/register-kernel \
    && mkdir -p /opt/templates /home/coder/project /home/coder/results \
    && chown -R coder:coder /home/coder/project /home/coder/results

COPY scripts/entrypoint.sh /usr/local/bin/notebook-entrypoint
RUN chmod 0755 /usr/local/bin/notebook-entrypoint

COPY runtime /opt/notebook-runtime/runtime
RUN chown -R coder:coder /opt/notebook-runtime

RUN mkdir -p /home/coder/.local/share/code-server/User
COPY examples/sales-analysis/.vscode/settings.json /home/coder/.local/share/code-server/User/settings.json
RUN chown coder:coder /home/coder/.local/share/code-server/User/settings.json

ENV WORKSPACE_DIR=/home/coder/project \
    RESULTS_DIR=/home/coder/results \
    KERNEL_NAME=drip-python \
    JUPYTER_PATH=/opt/venv/share/jupyter \
    PATH=/opt/venv/bin:${PATH} \
    PYTHONPATH=/opt/notebook-runtime

EXPOSE 8080 9090
WORKDIR /home/coder/project
USER coder

ENTRYPOINT ["/usr/local/bin/notebook-entrypoint"]
