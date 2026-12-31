#!/bin/sh
# Installs uv if it is missing and starts the guided setup of vidhi. Git is not needed for this.
set -eu

VERSION="${VIDHI_VERSION:-0.3.0}"
ARCHIVE="${VIDHI_ARCHIVE:-https://github.com/rsoman/vidhi-ai/archive/refs/tags/v$VERSION.tar.gz}"
export PATH="$HOME/.local/bin:$PATH"

command -v uvx >/dev/null 2>&1 || curl -LsSf https://astral.sh/uv/install.sh | sh

# When the script is piped into sh, the answers must come from the keyboard.
if (: </dev/tty) 2>/dev/null; then
  uvx --from "$ARCHIVE" init </dev/tty
else
  uvx --from "$ARCHIVE" init
fi
