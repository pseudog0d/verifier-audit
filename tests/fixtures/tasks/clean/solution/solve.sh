#!/bin/bash
python3 -c 'import json; print(json.dumps({"total": sum(int(x) for x in open("/app/input.txt").read().split())}))' > /app/answer.json
