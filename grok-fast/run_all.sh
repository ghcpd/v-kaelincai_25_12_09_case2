#!/bin/bash
# Run all projects and collect artifacts

echo "Running legacy system..."
cd issue_project
python -m venv venv_legacy
source venv_legacy/bin/activate
pip install -r requirements.txt
pytest --json-report --json-report-file=../results/results_pre.json
deactivate

echo "Running new system..."
cd ../appointment_scheduler
python -m venv venv_new
source venv_new/bin/activate
pip install -r requirements.txt
pytest --json-report --json-report-file=../results/results_post.json
deactivate

echo "Generating compare report..."
python compare.py  # Assume we create this