from datetime import datetime
from decimal import Decimal
import sqlite3
from zoneinfo import ZoneInfo

import pytest

from portfolio import PortfolioStore, validate_holding, valuation

NOW=datetime(2026,12,10,16,tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))


def quote(symbol,price,stamp='2026-12-09T15:00:00+07:00'):
    return {'symbol':symbol,'price_vnd':str(price),'observed_at':stamp,
            'fetched_at':'2026-12-10T16:00:00+07:00','unit':'vnd_per_share','source':'FHSC / Finhay'}


def test_average_price_update_replaces_instead_of_adding_quantity_and_persists(tmp_path):
    path=tmp_path/'private.sqlite3'
    store=PortfolioStore(path)
    store.add_watch('MBB')
    store.add_watch('MBB')
    store.save_holding('MBB','20000.01',3)
    store.save_holding('MBB','21000.50',5)
    reopened=PortfolioStore(path)
    assert reopened.watchlist()==['MBB']
    assert reopened.holdings()[0]['quantity']==5
    assert reopened.holdings()[0]['average_price']=='21000.50'
    reopened.remove('watchlist','MBB')
    assert reopened.watchlist()==[] and len(reopened.holdings())==1


def test_zero_pnl_and_decimal_precision():
    item=validate_holding('MBB','20000.01',3)
    result=valuation([item],{'MBB':quote('MBB','20000.01')},NOW)
    assert result['total_cost_vnd']==Decimal('60000.03')
    assert result['total_pnl_vnd']==0 and result['total_pnl_pct']==0


def test_profit_and_loss_are_weighted_by_cost_not_average_percentages():
    holdings=[validate_holding('MBB',10000,100),validate_holding('BID',30000,100)]
    result=valuation(holdings,{'MBB':quote('MBB',20000),'BID':quote('BID',15000)},NOW)
    assert result['total_cost_vnd']==4000000
    assert result['total_value_vnd']==3500000
    assert result['total_pnl_vnd']==-500000
    assert result['total_pnl_pct']==Decimal('-12.5')
    assert [row['pnl_pct'] for row in result['rows']]==[100,-50]


def test_missing_quote_never_becomes_zero_or_silently_partial_total():
    holdings=[validate_holding('MBB',20000,100),validate_holding('BID',30000,100)]
    result=valuation(holdings,{'MBB':quote('MBB',22000)},NOW)
    assert not result['complete']
    assert result['total_value_vnd'] is None and result['total_pnl_pct'] is None
    assert result['rows'][0]['pnl_vnd']==200000
    assert result['rows'][1]['price_vnd'] is None


@pytest.mark.parametrize('price,quantity',[(0,100),(-1,100),('NaN',100),('Infinity',100),(20000,0),(20000,1.5),(20000,True),('20.001',100)])
def test_invalid_user_inputs_are_rejected(price,quantity):
    with pytest.raises(ValueError):
        validate_holding('MBB',price,quantity)


@pytest.mark.parametrize('issue',['wrong_symbol','wrong_unit','future','before_buy','zero_price'])
def test_unusable_quote_does_not_value_holding(issue):
    holding=validate_holding('MBB',20000,100,'2026-12-09')
    q=quote('MBB',22000)
    if issue=='wrong_symbol': q['symbol']='BID'
    elif issue=='wrong_unit': q['unit']='thousand_vnd'
    elif issue=='future': q['observed_at']='2099-01-01T15:00:00+07:00'
    elif issue=='before_buy': q['observed_at']='2026-12-08T15:00:00+07:00'
    else: q['price_vnd']='0'
    assert not valuation([holding],{'MBB':q},NOW)['complete']


def test_unsupported_schema_is_not_reset(tmp_path):
    path=tmp_path/'future.sqlite3'
    with sqlite3.connect(path) as con: con.execute('PRAGMA user_version=99')
    with pytest.raises(ValueError): PortfolioStore(path).holdings()
    with sqlite3.connect(path) as con: assert con.execute('PRAGMA user_version').fetchone()[0]==99


def test_small_clock_skew_preserves_timestamp_and_is_disclosed():
    holding=validate_holding('MBB',20000,100)
    q=quote('MBB',22000,'2026-12-10T16:00:30+07:00')
    result=valuation([holding],{'MBB':q},NOW)
    assert result['complete']
    assert result['rows'][0]['observed_at']=='2026-12-10T16:00:30+07:00'
    assert 'Đồng hồ nguồn' in result['rows'][0]['status']


def test_clock_skew_over_a_minute_is_rejected():
    q=quote('MBB',22000,'2026-12-10T16:01:01+07:00')
    assert not valuation([validate_holding('MBB',20000,100)],{'MBB':q},NOW)['complete']
