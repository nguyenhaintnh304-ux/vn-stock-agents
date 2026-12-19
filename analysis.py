"""Deterministic price analysis; agents do not calculate financial metrics."""
import numpy as np
import pandas as pd


def clean_prices(frame: pd.DataFrame) -> pd.DataFrame:
    """Accept the normalized contract: date, close. No guessed price units."""
    if not {"date", "close"}.issubset(frame.columns):
        raise ValueError("Du lieu phai co hai cot date va close.")
    prices = frame.loc[:, ["date", "close"]].copy()
    prices["date"] = pd.to_datetime(prices["date"], errors="raise")
    prices["close"] = pd.to_numeric(prices["close"], errors="raise")
    if prices.isna().any().any() or not np.isfinite(prices["close"]).all():
        raise ValueError("Du lieu co gia tri thieu hoac vo han.")
    if prices["date"].duplicated().any():
        raise ValueError("Du lieu trung ngay; can kiem tra nguon.")
    if (prices["close"] <= 0).any():
        raise ValueError("Gia dong cua phai lon hon 0.")
    if len(prices) < 3:
        raise ValueError("Can it nhat 3 phien de tinh bien dong.")
    return prices.sort_values("date").set_index("date")


def compare_prices(frames: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Use only shared sessions; return metrics and normalized growth series."""
    if not 1 <= len(frames) <= 3:
        raise ValueError("Ban dau chi ho tro 1 den 3 ma co phieu.")
    cleaned = {symbol: clean_prices(frame)["close"] for symbol, frame in frames.items()}
    common = pd.concat(cleaned, axis=1, join="inner").sort_index()
    if len(common) < 3:
        raise ValueError("Khong du 3 phien chung de so sanh.")
    rows = []
    for symbol in common.columns:
        close = common[symbol]
        daily_returns = close.pct_change().dropna()
        rows.append({
            "symbol": symbol,
            "start": str(common.index[0].date()),
            "end": str(common.index[-1].date()),
            "sessions": len(close),
            "excluded_sessions": len(cleaned[symbol]) - len(close),
            "price_return_pct": float((close.iloc[-1] / close.iloc[0] - 1) * 100),
            "daily_volatility_pct": float(daily_returns.std(ddof=1) * 100),
            "max_drawdown_pct": float((close / close.cummax() - 1).min() * 100),
        })
    return pd.DataFrame(rows), (common / common.iloc[0] - 1) * 100
