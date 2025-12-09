#!/bin/bash
# Setup script for appointment scheduler

echo "Setting up Python environment..."
python -m venv venv
source venv/bin/activate  # On Windows, use venv\Scripts\activate
pip install -r requirements.txt

echo "Setup complete."