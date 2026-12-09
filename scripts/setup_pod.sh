#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 0 ]]; then
  echo 'Usage: bash scripts/setup_pod.sh' >&2
  echo 'Install the Git, Caddy, staging, and transfer tools on the Runpod Pod.' >&2
  if [[ $# -eq 1 && ( $1 == --help || $1 == -h ) ]]; then
    exit 0
  fi
  exit 2
fi

if [[ $(id -u) != 0 ]]; then
  echo 'Run setup as root in the Runpod Pod terminal.' >&2
  exit 2
fi

workspace=/workspace
repo_dir="$workspace/runpod-b300-qwen4-35b-a3b"
repo_url=https://github.com/donvito/runpod-b300-qwen4-35b-a3b.git

require_workspace() {
  if ! findmnt --mountpoint "$workspace" >/dev/null; then
    echo "Attach the Runpod network volume at $workspace before running setup." >&2
    exit 2
  fi
}

install_packages() {
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$@"
}

if command -v findmnt >/dev/null; then
  require_workspace
fi

packages=()
command -v git >/dev/null || packages+=(git)
command -v curl >/dev/null || packages+=(curl ca-certificates)
command -v findmnt >/dev/null || packages+=(util-linux)
command -v ps >/dev/null || packages+=(procps)
command -v python3 >/dev/null || packages+=(python3)
command -v caddy >/dev/null || packages+=(caddy)
if [[ ${#packages[@]} -gt 0 ]]; then
  install_packages "${packages[@]}"
fi
require_workspace

if [[ ! -e $repo_dir && ! -L $repo_dir ]]; then
  git clone "$repo_url" "$repo_dir"
fi
if [[ ! -f $repo_dir/.env.example || ! -f $repo_dir/scripts/serve.sh ]]; then
  echo "The directory $repo_dir is incomplete. Back it up before running setup again." >&2
  exit 2
fi
if [[ ! -e $repo_dir/.env && ! -L $repo_dir/.env ]]; then
  (umask 077; cp -n "$repo_dir/.env.example" "$repo_dir/.env")
  echo 'Created .env. Set IMAGE_DIGEST to the deployed digest and confirm the benchmark rate.'
fi

venv="$repo_dir/.venv"
if [[ ! -x $venv/bin/python ]] || ! "$venv/bin/python" -m pip --version >/dev/null 2>&1; then
  venv_python=python3
  if ! python3 -c 'import ensurepip' >/dev/null 2>&1; then
    install_packages python3-venv
    venv_python=/usr/bin/python3
  fi
  "$venv_python" -m venv "$venv"
fi
"$venv/bin/python" -m pip install huggingface_hub pyarrow

if ! command -v runpodctl >/dev/null; then
  installer=$(mktemp)
  trap 'rm -f -- "$installer"' EXIT
  curl --proto '=https' -fsSL https://cli.runpod.net -o "$installer"
  bash "$installer"
fi

printf '\nPod setup complete. Checkout: %s\n' "$repo_dir"
printf 'For staging tools, activate the venv with: source %q\n' "$venv/bin/activate"
echo 'Use the README to start vLLM, run benchmarks, or start the HTTPS gateway.'
