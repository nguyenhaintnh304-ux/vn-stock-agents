"""Investor-facing, conservative source/unit/freshness disclosures."""
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd


def price_label(value: float, frame: pd.DataFrame) -> str:
    if frame.attrs.get('price_unit') == 'thousand_vnd':
        amount = f'{float(value) * 1000:,.2f}'.rstrip('0').rstrip('.')
        amount = amount.replace(',', '_').replace('.', ',').replace('_', '.')
        return amount + ' đồng/cổ phiếu'
    return f'{float(value):.10g} theo đơn vị nguồn (chưa xác minh)'


def quality_rows(data: dict, requested_end, now: datetime) -> list[dict]:
    local_now = now.astimezone(ZoneInfo('Asia/Ho_Chi_Minh'))
    target = min(pd.Timestamp(requested_end).date(), local_now.date())
    rows = []
    for symbol, item in data.items():
        last = pd.Timestamp(item.frame.date.max()).date()
        gap = int(np.busday_count(last, target)) if last < target else 0
        removed = item.audit.get('excluded_unfinished_dates', [])
        if item.audit.get('stale') is True:
            freshness = 'Nguồn/thư viện đánh dấu dữ liệu có thể cũ; cần kiểm tra'
        elif gap >= 3:
            freshness = f'Cần kiểm tra: cách mốc yêu cầu {gap} ngày T2–T6; chưa trừ lễ/nghỉ giao dịch'
        elif last < target:
            freshness = 'Chưa tới mốc yêu cầu; có thể do ngày nghỉ hoặc chưa có phiên mới'
        else:
            freshness = 'Có dòng đến mốc yêu cầu; chưa đối chiếu lịch giao dịch độc lập'
        rows.append({'Mã': symbol, 'Nguồn': item.source, 'Dòng dữ liệu mới nhất': str(last),
                     'Tải về lúc (giờ VN)': item.fetched_at, 'Mốc yêu cầu': str(requested_end),
                     'Giá đóng cửa dòng cuối': price_label(item.frame.sort_values('date').iloc[-1]['close'], item.frame),
                     'Đơn vị khối lượng': item.volume_unit, 'Kiểm tra độ mới': freshness,
                     'Cơ sở giá': item.price_basis, 'Phiên chưa hoàn tất bị loại': ', '.join(removed) or 'Không'})
    return rows
