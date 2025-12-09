"""
Pytest configuration with shared fixtures
"""

import pytest
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from logistics_v2.models import RouteRequest, AlgorithmChoice
from logistics_v2.handler import RouteHandler
import json


@pytest.fixture
def route_handler():
    """Create a RouteHandler instance"""
    return RouteHandler(max_retries=3, initial_backoff_ms=50)


@pytest.fixture
def data_dir():
    """Return path to data directory"""
    return Path(__file__).parent.parent / "data"


@pytest.fixture
def test_cases(data_dir):
    """Load test cases from test_data.json"""
    with open(data_dir / "test_data.json") as f:
        return json.load(f)


@pytest.fixture
def small_positive_graph_path(data_dir):
    return str(data_dir / "small_positive_graph.json")


@pytest.fixture
def negative_weight_graph_path(data_dir):
    return str(data_dir / "negative_weight_graph.json")


@pytest.fixture
def disconnected_graph_path(data_dir):
    return str(data_dir / "disconnected_graph.json")


@pytest.fixture
def medium_graph_path(data_dir):
    return str(data_dir / "medium_graph.json")
