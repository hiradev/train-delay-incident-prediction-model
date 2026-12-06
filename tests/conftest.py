# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Shared fixtures: a small sample of the real data so tests run in seconds."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from tnr import data  # noqa: E402


@pytest.fixture(scope="session")
def raw_df():
    return data.load_raw()


@pytest.fixture(scope="session")
def raw_sample(raw_df):
    return raw_df.sample(2000, random_state=0).reset_index(drop=True)


@pytest.fixture(scope="session")
def clean_sample(raw_sample):
    return data.clean(raw_sample)
