from datetime import date

import pandas as pd
import pytest

from market_data import normalize_prices, validate_request


def sample():
    return pd.DataFrame({"time": pd.date_range("2025-01-02", periods=3, tz="Asia/Ho_Chi_Minh"),
                         "open": [100, 110, 100], "high": [105, 115, 103],
                         "low": [98, 99, 95], "close": [102, 100, 96], "volume": [10, 20, 30]})


def test_keeps_calendar_date_and_does_not_guess_price_multiplier():
    got = normalize_prices(sample(), date(2025, 1, 2), date(2025, 1, 4))
    assert got.date.dt.date.tolist() == [date(2025, 1, n) for n in (2, 3, 4)]
    assert got.close.tolist() == [102, 100, 96]


def test_accepts_v6_nullable_pandas_dtypes_without_skipping_validation():
    raw = sample().astype({'volume':'Int64','open':'Float64','high':'Float64','low':'Float64','close':'Float64'})
    got = normalize_prices(raw, date(2025,1,2), date(2025,1,4))
    assert got.close.tolist() == [102, 100, 96]
    raw.loc[1,'volume'] = pd.NA
    with pytest.raises(ValueError):
        normalize_prices(raw, date(2025,1,2), date(2025,1,4))


@pytest.mark.parametrize("issue", ["duplicate", "outside", "bad_ohlc", "missing"])
def test_rejects_unreliable_source_data(issue):
    raw = sample()
    if issue == "duplicate":
        raw.loc[1, "time"] = raw.loc[0, "time"]
    elif issue == "outside":
        raw.loc[0, "time"] = pd.Timestamp("2024-12-31", tz="Asia/Ho_Chi_Minh")
    elif issue == "bad_ohlc":
        raw.loc[1, "close"] = 300
    else:
        raw.loc[1, "volume"] = float("nan")
    with pytest.raises(ValueError):
        normalize_prices(raw, date(2025, 1, 2), date(2025, 1, 4))


def test_rejects_symbol_injection_and_reversed_dates():
    with pytest.raises(ValueError):
        validate_request("FPT;OTHER", date(2025, 1, 1), date(2025, 2, 1))
    with pytest.raises(ValueError):
        validate_request("FPT", date(2025, 2, 1), date(2025, 1, 1))
