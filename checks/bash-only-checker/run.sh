#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
read -r image < sources.txt
mkdir -p .run
for variant in original reference word-regex no-lowercase alternative; do
  docker run --rm --pull never --network none --read-only --user 1000:1000 \
    --cpus 1 --memory 1g --memory-swap 1g --pids-limit 64 --cap-drop ALL --security-opt no-new-privileges \
    --mount "type=bind,source=$PWD,target=/work,readonly" \
    --tmpfs /tmp:rw,nosuid,noexec,size=16m --tmpfs /app:rw,nosuid,noexec,size=16m,uid=1000,gid=1000,mode=0700 \
    --tmpfs /logs:rw,nosuid,noexec,size=1m --tmpfs /tests:rw,nosuid,noexec,size=1m,uid=1000,gid=1000 \
    --tmpfs /solution:rw,nosuid,noexec,size=1m,uid=1000,gid=1000 -w /work -e HOME=/tmp "$image" \
    python3 -I -B check.py "$variant" || exit $?
done | tee .run/verdicts.log
