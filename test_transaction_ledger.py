from datetime import datetime
from decimal import Decimal
import sqlite3
import pytest
from portfolio import PortfolioStore,VN
from transaction_ledger import TransactionStore,calculate_ledger,value_positions


def trade(kind='BUY',quantity=100,price=20000,fee=10000,tax=0,day='2026-01-02',symbol='FPT'):
    return dict(date=day,symbol=symbol,kind=kind,quantity=quantity,price=price,fee=fee,tax=tax)


def test_buy_buy_partial_sell_retains_actual_events_and_includes_costs():
    result=calculate_ledger([trade(),trade(price=22000,day='2026-01-03'),trade('SELL',50,24000,5000,1000,'2026-01-04')])
    pos=result['positions'][0]
    assert pos['quantity']==150
    assert pos['average_price']==21100
    assert pos['cost']==3165000
    assert result['realized']==139000
    assert result['events'][0]['price']=='20000' and result['events'][1]['price']=='22000'


def test_closing_position_removes_all_cost_and_reopening_is_fresh():
    result=calculate_ledger([trade(quantity=3,price=10000,fee=1),trade('SELL',1,12000,0,0,'2026-01-03'),
        trade('SELL',2,12000,0,0,'2026-01-04'),trade(quantity=2,price=15000,fee=0,day='2026-01-05')])
    p=result['positions'][0]
    assert p['cost']==30000 and p['average_price']==15000
    assert result['realized']==Decimal(5999)


def test_batch_is_atomic_oversell_and_duplicate_file_cannot_corrupt(tmp_path):
    store=TransactionStore(tmp_path/'portfolio.db')
    store.save([trade()],digest='file1')
    before=store.rows()
    with pytest.raises(ValueError,match='File'):store.save([trade()],digest='file1',allow_duplicates=True)
    with pytest.raises(ValueError,match='bán vượt'):store.save([trade('SELL',101,22000,0,0,'2026-01-03')],digest='file2')
    assert store.rows()==before
    with pytest.raises(ValueError,match='giống'):store.save([trade()])
    store.save([trade()],allow_duplicates=True)
    assert calculate_ledger(store.rows())['positions'][0]['quantity']==200


def test_backdated_buy_rechecks_already_saved_sell(tmp_path):
    store=TransactionStore(tmp_path/'p.db')
    store.save([trade(),trade('SELL',50,24000,0,0,'2026-01-05')])
    rows=[trade(price=22000,fee=0,day='2026-01-03')]
    preview=store.preview(rows)
    store.save(rows)
    result=calculate_ledger(store.rows())
    assert preview==result
    assert result['positions'][0]['quantity']==150


def test_opening_cannot_duplicate_prior_history_and_legacy_data_unchanged(tmp_path):
    path=tmp_path/'p.db';legacy=PortfolioStore(path)
    legacy.save_holding('MBB',20000,100)
    before=legacy.holdings()
    store=TransactionStore(path)
    store.save([trade('OPENING',100,20000,0,0)])
    with pytest.raises(ValueError,match='đầu kỳ'):store.save([trade('OPENING',100,20000,0,0,'2026-01-03')])
    assert legacy.holdings()==before
    with sqlite3.connect(path) as con:assert con.execute('PRAGMA user_version').fetchone()[0]==1


@pytest.mark.parametrize('change',[{'price':0},{'quantity':1.5},{'fee':-1},{'tax':'NaN'},{'date':'2099-01-01'},{'price':'Infinity'}])
def test_bad_trade_is_rejected(change):
    with pytest.raises(ValueError):calculate_ledger([{**trade(),**change}])


def test_missing_or_before_trade_quote_does_not_create_pnl():
    snap=calculate_ledger([trade()])
    result=value_positions(snap,{})
    assert not result['complete'] and result['unrealized'] is None
    q={'symbol':'FPT','price_vnd':'22000','unit':'vnd_per_share','source':'FHSC / Finhay',
       'observed_at':'2026-01-01T15:00:00+07:00','fetched_at':'2026-01-03T10:00:00+07:00'}
    assert not value_positions(snap,{'FPT':q},datetime(2026,1,4,tzinfo=VN))['complete']
    q['observed_at']='2026-01-03T15:00:00+07:00'
    assert value_positions(snap,{'FPT':q},datetime(2026,1,4,tzinfo=VN))['unrealized']==190000
