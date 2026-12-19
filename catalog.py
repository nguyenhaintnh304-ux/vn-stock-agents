"""Public FHSC company names; bounded disk cache and accent-insensitive search."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import unicodedata
from zoneinfo import ZoneInfo

VN = ZoneInfo('Asia/Ho_Chi_Minh')
CACHE = Path(__file__).resolve().parent / 'data' / 'company-catalog.json'


@dataclass
class CompanyCatalog:
    companies: dict[str, str]
    fetched_at: str
    cached: bool = False
    refresh_failed: bool = False


def normalize_catalog(rows: list) -> dict[str, str]:
    if not isinstance(rows, list):
        raise ValueError('Danh mục nguồn chưa đúng định dạng.')
    companies = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        symbol, name = row.get('symbol'), row.get('name')
        # Match the current price-fetch contract, not derivatives or numeric tickers.
        if not isinstance(symbol, str) or not re.fullmatch('[A-Z]{3}', symbol):
            continue
        if not isinstance(name, str) or not name.strip() or len(name) > 300:
            continue
        if symbol in companies and companies[symbol] != name.strip():
            raise ValueError('Nguồn có tên công ty trùng mã nhưng khác nhau; chưa dùng danh mục.')
        companies[symbol] = name.strip()
    if not companies:
        raise ValueError('Chưa có mã cổ phiếu phù hợp trong danh mục nguồn.')
    return dict(sorted(companies.items()))


def fold(text: str) -> str:
    text = unicodedata.normalize('NFD', text.lower().replace('đ', 'd'))
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())


def search_companies(companies: dict[str, str], query: str) -> list[str]:
    terms = fold(query).split()
    return [symbol for symbol, name in companies.items()
            if all(term in fold(symbol + ' ' + name) for term in terms)]


def load_catalog(refresh: bool = False, cache_path: Path = CACHE, fetcher=None) -> CompanyCatalog:
    now = datetime.now(VN)
    cached = None
    try:
        content = json.loads(cache_path.read_text(encoding='utf-8'))
        if content.get('source') != 'fhsc':
            raise ValueError('Wrong cache source')
        companies = normalize_catalog(content['companies'])
        stamp = datetime.fromisoformat(content['fetched_at'])
        age = now - stamp
        if stamp.tzinfo is None or age < timedelta(0):
            raise ValueError('Invalid cache timestamp')
        cached = CompanyCatalog(companies, stamp.isoformat(), cached=True)
        if not refresh and age < timedelta(hours=24):
            return cached
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        if fetcher is None:
            import vnstock_oapi as oapi
            envelopes = oapi.source('fhsc').symbols()
            if len(envelopes) != 1 or envelopes[0].truncated:
                raise ValueError('Danh mục nguồn bị cắt hoặc có nhiều phần chưa hỗ trợ.')
            body = envelopes[0].body
            rows = body.get('data') if isinstance(body, dict) else None
        else:
            rows = fetcher()
        companies = normalize_catalog(rows)
    except Exception:
        if cached is not None:
            cached.refresh_failed = True
            return cached
        raise ValueError('Chưa tải được tên công ty từ FHSC. Bạn vẫn có thể nhập mã cổ phiếu; '
                         'kiểm tra kết nối và key trong phần Thiết lập.') from None
    stamp = now.isoformat(timespec='seconds')
    payload = {'source':'fhsc', 'fetched_at':stamp,
               'companies':[{'symbol':symbol,'name':name} for symbol,name in companies.items()]}
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    except OSError:
        pass  # A read-only disk must not stop a successful market lookup.
    return CompanyCatalog(companies, stamp)
