#!/bin/sh
# Project-local Linux Python for the design sandbox (run inside WSL). Touches only .tools/linux.
set -eu
cd "$(dirname "$0")/.."
D="$PWD/.tools/linux"; mkdir -p "$D"; cd "$D"
if [ ! -x uv ]; then
  curl -sSL -o uv.tgz https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-unknown-linux-musl.tar.gz
  curl -sSL -o uv.sha https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-unknown-linux-musl.tar.gz.sha256
  [ "$(cut -d' ' -f1 uv.sha)" = "$(sha256sum uv.tgz | cut -d' ' -f1)" ] || { echo "checksum mismatch"; exit 1; }
  tar xzf uv.tgz --strip-components=1
fi
trap 'rm -rf "$UV_CACHE_DIR"' EXIT
export UV_PYTHON_INSTALL_DIR="$D/py" UV_CACHE_DIR="$(mktemp -d /tmp/toys-uv.XXXXXX)" UV_LINK_MODE=copy UV_NO_CONFIG=1
[ -x venv/bin/python ] || ./uv venv -q --python 3.12 venv
./uv pip install -q --python venv/bin/python build123d==0.13.0 trimesh manifold3d shapely scipy
venv/bin/python -c "import build123d, manifold3d, shapely; print('sandbox ready')"
