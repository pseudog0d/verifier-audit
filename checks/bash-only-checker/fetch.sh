#!/usr/bin/env bash
# Only this step uses the network. Do not execute downloaded code here.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .inputs
if command -v sha256sum >/dev/null; then hash=(sha256sum); else hash=(shasum -a 256); fi
{
  read -r image
  docker pull "$image" </dev/null
  while read -r digest file url; do
    curl -qfsSL --proto '=https' --proto-redir '=https' --max-time 90 "$url" -o ".inputs/$file.part" </dev/null
    printf '%s  %s\n' "$digest" ".inputs/$file.part" | "${hash[@]}" -c -
    mv ".inputs/$file.part" ".inputs/$file"
  done
} < sources.txt
