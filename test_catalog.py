import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from catalog import load_catalog, normalize_catalog, search_companies

ROWS = [{'symbol':'MBB','name':'Ngân hàng Quân đội'},
        {'symbol':'FPT','name':'Công ty Cổ phần FPT'},
        {'symbol':'A32','name':'Unsupported ticker'}]


def test_company_search_handles_accents_case_and_word_order():
    companies = normalize_catalog(ROWS)
    assert search_companies(companies, 'quan doi') == ['MBB']
    assert search_companies(companies, 'đội quân') == ['MBB']
    assert search_companies(companies, 'fpt') == ['FPT']
    assert 'A32' not in companies


def test_cache_only_contains_public_names_and_avoids_repeat_network(tmp_path):
    cache = tmp_path / 'companies.json'
    first = load_catalog(cache_path=cache, fetcher=lambda:ROWS)
    assert not first.cached
    def forbidden():
        raise AssertionError('Should not fetch a fresh cache')
    second = load_catalog(cache_path=cache, fetcher=forbidden)
    assert second.cached and not second.refresh_failed
    assert second.companies == first.companies
    assert set(json.loads(cache.read_text(encoding='utf-8'))) == {'source','fetched_at','companies'}


def test_expired_cache_is_marked_when_refresh_fails(tmp_path):
    cache = tmp_path / 'companies.json'
    load_catalog(cache_path=cache, fetcher=lambda:ROWS)
    payload = json.loads(cache.read_text(encoding='utf-8'))
    payload['fetched_at'] = (datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')) - timedelta(days=2)).isoformat()
    cache.write_text(json.dumps(payload),encoding='utf-8')
    def unavailable():
        raise RuntimeError('secret provider detail must not be shown')
    result = load_catalog(cache_path=cache, fetcher=unavailable)
    assert result.cached and result.refresh_failed


def test_network_failure_without_cache_is_redacted(tmp_path):
    def unavailable():
        raise RuntimeError('sensitive detail')
    with pytest.raises(ValueError,match='Chưa tải được') as caught:
        load_catalog(cache_path=tmp_path/'none.json',fetcher=unavailable)
    assert 'sensitive' not in str(caught.value)


def test_duplicate_conflicting_names_fail_closed():
    with pytest.raises(ValueError):
        normalize_catalog([{'symbol':'MBB','name':'One'},{'symbol':'MBB','name':'Two'}])
