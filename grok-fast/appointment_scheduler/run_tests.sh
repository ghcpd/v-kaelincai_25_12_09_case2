#!/bin/bash
# Run tests for appointment scheduler

source venv/bin/activate
pytest tests/ -v --tb=short