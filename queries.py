"""Parse a bounded Vietnamese/English stock request into an explicit plan."""
import re
import unicodedata
from datetime import date
from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field

from market_data import validate_request


class QueryPlan(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=3)
    start: date
    end: date
    action: Literal['compare', 'price', 'volume', 'high', 'low']
    closing_only: bool = False


def parse_query(query: str, today: date) -> QueryPlan:
    if not query.strip() or len(query) > 500:
        raise ValueError('Nhập câu lệnh tối đa 500 ký tự.')
    text = ''.join(c for c in unicodedata.normalize('NFD', query.lower().replace('đ', 'd'))
                   if not unicodedata.combining(c))
    symbols = list(dict.fromkeys(re.findall(r'\b[A-Z]{3}\b', query)))
    if not 1 <= len(symbols) <= 3:
        raise ValueError('Câu lệnh cần 1–3 mã viết HOA, ví dụ MBB, BID.')
    if any(term in text for term in ('du bao', 'nen mua', 'lich su', 'moi thoi dai', 'ngay mai')):
        raise ValueError('Chưa hỗ trợ dự báo, tư vấn mua/bán hoặc toàn bộ lịch sử.')
    if 'cao nhat' in text:
        action = 'high'
    elif 'thap nhat' in text:
        action = 'low'
    elif 'khoi luong' in text or 'volume' in text:
        action = 'volume'
    elif 'so sanh' in text or 'compare' in text or 'bien dong' in text:
        action = 'compare'
    elif 'gia' in text or 'price' in text or 'plot' in text:
        action = 'price'
    else:
        raise ValueError('Chưa hiểu thao tác. Hãy hỏi so sánh, biểu đồ giá, khối lượng hoặc giá cao/thấp nhất.')
    dates = re.findall(r'\b\d{4}-\d{2}-\d{2}\b', query)
    if dates:
        if len(dates) != 2:
            raise ValueError('Nhập đủ hai ngày YYYY-MM-DD, hoặc dùng “3 tháng gần nhất”.')
        start, end = [date.fromisoformat(d) for d in dates]
    elif 'ytd' in text or 'tu dau nam' in text:
        start, end = date(today.year, 1, 1), today
    else:
        periods = re.findall(r'\b(\d+)\s*(thang|months?|nam|years?|tuan|weeks?|ngay|days?)\b', text)
        if len(periods) != 1:
            raise ValueError('Ghi rõ khoảng thời gian: “3 tháng gần nhất”, “YTD” hoặc hai ngày YYYY-MM-DD.')
        count, unit = periods[0]
        count = int(count)
        if not 1 <= count <= 730:
            raise ValueError('Khoảng thời gian phải dương và không quá 2 năm.')
        offset = ('months' if unit in ('thang', 'month', 'months') else
                  'years' if unit in ('nam', 'year', 'years') else
                  'weeks' if unit in ('tuan', 'week', 'weeks') else 'days')
        start = (pd.Timestamp(today) - pd.DateOffset(**{offset: count})).date()
        end = today
    for symbol in symbols:
        validate_request(symbol, start, end)
    return QueryPlan(symbols=symbols, start=start, end=end, action=action,
                     closing_only='dong cua' in text)
