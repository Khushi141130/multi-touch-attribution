import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mta.config import load_scenario  # noqa: E402


@pytest.fixture(scope="session")
def scenario():
    return load_scenario(ROOT / "config" / "ecommerce.yaml")
