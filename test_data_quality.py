from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from answers import answer_question
from charts import price_volume_chart
from data_quality import price_label, quality_rows
from market_data import attach_verified_metadata, normalize_prices, price_basis_text

VN = ZoneInfo('Asia/Ho_Chi_Minh')
CONTRACT = {'units': {**{c: 'thousand_vnd' for c in ['open','high','low','close']}, 'volume':'volume'}}


def raw_prices():
    frame = pd.DataFrame({'time':pd.date_range('2026-12-04',periods=5,tz=VN),
                          'open':[18]*5,'high':[18.5]*5,'low':[17.9]*5,
                          'close':[18.45]*5,'volume':[100]*5})
    frame.attrs.update(source='fhsc',profile='v6',last_bar_partial=False)
    return frame


@pytest.mark.parametrize('issue', ['contract', 'profile', 'source', 'unverified'])
def test_unknown_units_or_source_fail_closed(issue):
    raw = raw_prices()
    contract = CONTRACT
    if issue == 'contract':
        contract = {'units':{}}
    elif issue == 'profile':
        raw.attrs['profile'] = 'v5'
    elif issue == 'source':
        raw.attrs['source'] = 'other'
    else:
        raw.attrs['price_unit_unverified'] = True
    with pytest.raises(ValueError):
        attach_verified_metadata(raw, contract, datetime(2026,12,8,21,tzinfo=VN))


def test_preserve_source_prices_and_convert_for_display_exactly_once():
    raw, audit = attach_verified_metadata(raw_prices(), CONTRACT, datetime(2026,12,8,21,tzinfo=VN))
    frame = normalize_prices(raw, date(2026,12,4), date(2026,12,8))
    frame.attrs.update(audit)
    assert frame.close.iloc[-1] == 18.45
    assert price_label(18.45, frame) == '18.450 đồng/cổ phiếu'
    assert list(price_volume_chart(frame, 'MBB').data[0].close) == [18450]*5
    answer = answer_question({'MBB':SimpleNamespace(frame=frame)}, [], 'Giá cao nhất MBB')
    assert '**18.500 đồng/cổ phiếu**' in answer.text
    assert price_basis_text(audit).startswith('Chưa xác nhận')


@pytest.mark.parametrize('hour, partial, expected', [(10,False,4), (21,True,4), (21,False,5)])
def test_exclude_unfinished_or_today_before_conservative_cutoff(hour, partial, expected):
    raw = raw_prices()
    raw.attrs['last_bar_partial'] = partial
    frame, audit = attach_verified_metadata(raw, CONTRACT, datetime(2026,12,8,hour,tzinfo=VN))
    assert len(frame) == expected
    assert audit['excluded_unfinished_dates'] == (['2026-12-08'] if expected == 4 else [])


def test_basis_requires_explicit_metadata_for_all_price_columns():
    assert price_basis_text({}).startswith('Chưa xác nhận')
    assert price_basis_text({'column_basis':{'close':'adjusted'}}).startswith('Chưa xác nhận')
    assert price_basis_text({'column_basis':{c:'adjusted' for c in ['open','high','low','close']}}).startswith('Thư viện gắn nhãn')


def item(last_day):
    return SimpleNamespace(frame=pd.DataFrame({'date':pd.to_datetime([last_day]),'close':[18.45]}),
                           source='FHSC',fetched_at='2026-12-08T21:00:00+07:00',audit={},
                           volume_unit='Cổ phiếu',price_basis='Chưa xác nhận')


def test_fetch_time_is_not_data_freshness():
    rows = quality_rows({'MBB':item('2026-11-20')}, '2026-12-08', datetime(2026,12,8,21,tzinfo=VN))
    assert rows[0]['Dòng dữ liệu mới nhất'] == '2026-11-20'
    assert rows[0]['Kiểm tra độ mới'].startswith('Cần kiểm tra')
    assert 'chưa trừ lễ' in rows[0]['Kiểm tra độ mới']


def test_historical_request_is_not_stale_relative_to_today():
    rows = quality_rows({'MBB':item('2026-11-20')}, '2026-11-20', datetime(2026,12,8,21,tzinfo=VN))
    assert rows[0]['Kiểm tra độ mới'].startswith('Có dòng đến mốc yêu cầu')


def test_weekend_is_not_labelled_missing_trading_session():
    rows = quality_rows({'MBB':item('2026-12-04')}, '2026-12-06', datetime(2026,12,8,21,tzinfo=VN))
    assert 'có thể do ngày nghỉ' in rows[0]['Kiểm tra độ mới']
