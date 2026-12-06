# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""Input schema checks and cleaning assertions (Task 4v)."""

import numpy as np
import pandas as pd
import pytest

from tnr import config, data


def test_raw_data_matches_schema(raw_df):
    data.validate_schema(raw_df)  # raises if a column is missing or mistyped
    assert raw_df.shape == (99998, 32)


def test_schema_rejects_missing_column(raw_sample):
    with pytest.raises(ValueError, match="Missing columns"):
        data.validate_schema(raw_sample.drop(columns=["location"]))


def test_schema_rejects_wrong_dtype(raw_sample):
    bad = raw_sample.copy()
    bad["humidity"] = "high"
    with pytest.raises(ValueError, match="unexpected dtypes"):
        data.validate_schema(bad)


def test_target_is_binary(raw_df):
    assert set(raw_df[config.TARGET].unique()) == {True, False}


def test_cleaning_fixes_corrupted_temperatures(raw_df):
    cleaned = data.clean(raw_df)
    assert (cleaned["temp"] <= 45).all()
    inside = (cleaned["temp"] >= cleaned["temp_min"] - 0.01) & (cleaned["temp"] <= cleaned["temp_max"] + 0.01)
    assert inside.all()


def test_cleaning_standardises_station_codes(raw_df):
    cleaned = data.clean(raw_df)
    for col in ["origin", "dest"]:
        assert not cleaned[col].isin(config.STATION_CODE_FIXES).any()
    assert "SNO" in set(cleaned["dest"])


def test_cleaning_keeps_rows_and_drops_index(raw_df):
    cleaned = data.clean(raw_df)
    assert len(cleaned) == len(raw_df)  # no duplicates exist, so nothing should be lost
    assert config.INDEX_COLUMN not in cleaned.columns
    assert cleaned[config.TARGET].dtype.kind == "i"


def test_cleaning_does_not_touch_valid_temperatures():
    df = pd.DataFrame({"origin": ["KGX"], "dest": ["EDB"], "temp": [12.0],
                       "temp_min": [11.0], "temp_max": [13.0]})
    assert data.clean(df)["temp"].iloc[0] == 12.0
    df.loc[0, "temp"] = 104.0
    assert np.isclose(data.clean(df)["temp"].iloc[0], 12.0)
