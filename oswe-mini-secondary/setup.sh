#!/usr/bin/env bash
set -eu
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
