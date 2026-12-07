# Compatibility and observed environment

## Pinned runtime

| Component | Pin |
| --- | --- |
| Base image | `codercom/code-server:4.146.0-ubuntu` |
| Python extension | `ms-python.python@2026.4.0` (VSIX SHA-256 checked during build) |
| Jupyter extension | `ms-toolsai.jupyter@2025.9.1` (VSIX SHA-256 checked during build) |
| Supporting extensions observed in the base image | `ms-python.debugpy@2026.6.0`, `ms-python.vscode-python-envs@1.46.0`, `ms-toolsai.jupyter-keymap@1.1.2`, `ms-toolsai.jupyter-renderers@1.3.0`, `ms-toolsai.vscode-jupyter-cell-tags@0.1.9`, `ms-toolsai.vscode-jupyter-slideshow@0.1.6` |
| Python | CPython `3.12.3` |
| Kernel | `drip-python`, display name `Python (DRIP)` |
| Runtime packages | Exact versions in `requirements-runtime.txt`; rebuild with `docker compose build --no-cache` only when intentionally refreshing dependency resolution |
| Sales-template packages | `pandas==2.2.3`, `matplotlib==3.9.4` (already included in the runtime lock) |
| Bundled Copilot/Chat | Removed from the image; the base bundled `GitHub.copilot-chat` and its manifest had no single supported global disable setting |

Docker resolved the versioned base tag to `sha256:c33dfc14b6cafb34161357110dc3b674244f701170a4dd1d22a82d2d0893c8aa` during these builds. `Dockerfile` pins the versioned tag; the EMPTY image measurement below is the locally built image ID/digest.

## Values to measure on the demonstration machine

| Measurement | Value |
| --- | --- |
| Built image tag | `notebook-workspace:local` |
| Built image ID/digest | EMPTY — run `docker image inspect notebook-workspace:local --format '{{.Id}} {{json .RepoDigests}}'` |
| Compressed/uncompressed image size | EMPTY — run `docker image ls notebook-workspace:local` and record displayed size |
| Browser and version | EMPTY |
| Host CPU, RAM, and free disk | EMPTY |
| Observed browser results | EMPTY — complete the manual steps in `DEMO_CHECKLIST.md` |

## Compatibility limits

This image targets Docker's Linux container engine and uses pinned Ubuntu/Python packages. Compose requests a 2 CPU and 3 GiB memory ceiling for the service. The runtime has not been claimed as compatible with every browser or host configuration; record the actual demo environment above.
