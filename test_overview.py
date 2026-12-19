from copy import deepcopy
import sqlite3

import pytest
from navigation import apply_pending_navigation
from overview import overview_items, update_overview, attention_text
from report_history import ReportHistory
from stock_report import ReportInput, build_report
from test_stock_report import report_input, NOW
from test_report_history import pair


def test_latest_uses_creation_not_import_order(tmp_path):
    history=ReportHistory(tmp_path/'h.db')
    a,b=pair()
    newest=history.save(b,180)
    history.save(a,180)
    assert history.latest('FPT')['id']==newest
    assert history.symbols()==['FPT']
    assert history.latest('MBB') is None


def test_missing_latest_price_keeps_dated_separate_previous_price(tmp_path):
    history=ReportHistory(tmp_path/'h.db')
    a,b=pair(); b['price']=None; b['missing']=['Thiếu giá']
    history.save(a,180); history.save(b,180)
    item=overview_items(['FPT','MBB'],history,{'FPT':'Công ty FPT'})
    assert item[0]['saved']['report']['price'] is None
    assert item[0]['fallback_price']['report_at']==a['fetched_at']
    assert item[0]['name']=='Công ty FPT'
    assert 'Thiếu giá' in attention_text(item[0])
    assert item[1]['saved'] is None


def test_explicit_refresh_failure_preserves_history_and_redacts_error(tmp_path):
    history=ReportHistory(tmp_path/'h.db'); a,b=pair(); old=history.save(a,180)
    def fetcher(*args,**kwargs): raise RuntimeError('PRIVATE_SECRET')
    result=update_overview(['FPT'],history,fetcher)
    assert 'PRIVATE_SECRET' not in str(result)
    assert history.latest('FPT')['id']==old
    empty=ReportInput('FPT',NOW.isoformat(),'2026-06-13','2026-12-10')
    assert update_overview(['FPT'],history,lambda *a,**kw:empty)['FPT']['error']
    assert len(history.list('FPT'))==1


def test_partial_refresh_keeps_missing_and_isolates_symbols(tmp_path):
    history=ReportHistory(tmp_path/'h.db')
    def fetcher(symbol,**kwargs):
        if symbol=='MBB': raise RuntimeError('no network')
        raw=report_input(); raw.prices=None
        return raw
    results=update_overview(['FPT','MBB'],history,fetcher)
    assert results['FPT']['id'] is not None
    assert results['FPT']['report']['price'] is None
    assert results['FPT']['report']['missing']
    assert results['MBB']['error'] and history.latest('MBB') is None


def test_unsaved_refresh_preserves_session_result():
    class History:
        def save(self,*args): raise sqlite3.OperationalError('private path')
    result=update_overview(['FPT'],History(),lambda *a,**kw:report_input())['FPT']
    assert result['id'] is None and result['report']['symbol']=='FPT'
    assert 'private path' not in result['error']


@pytest.mark.parametrize('section,key,expected',[
    ('Báo cáo tổng hợp','report_symbols',['MBB']),
    ('Tin tức và sự kiện','updates_symbols',['MBB']),
    ('Phân tích doanh nghiệp','business_symbol','MBB')])
def test_navigation_sets_destination_symbol(section,key,expected):
    state={'pending_stock_navigation':{'section':section,'symbol':'MBB','frequency':'Báo cáo quý'}}
    apply_pending_navigation(state)
    assert state[key]==expected and 'pending_stock_navigation' not in state
    if section=='Phân tích doanh nghiệp': assert state['business_frequency']=='Báo cáo quý'
