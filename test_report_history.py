"""History persistence and comparisons use isolated, synthetic reports."""
from copy import deepcopy
import json
import sqlite3

import pytest

from report_history import ReportHistory,compare_reports
from stock_report import build_report
from test_stock_report import report_input,NOW


def pair():
    a=build_report(report_input(),NOW)
    b=deepcopy(a)
    b['fetched_at']='2026-12-11T20:00:00+07:00'
    return a,b


def test_append_only_reopen_deduplicate_and_original_markdown(tmp_path):
    from stock_report import export_report
    path=tmp_path/'history.sqlite3'
    store=ReportHistory(path)
    a,b=pair()
    first=store.save(a,180)
    assert store.save(a,180)==first
    second=store.save(b,180)
    reopened=ReportHistory(path)
    assert [r['id'] for r in reopened.list('FPT')]==[second,first]
    assert reopened.load('FPT',first)['report']==a
    assert reopened.load('FPT',first)['report_markdown']==export_report(a)
    assert reopened.list('MBB')==[]
    with pytest.raises(ValueError): reopened.load('MBB',first)


def test_invalid_json_extra_fields_and_future_database_version_preserve_existing(tmp_path):
    store=ReportHistory(tmp_path/'history.sqlite3')
    a,b=pair()
    store.save(a,180)
    b['quantity']=100
    with pytest.raises(ValueError): store.save(b,180)
    b.pop('quantity')
    b['price']['last_close_vnd']=float('nan')
    with pytest.raises(ValueError): store.save(b,180)
    assert len(store.list('FPT'))==1
    with sqlite3.connect(store.path) as con: con.execute('PRAGMA user_version=99')
    with pytest.raises(ValueError): store.save(a,180)
    with sqlite3.connect(store.path) as con:
        assert con.execute('SELECT count(*) FROM report_snapshots').fetchone()[0]==1


def test_different_price_periods_and_unverified_basis_have_no_false_delta():
    a,b=pair()
    b['price']['end']='2026-12-11'
    b['price']['price_return_pct']=5
    diff=compare_reports(a,b)
    assert all(row['Chênh lệch'] is None for row in diff['rows'][:4])
    assert any('2026-12-11' in note for note in diff['notes'])
    a['price']['basis']=b['price']['basis']='Thư viện gắn nhãn giá chưa điều chỉnh.'
    b['price']['last_close_vnd']=10000
    diff=compare_reports(a,b)
    assert diff['rows'][0]['Chênh lệch']==1000
    assert diff['rows'][1]['Chênh lệch'] is None


def test_same_year_revision_delta_but_year_switch_and_accounting_issues_block_it():
    a,b=pair()
    b['financial']['profit']+=1e9
    row=lambda diff:next(r for r in diff['rows'] if r['Chỉ tiêu']=='LNST toàn doanh nghiệp')
    assert row(compare_reports(a,b))['Chênh lệch']==1e9
    b['financial']['year']='2026'
    assert row(compare_reports(a,b))['Chênh lệch'] is None
    b['financial']['year']='2025'
    b['financial']['selected_period_has_identity_issues']=True
    assert row(compare_reports(a,b))['Chênh lệch'] is None
    b['financial']=None
    assert row(compare_reports(a,b))['Bản sau'] is None


def test_news_identity_uses_title_and_publisher_not_changing_rss_url():
    a,b=pair()
    b['news'][0]['url']='https://news.google.com/rss/articles/another'
    assert compare_reports(a,b)['new_news']==[]
    added=deepcopy(b['news'][0]); added['title']='Tin cũ mới xuất hiện trong nguồn'
    b['news'].append(added)
    diff=compare_reports(a,b)
    assert diff['new_news']==[added]
    assert any('có thể là bài cũ' in n for n in diff['notes'])
    a['news']=None
    diff=compare_reports(a,b)
    assert not diff['news_comparable'] and not diff['new_news']


def test_event_rescheduled_payment_is_change_not_removed_or_new():
    a,b=pair()
    b['events'][0]['payment_date']='2026-12-28'
    diff=compare_reports(a,b)
    assert len(diff['changed_events'])==1 and not diff['new_events']
    assert a['events'][0]['payment_date'] is None
    b['events']=[]
    assert not compare_reports(a,b)['new_events']
    a['events']=None
    assert not compare_reports(a,b)['events_comparable']


def test_risk_disappearance_is_text_difference_not_resolved_claim_and_gaps_preserved():
    a,b=pair()
    old=a['risks'][0]
    b['risks']=['Cảnh báo mới thử nghiệm']
    b['missing']=['Nguồn tin bị lỗi thử nghiệm']
    diff=compare_reports(a,b)
    assert old in diff['absent_risk_text']
    assert diff['new_risk_text']==b['risks'] and diff['new_missing']==b['missing']
    assert any('chưa chứng minh rủi ro' in n for n in diff['notes'])
    json.dumps(diff,allow_nan=False)


def test_wrong_symbol_and_reverse_chronology_rejected():
    a,b=pair()
    with pytest.raises(ValueError): compare_reports(b,a)
    b['symbol']='MBB'
    with pytest.raises(ValueError): compare_reports(a,b)
