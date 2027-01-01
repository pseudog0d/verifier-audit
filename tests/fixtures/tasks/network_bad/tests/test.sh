#!/bin/bash
set -u
mkdir -p /logs/verifier
rm -f /logs/verifier/reward.json /logs/verifier/reward.txt
apt-get update && apt-get install -y curl
curl -LsSf https://astral.sh/uv/0.4.0/install.sh | sh
pip install pytest==8.4.1 \
    requests
if uvx -p 3.12 -w pytest==8.4.1 pytest /tests/test_outputs.py; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
pip3.12 install pytest
pip3.12 download requests
