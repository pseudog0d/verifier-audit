#!/bin/bash
mkdir -p /logs/verifier
# reward.json is never cleared here
if python3 -m pytest -q /tests/test_outputs.py; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
