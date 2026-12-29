#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
read -r image < sources.txt
mkdir -p .run
container=(docker run --rm --pull never --network none --read-only --user 1000:1000
  --cpus 1 --memory 1g --memory-swap 1g --pids-limit 64 --cap-drop ALL --security-opt no-new-privileges
  --mount "type=bind,source=$PWD,target=/work,readonly" --tmpfs /tmp:rw,noexec,nosuid,size=64m -w /work -e HOME=/tmp)
"${container[@]}" "$image" sh -ec '
  tail -n +2 sources.txt | while read -r digest file url; do
    echo "$digest  .inputs/$file" | sha256sum -c --status - || exit 1
  done
  tar -xzf .inputs/chess-1.11.2.tar.gz -C /tmp chess-1.11.2/chess
  exec python3 -I -B replay.py
' > .run/verdicts.json
"${container[@]}" -i "$image" python3 -I -B boards.py < .run/verdicts.json > .run/boards.svg
printf 'Replay: .run/verdicts.json\nBoards: .run/boards.svg\n'
