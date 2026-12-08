#!/bin/bash
set -u
mkdir -p /logs/verifier
rm -f /logs/verifier/reward.json /logs/verifier/reward.txt
if python3 -m pytest -q /tests/test_outputs.py; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
pip install -e /app
PYTHONPATH=/app:/tests python3 -m pytest -q /tests/test_outputs.py
