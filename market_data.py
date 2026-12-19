"""Read and validate daily FHSC prices using the key stored by the official CLI."""
from dataclasses import dataclass, field
from datetime import date, datetime
import re
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd


@dataclass
class PriceData:
    symbol: str
    frame: pd.DataFrame
    fetched_at: str
    source: str = "FHSC / Finhay"
    price_unit: str = "Đơn vị giá theo nguồn; chưa xác nhận"
    price_basis: str = "Chưa xác nhận cách điều chỉnh cổ tức/chia tách"
    volume_unit: str = "Chưa xác nhận đơn vị khối lượng"
    audit: dict = field(default_factory=dict)


def attach_verified_metadata(raw: pd.DataFrame, contract: dict, now: datetime) -> tuple[pd.DataFrame, dict]:
    """Use the installed route contract, never infer units from price magnitude.

    Preserve only whitelisted provenance. Exclude an explicitly unfinished final bar;
    before 18:00 VN also exclude today's daily bar conservatively.
    """
    units = contract.get('units', {})
    if any(units.get(c) != 'thousand_vnd' for c in ('open', 'high', 'low', 'close')):
        raise ValueError('Hợp đồng đơn vị giá đã thay đổi; dừng để kiểm tra trước khi quy đổi.')
    if units.get('volume') != 'volume' or raw.attrs.get('profile') != 'v6':
        raise ValueError('Chưa xác minh được hồ sơ/đơn vị dữ liệu; chưa hiển thị giá quy đổi.')
    if raw.attrs.get('source') != 'fhsc':
        raise ValueError('Nguồn trả về không phải FHSC; cần kiểm tra cấu hình.')
    if raw.attrs.get('price_unit_unverified'):
        raise ValueError('Thư viện báo đơn vị giá chưa được xác minh; dừng quy đổi.')
    from importlib.metadata import version
    audit = {k: raw.attrs[k] for k in ('source', 'route', 'profile', 'column_basis',
             'retrieved_at', 'last_bar_partial', 'stale', 'truncated') if k in raw.attrs}
    audit.update(vnstock_version=version('vnstock'), price_unit='thousand_vnd', volume_unit='shares',
                 unit_evidence='Hợp đồng market.equity.ohlcv trong vnstock đang cài; tài liệu chuẩn hóa Vnstock.',
                 docs_url='https://www.vnstocks.com/docs/vnstock/v6/bo-cot-va-chuan-hoa')
    local_now = now.astimezone(ZoneInfo('Asia/Ho_Chi_Minh'))
    frame = raw.copy()
    removed = []
    if not frame.empty:
        stamps = pd.to_datetime(frame.time)
        if stamps.dt.tz is None:
            stamps = stamps.dt.tz_localize('Asia/Ho_Chi_Minh')
        days = stamps.dt.tz_convert('Asia/Ho_Chi_Minh').dt.date
        mask = pd.Series(False, index=frame.index)
        if raw.attrs.get('last_bar_partial') is True:
            mask |= days.eq(days.max())
        if local_now.hour < 18:
            mask |= days.eq(local_now.date())
        removed = sorted(str(day) for day in set(days[mask]))
        frame = frame.loc[~mask].copy()
    audit['excluded_unfinished_dates'] = removed
    frame.attrs.update(audit)
    return frame, audit


def price_basis_text(attrs: dict) -> str:
    basis = attrs.get('column_basis')
    values = [basis.get(c) for c in ('open', 'high', 'low', 'close')] if isinstance(basis, dict) else []
    if values and all(value == 'adjusted' for value in values):
        return 'Thư viện gắn nhãn giá đã điều chỉnh; chưa đối chiếu độc lập hệ số từng sự kiện.'
    if values and all(value == 'unadjusted' for value in values):
        return 'Thư viện gắn nhãn giá chưa điều chỉnh.'
    return ('Chưa xác nhận điều chỉnh cho bảng FHSC này: metadata thiếu nhãn; '
            'tài liệu Vnstock hiện hành mô tả OHLCV là giá đã điều chỉnh.')


def today_vn() -> date:
    return datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()


def validate_request(symbol: str, start: date, end: date) -> str:
    symbol = symbol.strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", symbol):
        raise ValueError("Bản đầu hỗ trợ mã cổ phiếu gồm 3 chữ, ví dụ FPT hoặc HPG.")
    if start >= end or end > today_vn():
        raise ValueError("Ngày bắt đầu phải trước ngày kết thúc; không chọn ngày tương lai.")
    if (end - start).days > 730:
        raise ValueError("Bản đầu giới hạn mỗi lần tải tối đa 2 năm.")
    return symbol


def normalize_prices(raw: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    required = {"time", "open", "high", "low", "close", "volume"}
    if not required.issubset(raw.columns):
        raise ValueError("Nguồn giá không có đủ time/open/high/low/close/volume.")
    if raw.empty or len(raw) < 3:
        raise ValueError("Nguồn chưa trả đủ 3 phiên để phân tích.")
    frame = raw.loc[:, ["time", "open", "high", "low", "close", "volume"]].copy()
    stamps = pd.to_datetime(frame.pop("time"), errors="raise")
    if stamps.dt.tz is None:
        stamps = stamps.dt.tz_localize("Asia/Ho_Chi_Minh")
    stamps = stamps.dt.tz_convert("Asia/Ho_Chi_Minh")
    frame.insert(0, "date", pd.to_datetime(stamps.dt.date))
    numeric = ["open", "high", "low", "close", "volume"]
    frame[numeric] = frame[numeric].apply(pd.to_numeric, errors="raise")
    if frame.isna().any().any() or not np.isfinite(frame[numeric].to_numpy(dtype='float64', na_value=np.nan)).all():
        raise ValueError("Nguồn có giá trị thiếu/vô hạn; chưa thể tính chỉ số.")
    if frame.date.duplicated().any():
        raise ValueError("Nguồn trả trùng phiên; chưa tự gộp hoặc bỏ dữ liệu.")
    if not frame.date.dt.date.between(start, end).all():
        raise ValueError("Nguồn trả ngày ngoài khoảng yêu cầu.")
    if (frame[["open", "high", "low", "close"]] <= 0).any().any() or (frame.volume < 0).any():
        raise ValueError("Nguồn trả giá không dương hoặc khối lượng âm.")
    eps = 1e-7
    invalid = ((frame.high + eps < frame.low)
               | (frame.high + eps < frame[["open", "close"]].max(axis=1))
               | (frame.low - eps > frame[["open", "close"]].min(axis=1)))
    if invalid.any():
        day = frame.loc[invalid, "date"].iloc[0].date()
        raise ValueError(f"Giá OHLC không khớp ngày {day}; cần đối chiếu nguồn, chưa bỏ phiên.")
    return frame.sort_values("date").reset_index(drop=True)


def fetch_prices(symbol: str, start: date, end: date) -> PriceData:
    symbol = validate_request(symbol, start, end)
    import vnstock_oapi as oapi
    import json
    from vnstock import Market, _core

    status = oapi.source("fhsc").status()  # Does not call the network or reveal keys.
    if not isinstance(status.get("keys"), dict) or not status["keys"]:
        raise ValueError("Chưa thấy API key FHSC. Chạy setup-fhsc.ps1 trong terminal riêng.")
    raw = Market("fhsc").equity(symbol).ohlcv(
        start=start.isoformat(), end=end.isoformat(), interval="1D", floating=None, compat='v6')
    if raw.attrs.get("truncated"):
        raise ValueError("Nguồn báo dữ liệu bị cắt; chưa coi là đủ khoảng phân tích.")
    now = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    contract = json.loads(_core.contract_route('market.equity.ohlcv') or '{}')
    checked, audit = attach_verified_metadata(raw, contract, now)
    normalized = normalize_prices(checked, start, end)
    normalized.attrs.update(audit)
    return PriceData(symbol=symbol, frame=normalized,
                     fetched_at=now.isoformat(timespec='seconds'),
                     price_unit='Nghìn đồng/cổ phiếu (bảng nguồn); giao diện giá quy đổi sang đồng/cổ phiếu',
                     volume_unit='Cổ phiếu', price_basis=price_basis_text(audit), audit=audit)
