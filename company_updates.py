"""Public keyword news and provider corporate actions, never portfolio quantities."""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
import html
import re
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from portfolio import symbol_code

VN=ZoneInfo('Asia/Ho_Chi_Minh')
MAX_RSS=2_000_000
EVENT_LABELS={'cash_dividend':'Cổ tức tiền mặt','stock_dividend':'Cổ tức cổ phiếu','bonus_share':'Cổ phiếu thưởng',
              'rights_issue':'Quyền mua cổ phiếu','shareholder_meeting':'Đại hội cổ đông','stock_split':'Chia tách',
              'trading_suspension':'Tạm ngừng giao dịch','esop':'Phát hành cho người lao động',
              'private_placement':'Phát hành riêng lẻ','additional_listing':'Niêm yết bổ sung'}


@dataclass
class CompanyUpdates:
    symbol: str
    fetched_at: str
    news: list | None = None
    events: list | None = None
    errors: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)


def plain(value,limit=600):
    if value is None or pd.isna(value):
        return ''
    return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]*>',' ',str(value)))).strip()[:limit]


def google_link(value):
    try:
        u=urlsplit(value)
        if (u.scheme=='https' and u.hostname=='news.google.com' and not u.username and not u.password
                and u.port in (None,443) and u.path.startswith(('/rss/articles/','/articles/'))):
            return value
    except (ValueError,TypeError):
        pass
    return None


def parse_news(content,symbol,days=30,now=None):
    symbol=symbol_code(symbol)
    now=now or datetime.now(VN)
    if len(content)>MAX_RSS or b'<!DOCTYPE' in content.upper() or b'<!ENTITY' in content.upper():
        raise ValueError('Nguồn tin quá lớn hoặc không đúng RSS đơn giản.')
    root=ET.fromstring(content)
    if root.tag!='rss' or root.find('channel') is None:
        raise ValueError('Nguồn chưa trả RSS hợp lệ.')
    rows=[]
    seen=set()
    for item in root.findall('./channel/item')[:100]:
        title=plain(item.findtext('title'))
        link=google_link(item.findtext('link'))
        # Explicit token match, not e.g. FPTS when requesting FPT.
        if not title or not link or not re.search(r'(?<![A-Z0-9])'+symbol+r'(?![A-Z0-9])',title,re.I):
            continue
        try:
            stamp=parsedate_to_datetime(item.findtext('pubDate'))
            if stamp.tzinfo is None:
                continue
            stamp=stamp.astimezone(VN)
        except (TypeError,ValueError,OverflowError):
            continue
        if not now-timedelta(days=days)<=stamp<=now:
            continue
        publisher=plain(item.findtext('source'),120) or 'RSS không ghi tên báo'
        # Deduplicate same normalized headline, even if aggregator creates another URL.
        headline=re.sub(r'\s+-\s+'+re.escape(publisher)+r'$','',title,flags=re.I).strip()
        if not headline:
            continue
        key=headline.casefold()
        if key in seen:
            continue
        seen.add(key)
        rows.append({'symbol':symbol,'title':headline,'publisher':publisher,'published_at':stamp.isoformat(),
                     'url':link,'match':'keyword_only','topic':news_topic(headline)})
    return sorted(rows,key=lambda r:r['published_at'],reverse=True)[:30]


def news_topic(title):
    text=title.casefold()
    for terms,label in [(['cổ tức','ngày chốt','quyền mua'],'Cổ tức / quyền'),
                        (['lợi nhuận','doanh thu','kết quả kinh doanh','báo lỗ'],'Kết quả kinh doanh'),
                        (['phát hành','esop','tăng vốn'],'Vốn / phát hành'),
                        (['đại hội','lãnh đạo','chủ tịch','nhân sự'],'Quản trị'),
                        (['vay','trái phiếu','nợ'],'Nợ / huy động vốn')]:
        if any(t in text for t in terms):
            return label
    return 'Thông tin khác'


def fetch_news(symbol,days=30):
    symbol=symbol_code(symbol)
    if days not in (7,30,90):
        raise ValueError('Khoảng tin hỗ trợ 7, 30 hoặc 90 ngày.')
    params={'q':f'"{symbol}" (cổ phiếu OR chứng khoán OR doanh nghiệp) when:{days}d',
            'hl':'vi','gl':'VN','ceid':'VN:vi'}
    with requests.get('https://news.google.com/rss/search',params=params,timeout=(5,20),
                      stream=True,allow_redirects=False) as response:
        if response.status_code!=200:
            raise ValueError('Chưa nhận được nguồn RSS.')
        chunks=[]
        length=0
        for chunk in response.iter_content(65536):
            length+=len(chunk)
            if length>MAX_RSS:
                raise ValueError('RSS vượt giới hạn đọc.')
            chunks.append(chunk)
    return parse_news(b''.join(chunks),symbol,days)


def event_date(value):
    if value is None or pd.isna(value):
        return None
    # Reject numeric dates instead of treating a number as nanoseconds since epoch.
    if not isinstance(value,(str,date,datetime,pd.Timestamp)):
        raise ValueError('Ngày sự kiện không đúng kiểu.')
    stamp=pd.Timestamp(value)
    if pd.isna(stamp):
        return None
    if stamp.tzinfo is not None:
        stamp=stamp.tz_convert(VN)
    return stamp.date().isoformat()


def normalize_events(frame,symbol,start,end,contract):
    symbol=symbol_code(symbol)
    if (frame.attrs.get('source')!='fhsc' or frame.attrs.get('profile')!='v6'
            or frame.attrs.get('route') not in ('reference.company.events','reference.events.calendar')
            or frame.attrs.get('truncated') or not {'symbol','event_title'}.issubset(frame.columns)):
        raise ValueError('Sự kiện chưa khớp nguồn/hồ sơ hoặc bị cắt.')
    if contract.get('reads',{}).get('fhsc',{}).get('value_unit')!='dong':
        raise ValueError('Chưa xác minh đơn vị cổ tức tiền mặt.')
    rows=[]
    seen=set()
    for _,row in frame.iterrows():
        if str(row['symbol'])!=symbol:
            raise ValueError('Nguồn trả sự kiện của mã khác.')
        title=plain(row['event_title'])
        if not title:
            continue
        dates={k:event_date(row.get(k)) for k in ('ex_right_date','record_date','payment_date','issue_date')}
        known=[v for v in dates.values() if v]
        if known and not any(start<=v<=end for v in known):
            continue
        kind=plain(row.get('event_type'),80) or 'other'
        cash=None
        value=row.get('cash_per_share')
        if kind=='cash_dividend' and value is not None and not pd.isna(value):
            value=float(value)
            if not float('-inf')<value<float('inf') or value<0:
                raise ValueError('Số cổ tức không hợp lệ.')
            cash=value  # Already dong per provider contract; never multiply by 1000.
        key=(title,*dates.values(),kind)
        if key in seen:
            continue
        seen.add(key)
        rows.append({'symbol':symbol,'title':title,'event_type':kind,**dates,
                     'cash_per_share_vnd':cash,'ratio_text':plain(row.get('ratio_text'),80),
                     'cash_title_conflict':bool(cash is not None and cash>0 and
                         re.search(r'số tiền chia thực hiện\s*:\s*0(?:\D|$)',title,re.I))})
    return rows


def fetch_events(symbol,start,end):
    from vnstock import Reference,_core
    import json
    frame=Reference('fhsc').company(symbol).events(start=start,end=end,compat='v6')
    contract=json.loads(_core.contract_route('reference.company.events') or '{}')
    rows=normalize_events(frame,symbol,start,end,contract)
    metadata={k:frame.attrs[k] for k in ('source','profile','route','retrieved_at','schema_changes') if k in frame.attrs}
    return rows,metadata


def fetch_updates(symbol,days=30,now=None):
    symbol=symbol_code(symbol)
    now=now or datetime.now(VN)
    start=(now.date()-timedelta(days=180)).isoformat()
    end=(now.date()+timedelta(days=90)).isoformat()
    result=CompanyUpdates(symbol,now.isoformat(timespec='seconds'),metadata={'news_days':days,'events_start':start,'events_end':end})
    try:
        result.news=fetch_news(symbol,days)
    except Exception:
        result.errors['news']='Chưa tải được tin RSS. Không có kết quả mới được xác nhận.'
    try:
        result.events,metadata=fetch_events(symbol,start,end)
        result.metadata['events_source']=metadata
    except Exception:
        result.errors['events']='Chưa lấy/kiểm chứng được lịch sự kiện FHSC. Không coi đây là không có sự kiện.'
    result.fetched_at=datetime.now(VN).isoformat(timespec='seconds')
    return result


def event_status(event,today):
    dates=[date.fromisoformat(event[k]) for k in ('ex_right_date','record_date','payment_date','issue_date') if event[k]]
    future=sorted(d for d in dates if d>=today)
    if future:
        return ('Hôm nay' if future[0]==today else 'Sắp tới'),future[0].isoformat()
    return ('Đã qua mốc ngày' if dates else 'Chưa có ngày'),max(dates).isoformat() if dates else None


def event_explanation(kind):
    return {
        'cash_dividend':'Cổ tức tiền mặt: kiểm tra ngày không hưởng quyền, ngày đăng ký cuối cùng và ngày thanh toán. '
                        'Giá tham chiếu có thể điều chỉnh; cổ tức không phải khoản lãi miễn phí và số hiển thị chưa trừ thuế.',
        'stock_dividend':'Cổ tức cổ phiếu: có thể tăng số cổ phiếu nắm giữ; tổng giá trị không tự tăng chỉ vì số lượng tăng. Kiểm tra ngày cổ phiếu mới được giao dịch.',
        'bonus_share':'Cổ phiếu thưởng: số lượng cổ phiếu và giá tham chiếu có thể điều chỉnh. Cần cập nhật lại số lượng/giá vốn trong sổ cá nhân theo tài khoản thực tế.',
        'rights_issue':'Quyền mua: có thể cần nộp thêm tiền và có thời hạn đăng ký. Cần đọc giá phát hành, tỷ lệ và rủi ro pha loãng trong thông báo gốc.',
        'shareholder_meeting':'Đại hội cổ đông: xem kế hoạch kinh doanh, cổ tức, tăng vốn và biên bản/nghị quyết. Kế hoạch chưa đồng nghĩa kết quả sẽ đạt.',
        'stock_split':'Chia tách: số lượng và đơn giá thay đổi theo tỷ lệ; không tự tạo thêm giá trị khoản đầu tư.',
        'trading_suspension':'Tạm ngừng giao dịch có thể ảnh hưởng khả năng mua/bán. Đối chiếu thông báo chính thức của sở giao dịch.',
    }.get(kind,'Đọc công bố gốc để biết nội dung, điều kiện và mốc ngày. Loại sự kiện này chưa có diễn giải riêng; không suy hướng tăng/giảm giá.')
