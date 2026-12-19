"""Private local holdings and deterministic valuation. Never passed to an LLM/provider."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import sqlite3
from zoneinfo import ZoneInfo
from contextlib import contextmanager

VN = ZoneInfo('Asia/Ho_Chi_Minh')
DB_PATH = Path(__file__).resolve().parent / 'data' / 'personal-portfolio.sqlite3'
LIMIT = 20


class QuoteValidationError(ValueError):
    """Only controlled, non-sensitive validation messages may reach the UI."""


def symbol_code(value):
    if not isinstance(value, str) or not re.fullmatch('[A-Z]{3}', value.strip().upper()):
        raise ValueError('Nhập mã gồm 3 chữ, ví dụ MBB.')
    return value.strip().upper()


def positive_decimal(value):
    try:
        if isinstance(value, bool):
            raise ValueError()
        number = Decimal(str(value))
        if not number.is_finite() or number <= 0:
            raise ValueError()
        return number
    except (ValueError, InvalidOperation, TypeError):
        raise ValueError('Giá phải là số dương, hữu hạn; nhập bằng đồng/cổ phiếu.') from None


def validate_holding(symbol, average_price, quantity, opened_on=None):
    symbol = symbol_code(symbol)
    price = positive_decimal(average_price)
    if price > 1_000_000_000 or price != price.quantize(Decimal('.01')):
        raise ValueError('Giá mua bình quân tối đa 1 tỷ đồng/cổ phiếu và hai chữ số thập phân.')
    if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= 1_000_000_000:
        raise ValueError('Số lượng phải là số cổ phiếu nguyên dương, tối đa 1 tỷ.')
    if opened_on is not None:
        try:
            opened_on = date.fromisoformat(str(opened_on))
        except ValueError:
            raise ValueError('Ngày bắt đầu nắm giữ chưa hợp lệ.') from None
        if opened_on > datetime.now(VN).date():
            raise ValueError('Ngày bắt đầu nắm giữ không được ở tương lai.')
    return {'symbol':symbol, 'average_price':str(price), 'quantity':quantity,
            'opened_on':str(opened_on) if opened_on else None}


class PortfolioStore:
    def __init__(self, path=DB_PATH):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            if con.execute('PRAGMA user_version').fetchone()[0] not in (0,1):
                raise ValueError('Phiên bản tệp danh mục chưa được hỗ trợ; chưa thay đổi dữ liệu.')
            con.executescript('''
                CREATE TABLE IF NOT EXISTS watchlist(symbol TEXT PRIMARY KEY, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS holdings(symbol TEXT PRIMARY KEY, average_price TEXT NOT NULL,
                    quantity INTEGER NOT NULL, opened_on TEXT, updated_at TEXT NOT NULL);
                PRAGMA user_version=1;
            ''')
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    def watchlist(self):
        with self.connect() as con:
            return [row['symbol'] for row in con.execute('SELECT symbol FROM watchlist ORDER BY symbol')]

    def holdings(self):
        with self.connect() as con:
            return [dict(row) for row in con.execute('SELECT * FROM holdings ORDER BY symbol')]

    def add_watch(self, symbol):
        symbol = symbol_code(symbol)
        with self.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            exists = con.execute('SELECT 1 FROM watchlist WHERE symbol=?',(symbol,)).fetchone()
            if not exists and con.execute('SELECT count(*) FROM watchlist').fetchone()[0] >= LIMIT:
                raise ValueError(f'Bản hiện tại hỗ trợ tối đa {LIMIT} mã quan tâm.')
            con.execute('INSERT INTO watchlist VALUES (?,?) ON CONFLICT(symbol) DO NOTHING',
                        (symbol,datetime.now(VN).isoformat(timespec='seconds')))

    def save_holding(self, symbol, average_price, quantity, opened_on=None):
        row = validate_holding(symbol, average_price, quantity, opened_on)
        with self.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            exists=con.execute('SELECT 1 FROM holdings WHERE symbol=?',(row['symbol'],)).fetchone()
            if not exists and con.execute('SELECT count(*) FROM holdings').fetchone()[0] >= LIMIT:
                raise ValueError(f'Bản hiện tại hỗ trợ tối đa {LIMIT} mã trong danh mục.')
            con.execute('''INSERT INTO holdings VALUES (?,?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET
                average_price=excluded.average_price,quantity=excluded.quantity,
                opened_on=excluded.opened_on,updated_at=excluded.updated_at''',
                (row['symbol'],row['average_price'],row['quantity'],row['opened_on'],datetime.now(VN).isoformat(timespec='seconds')))

    def remove(self, section, symbol):
        if section not in ('watchlist','holdings'):
            raise ValueError('Loại danh sách không hợp lệ.')
        with self.connect() as con:
            con.execute(f'DELETE FROM {section} WHERE symbol=?',(symbol_code(symbol),))


def validate_quote(quote, now=None):
    now = now or datetime.now(VN)
    symbol_code(quote['symbol'])
    price = positive_decimal(quote['price_vnd'])
    stamp = datetime.fromisoformat(quote['observed_at'])
    if stamp.tzinfo is None:
        raise QuoteValidationError('Thời điểm giá thiếu múi giờ; chưa định giá.')
    # Broker and laptop clocks can differ by seconds. Preserve the source timestamp;
    # never accept a different future VN date or more than 60 seconds of clock skew.
    if stamp > now + timedelta(seconds=60) or stamp.astimezone(VN).date() > now.astimezone(VN).date():
        raise QuoteValidationError('Thời điểm giá vượt quá giới hạn lệch đồng hồ hoặc thuộc ngày tương lai; chưa định giá.')
    if quote.get('source') != 'FHSC / Finhay' or quote.get('unit') != 'vnd_per_share':
        raise ValueError('Chưa xác minh được nguồn hoặc đơn vị của giá định giá.')
    return price, stamp.astimezone(VN)


def fetch_valuation_quote(symbol):
    """Only symbol leaves the machine. Costs/quantities are not parameters."""
    symbol = symbol_code(symbol)
    import json
    from vnstock import Market, _core
    contract = json.loads(_core.contract_route('market.equity.quote') or '{}')
    if contract.get('units',{}).get('close') != 'thousand_vnd':
        raise ValueError('Hợp đồng đơn vị bảng giá đã thay đổi; chưa định giá.')
    raw = Market('fhsc').equity(symbol).quote(compat='v6')
    if raw.attrs.get('source') != 'fhsc' or raw.attrs.get('profile') != 'v6' or raw.attrs.get('price_unit_unverified'):
        raise ValueError('Bảng giá chưa xác nhận nguồn/hồ sơ/đơn vị.')
    if len(raw) != 1 or str(raw.iloc[0]['symbol']).upper() != symbol:
        raise ValueError('Bảng giá chưa trả đúng một dòng cho mã đã chọn.')
    row = raw.iloc[0]
    quote = {'symbol':symbol, 'price_vnd':str(positive_decimal(row['close']) * 1000),
             'unit':'vnd_per_share','observed_at':row['time'].isoformat(),
             'fetched_at':datetime.now(VN).isoformat(timespec='seconds'),
             'source':'FHSC / Finhay','stale_source':raw.attrs.get('stale') is True}
    validate_quote(quote)
    return quote


def valuation(holdings, quotes, now=None):
    """Exact Decimal math; no fabricated zero price or partial total presented as a full total."""
    now = now or datetime.now(VN)
    rows=[]
    total_cost=Decimal(0)
    total_value=Decimal(0)
    for holding in holdings:
        item=validate_holding(holding['symbol'],holding['average_price'],holding['quantity'],holding.get('opened_on'))
        cost=Decimal(item['average_price']) * item['quantity']
        total_cost += cost
        row={**item, 'cost_vnd':cost,'price_vnd':None,'value_vnd':None,'pnl_vnd':None,'pnl_pct':None,
             'observed_at':None,'fetched_at':None,'status':'Chưa có giá; bấm cập nhật giá'}
        quote=quotes.get(item['symbol'])
        if quote:
            try:
                if quote['symbol'] != item['symbol']:
                    raise ValueError('Giá không khớp mã.')
                price,stamp=validate_quote(quote,now)
                if item['opened_on'] and stamp.date() < date.fromisoformat(item['opened_on']):
                    raise ValueError('Ngày giá có trước ngày bắt đầu nắm giữ; chưa tính lãi/lỗ.')
                value=price * item['quantity']
                pnl=value-cost
                row.update(price_vnd=price,value_vnd=value,pnl_vnd=pnl,pnl_pct=pnl/cost*100,
                           observed_at=stamp.isoformat(),fetched_at=quote['fetched_at'])
                age=(now.astimezone(VN).date()-stamp.date()).days
                row['status']=('Giá lưu từ ngày trước; kiểm tra lại ngày giá' if age > 0 else 'Giá trong ngày; không bảo đảm trực tiếp')
                if stamp > now:
                    row['status']='Đồng hồ nguồn đang trước máy vài giây (tối đa 60 giây); giữ nguyên thời điểm nguồn'
                if quote.get('stale_source'):
                    row['status']='Nguồn đánh dấu giá có thể cũ; cần kiểm tra'
                total_value += value
            except (ValueError,KeyError,TypeError):
                row['status']='Giá/mốc thời gian chưa hợp lệ hoặc trước ngày bắt đầu nắm giữ; chưa tính lãi/lỗ'
        rows.append(row)
    complete=bool(rows) and all(row['value_vnd'] is not None for row in rows)
    return {'rows':rows,'complete':complete,'total_cost_vnd':total_cost,
            'total_value_vnd':total_value if complete else None,
            'total_pnl_vnd':total_value-total_cost if complete else None,
            'total_pnl_pct':(total_value-total_cost)/total_cost*100 if complete else None}
