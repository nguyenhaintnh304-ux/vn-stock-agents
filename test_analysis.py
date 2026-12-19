import numpy as np
import pandas as pd
import pytest
from analysis import compare_prices


def frame(dates, prices):
    return pd.DataFrame({"date": dates, "close": prices})


def test_return_drawdown_and_sample_volatility():
    metrics, growth = compare_prices({"TEST": frame(
        ["2025-01-01", "2025-01-02", "2025-01-03"], [100, 120, 90])})
    row = metrics.iloc[0]
    assert row.price_return_pct == pytest.approx(-10)
    assert row.max_drawdown_pct == pytest.approx(-25)
    assert row.daily_volatility_pct == pytest.approx(np.std([.2, -.25], ddof=1) * 100)
    assert growth.iloc[0, 0] == 0


def test_comparison_uses_only_shared_sessions():
    metrics, _ = compare_prices({
        "A": frame(pd.date_range("2025-01-01", periods=4), [50, 100, 110, 120]),
        "B": frame(pd.date_range("2025-01-02", periods=3), [200, 210, 240]),
    })
    assert metrics.sessions.tolist() == [3, 3]
    assert metrics.excluded_sessions.tolist() == [1, 0]
    assert metrics.price_return_pct.tolist() == pytest.approx([20, 20])


@pytest.mark.parametrize("prices", [[1, 0, 2], [1, None, 2], [1, np.inf, 2]])
def test_reject_bad_prices(prices):
    with pytest.raises(ValueError):
        compare_prices({"A": frame(pd.date_range("2025-01-01", periods=3), prices)})


def test_reject_duplicate_sessions():
    with pytest.raises(ValueError, match="trung ngay"):
        compare_prices({"A": frame(["2025-01-01"] * 3, [1, 2, 3])})
