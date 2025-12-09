#!/usr/bin/env bash
# Run pytest and collect basic metrics
pytest -q
python - << 'PY'
import json, os, glob
res = {}
for p in glob.glob('results/*.json'):
    with open(p) as f:
        res[os.path.basename(p)] = json.load(f)
with open('results/aggregated_metrics.json','w') as f:
    json.dump(res,f,indent=2)
print('Aggregated metrics written to results/aggregated_metrics.json')
PY
