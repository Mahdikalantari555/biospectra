import sys
from pathlib import Path

import pytest

SHARED = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SHARED))

from s2_l2a_fixture import load_s2_l2a_fixture  # noqa: E402


@pytest.fixture(scope="session")
def s2_l2a_fixture():
    return load_s2_l2a_fixture()