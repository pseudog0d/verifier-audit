#!/bin/bash
set -u
mkdir -p /logs/verifier
rm -f /logs/verifier/reward.json /logs/verifier/reward.txt
echo "Dependencies are baked in; no pip install here"
pip install --no-index --find-links /tests/wheels pytest
curl -sf http://localhost:8000/health
curl -sf "http://api:8080/ready"
if python3 -m pytest -q /tests/test_outputs.py; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
pip3.12 install --no-index --find-links /tests/wheels pytest
echo "Run pip3.12 download requests when building the image"
