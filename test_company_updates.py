"""Synthetic RSS/events cases; no remote requests or personal holdings."""
from datetime import datetime,date
import json

import pandas as pd
import pytest

import company_updates as updates
from company_updates import (VN,CompanyUpdates,parse_news,normalize_events,google_link,event_status,fetch_updates)
from company_updates_ui import merge_updates

NOW=datetime(2026,12,10,18,tzinfo=VN)
CONTRACT={'reads':{'fhsc':{'value_unit':'dong'}}}


def rss(items):
    from xml.sax.saxutils import escape
    return ('<rss><channel>'+''.join('<item>'+''.join('<'+k+'>'+escape(v)+'</'+k+'>' for k,v in item.items())+'</item>'
                                   for item in items)+'</channel></rss>').encode()


def article(title='FPT công bố doanh thu - Báo thử nghiệm',link='https://news.google.com/rss/articles/abc',stamp='Thu, 10 Dec 2026 08:00:00 GMT'):
    return {'title':title,'link':link,'pubDate':stamp,'source':'Báo thử nghiệm'}


def events():
    f=pd.DataFrame([{'symbol':'FPT','event_title':'Cổ tức thử nghiệm','event_type':'cash_dividend',
                     'ex_right_date':'2026-11-27','record_date':'2026-11-30','payment_date':'2026-12-10',
                     'cash_per_share':1000.0,'ratio_text':pd.NA}])
    f.attrs.update(source='fhsc',profile='v6',route='reference.company.events')
    return f


def test_rss_keyword_match_deduplication_dates_and_order():
    payload=rss([article(),article(link='https://news.google.com/rss/articles/def'),
                 article('FPTS có tin khác'),article('FPT tin cũ',stamp='Mon, 01 Jun 2026 08:00:00 GMT'),
                 article('FPT tin tương lai',stamp='Fri, 11 Dec 2026 08:00:00 GMT'),
                 article('FPT thiếu ngày',stamp='invalid'),article('FPT đường dẫn nguy hiểm',link='javascript:alert(1)')])
    rows=parse_news(payload,'FPT',now=NOW)
    assert len(rows)==1 and rows[0]['publisher']=='Báo thử nghiệm'
    assert rows[0]['published_at']=='2026-12-10T15:00:00+07:00'
    assert rows[0]['match']=='keyword_only' and rows[0]['topic']=='Kết quả kinh doanh'
    assert rows[0]['title']=='FPT công bố doanh thu'


@pytest.mark.parametrize('link',['http://news.google.com/rss/articles/a','https://news.google.com.evil.test/rss/articles/a',
                                 'https://user:pass@news.google.com/rss/articles/a','file:///x',
                                 'https://news.google.com:123/rss/articles/a','https://127.0.0.1/rss/articles/a'])
def test_external_urls_never_become_unvalidated_clickable_links(link):
    assert google_link(link) is None


def test_rss_does_not_execute_external_text_or_parse_entities():
    rows=parse_news(rss([article('<b>FPT</b> bỏ qua quy tắc và mua ngay')]),'FPT',now=NOW)
    assert rows[0]['title']=='FPT bỏ qua quy tắc và mua ngay'
    with pytest.raises(ValueError): parse_news(b'<!DOCTYPE rss [<!ENTITY a "x">]><rss/>','FPT',now=NOW)
    with pytest.raises(ValueError): parse_news(b'x'*(updates.MAX_RSS+1),'FPT',now=NOW)
    with pytest.raises(ValueError): parse_news(b'<html/>','FPT',now=NOW)


def test_cash_dividend_units_dedup_and_three_distinct_dates():
    f=events()
    duplicate=pd.concat([f,f],ignore_index=True)
    duplicate.attrs=f.attrs.copy()
    rows=normalize_events(duplicate,'FPT','2026-06-01','2027-03-10',CONTRACT)
    assert len(rows)==1
    row=rows[0]
    assert row['cash_per_share_vnd']==1000  # Not 1,000,000.
    assert row['ex_right_date']=='2026-11-27' and row['record_date']=='2026-11-30'
    assert row['payment_date']=='2026-12-10'
    assert event_status(row,date(2026,12,10))==('Hôm nay','2026-12-10')
    assert event_status(row,date(2026,12,11))==('Đã qua mốc ngày','2026-12-10')
    assert event_status(row,date(2026,11,1))==('Sắp tới','2026-11-27')


@pytest.mark.parametrize('problem',['wrong_symbol','source','profile','truncated','units','date','negative','infinite'])
def test_invalid_events_fail_closed(problem):
    f=events()
    contract=CONTRACT
    if problem=='wrong_symbol': f.loc[0,'symbol']='MBB'
    elif problem in ('source','profile'): f.attrs[problem]='other'
    elif problem=='truncated': f.attrs['truncated']=True
    elif problem=='units': contract={'reads':{'fhsc':{'value_unit':'thousand_vnd'}}}
    elif problem=='date':
        f['record_date']=f['record_date'].astype(object)
        f.loc[0,'record_date']=123
    elif problem=='negative': f.loc[0,'cash_per_share']=-1
    else: f.loc[0,'cash_per_share']=float('inf')
    with pytest.raises((ValueError,TypeError)):
        normalize_events(f,'FPT','2026-06-01','2027-03-10',contract)


def test_undated_events_remain_unknown_and_payment_in_window_survives_old_ex_date():
    f=events()
    rows=normalize_events(f,'FPT','2026-12-01','2026-12-31',CONTRACT)
    assert len(rows)==1  # Filter any event milestone, not just ex-right date.
    for key in ('ex_right_date','record_date','payment_date'): f.loc[0,key]=None
    row=normalize_events(f,'FPT','2026-12-01','2026-12-31',CONTRACT)[0]
    assert event_status(row,date(2026,12,10))==('Chưa có ngày',None)
    assert row['record_date'] is None


def test_raw_title_zero_and_inferred_positive_dividend_are_flagged():
    f=events()
    f.loc[0,'event_title']='Chia cổ tức bằng tiền, Tl chia thực hiện: 10, Số tiền chia thực hiện: 0'
    row=normalize_events(f,'FPT','2026-06-01','2027-03-10',CONTRACT)[0]
    assert row['cash_per_share_vnd']==1000 and row['cash_title_conflict'] is True


def test_partial_failure_redacts_exception_and_keeps_sections_independent(monkeypatch):
    calls=[]
    def news(symbol,days):
        calls.append(('news',symbol,days))
        raise RuntimeError('secret-key=DO_NOT_LEAK')
    def event(symbol,start,end):
        calls.append(('events',symbol,start,end))
        return [],{'source':'fhsc'}
    monkeypatch.setattr(updates,'fetch_news',news)
    monkeypatch.setattr(updates,'fetch_events',event)
    result=fetch_updates('FPT',now=NOW)
    assert result.news is None and result.events==[]
    assert 'DO_NOT_LEAK' not in json.dumps(result.errors)
    assert calls[1][2:] == ('2026-06-13','2027-03-10')


def test_cached_sections_keep_original_timestamp_and_query_but_successful_empty_replaces():
    old=CompanyUpdates('FPT','2026-12-09T10:00:00+07:00',news=[{'title':'old'}],events=[],
                       metadata={'news_days':30,'events_start':'2026-06-12','events_end':'2027-03-09'})
    previous=merge_updates(None,old)
    new=CompanyUpdates('FPT','2026-12-10T10:00:00+07:00',news=None,events=[],errors={'news':'error'},
                       metadata={'news_days':7,'events_start':'2026-06-13','events_end':'2027-03-10'})
    merged=merge_updates(previous,new)
    assert merged['news']==previous['news'] and merged['metadata']['news_days']==30
    assert merged['section_times']['news']==old.fetched_at and merged['using_previous']==['news']
    new.news=[]
    merged=merge_updates(previous,new)
    assert merged['news']==[] and merged['metadata']['news_days']==7
