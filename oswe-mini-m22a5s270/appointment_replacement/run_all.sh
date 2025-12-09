#!/usr/bin/env bash
# Run all tests and produce aggregated metrics and a short summary
pytest -q
python - << 'PY'
import json, glob
from statistics import mean
res_files = glob.glob('results/*.json')
agg = {}
for r in res_files:
    name = r.split('/')[-1]
    with open(r) as f:
        agg[name] = json.load(f)
print('Results files:', list(agg.keys()))
# compute simple metrics
success_rates = [1 if v.get('success') else 0 for v in agg.values()]
print('Success rate:', sum(success_rates)/len(success_rates) if success_rates else 'n/a')
with open('results/aggregated_metrics.json','w') as f:
    json.dump(agg,f,indent=2)
print('Aggregated metrics written to results/aggregated_metrics.json')
PY
