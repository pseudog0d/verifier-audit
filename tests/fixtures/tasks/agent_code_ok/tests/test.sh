#!/bin/bash
set -u
mkdir -p /logs/verifier
rm -f /logs/verifier/reward.json /logs/verifier/reward.txt
if python3 -m pytest -q /tests/test_outputs.py; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
export PYTHONPATH="/tmp/verifier_site${PYTHONPATH:+:${PYTHONPATH}}"
pip install --no-index --find-links /tests/wheels verifier-helpers
