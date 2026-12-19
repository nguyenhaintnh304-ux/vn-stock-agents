from datetime import date

import pytest

from queries import parse_query


def test_vietnamese_relative_period():
    plan = parse_query('Vẽ biểu đồ giá và khối lượng MBB, BID trong 3 tháng gần nhất', date(2026, 11, 22))
    assert plan.symbols == ['MBB', 'BID']
    assert plan.start == date(2026, 8, 22)
    assert plan.end == date(2026, 11, 22)
    assert plan.action == 'volume'


def test_ytd_and_explicit_period():
    assert parse_query('So sánh MBB BID YTD', date(2026, 11, 22)).start == date(2026, 1, 1)
    plan = parse_query('Giá cao nhất MBB từ 2026-01-01 đến 2026-06-01', date(2026, 11, 22))
    assert plan.action == 'high' and plan.end == date(2026, 6, 1)
    assert parse_query('Giá đóng cửa cao nhất MBB trong 3 tháng', date(2026, 11, 22)).closing_only


@pytest.mark.parametrize('query', [
    'So sánh MBB BID', 'Giá MBB 3 năm', 'Giá MBB 0 tháng', 'Giá MBB FPT BID ACB 3 tháng',
    'Dự báo MBB 3 tháng', 'Giá MBB 2026-01-01', 'EPS MBB 3 tháng',
])
def test_reject_unsupported_query(query):
    with pytest.raises(ValueError):
        parse_query(query, date(2026, 11, 22))
