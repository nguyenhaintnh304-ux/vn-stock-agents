"""Local append-only transactions and deterministic moving-average cost, in VND.

This is a tracking convention, not a broker's tax/accounting statement. No rate is inferred.
"""
from contextlib import contextmanager
from datetime import date,datetime
from decimal import Decimal,InvalidOperation,localcontext
import hashlib
import json
from pathlib import Path
import sqlite3

from portfolio import DB_PATH,VN,symbol_code,validate_quote


def money(value,zero=False):
    try:
        if isinstance(value,bool):raise ValueError()
        result=Decimal(str(value))
        if not result.is_finite() or result<0 or (not zero and result==0) or result>Decimal('1e15'):
            raise ValueError()
        if result!=result.quantize(Decimal('.01')):raise ValueError()
        return result
    except (InvalidOperation,ValueError,TypeError):
        raise ValueError('Tiền phải là số hữu hạn, không âm và tối đa hai số lẻ; giá phải lớn hơn 0.') from None


def validate_trade(row):
    try:day=date.fromisoformat(str(row['date']))
    except (ValueError,KeyError):raise ValueError('Ngày giao dịch chưa hợp lệ.') from None
    if day>datetime.now(VN).date():raise ValueError('Ngày giao dịch không được ở tương lai.')
    kind=str(row.get('kind','')).upper()
    if kind not in ('BUY','SELL','OPENING'):raise ValueError('Chỉ hỗ trợ Mua, Bán hoặc Số dư đầu kỳ.')
    try:
        value=Decimal(str(row['quantity']))
        if isinstance(row['quantity'],bool) or not value.is_finite() or value!=value.to_integral_value() or not 1<=value<=1_000_000_000:
            raise ValueError()
        qty=int(value)
    except (ValueError,InvalidOperation,KeyError):raise ValueError('Số lượng phải là số cổ phiếu nguyên dương.') from None
    price,fee,tax=money(row['price']),money(row.get('fee',0),True),money(row.get('tax',0),True)
    if kind=='OPENING' and (fee or tax):raise ValueError('Số dư đầu kỳ dùng giá vốn đã có, không cộng thêm phí hoặc thuế.')
    if kind=='SELL' and fee+tax>=qty*price:raise ValueError('Phí và thuế bán phải nhỏ hơn tiền bán.')
    reference=str(row.get('reference','')).strip()
    if len(reference)>100:raise ValueError('Mã tham chiếu giao dịch quá dài.')
    return dict(date=day.isoformat(),symbol=symbol_code(row['symbol']),kind=kind,quantity=qty,
                price=format(price,'f'),fee=format(fee,'f'),tax=format(tax,'f'),reference=reference)


def fingerprint(row):
    fields=validate_trade(row)
    for k in ('price','fee','tax'):fields[k]=str(Decimal(fields[k]).normalize())
    return hashlib.sha256(json.dumps(fields,sort_keys=True).encode()).hexdigest()


def calculate_ledger(rows):
    positions={};realized=Decimal(0);fees=Decimal(0);taxes=Decimal(0);events=[]
    with localcontext() as ctx:
        ctx.prec=40
        # Same-day order is explicit insertion/file order; never infer settlement order.
        ordered=sorted(enumerate(rows),key=lambda p:(str(p[1]['date']),p[1].get('seq',p[0])))
        for _,raw in ordered:
            r=validate_trade(raw);s=r['symbol'];q=r['quantity'];p=Decimal(r['price'])
            fee,tax=Decimal(r['fee']),Decimal(r['tax'])
            pos=positions.setdefault(s,dict(symbol=s,quantity=0,cost=Decimal(0),last_date=r['date'],realized=Decimal(0)))
            gain=None
            if r['kind']=='OPENING' and any(e['symbol']==s for e in events):
                raise ValueError(s+': số dư đầu kỳ chỉ được đứng trước mọi giao dịch của mã.')
            if r['kind'] in ('BUY','OPENING'):
                pos['cost']+=p*q+fee+tax;pos['quantity']+=q
                if pos['quantity']>1_000_000_000:raise ValueError(s+': số lượng nắm giữ vượt giới hạn.')
            else:
                if q>pos['quantity']:raise ValueError(s+': bán vượt số đang có; cần nhập đủ lịch sử hoặc số dư đầu kỳ trước ngày bán.')
                removed=pos['cost'] if q==pos['quantity'] else pos['cost']*q/pos['quantity']
                gain=p*q-fee-tax-removed
                pos['cost']-=removed;pos['quantity']-=q;pos['realized']+=gain;realized+=gain
            pos['last_date']=r['date'];fees+=fee;taxes+=tax
            events.append({**r,'realized':gain})
        for pos in positions.values():
            pos['average_price']=pos['cost']/pos['quantity'] if pos['quantity'] else None
    return dict(positions=list(positions.values()),events=events,realized=realized,fees=fees,taxes=taxes)


class TransactionStore:
    def __init__(self,path=DB_PATH):self.path=Path(path)

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        con=sqlite3.connect(self.path,timeout=5);con.row_factory=sqlite3.Row
        try:
            if con.execute('PRAGMA user_version').fetchone()[0] not in (0,1):raise ValueError('Phiên bản danh mục chưa được hỗ trợ.')
            con.executescript('''CREATE TABLE IF NOT EXISTS portfolio_transactions(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,date TEXT NOT NULL,symbol TEXT NOT NULL,
                kind TEXT NOT NULL,quantity INTEGER NOT NULL,price TEXT NOT NULL,fee TEXT NOT NULL,
                tax TEXT NOT NULL,reference TEXT NOT NULL,fingerprint TEXT NOT NULL,batch TEXT);
                CREATE TABLE IF NOT EXISTS portfolio_imports(digest TEXT PRIMARY KEY,created_at TEXT NOT NULL);''')
            yield con;con.commit()
        except BaseException:con.rollback();raise
        finally:con.close()

    def rows(self):
        with self.connect() as con:return [dict(r) for r in con.execute('SELECT * FROM portfolio_transactions ORDER BY date,seq')]

    def preview(self,rows):
        old=self.rows();start=max((r['seq'] for r in old),default=0)
        return calculate_ledger(old+[{**validate_trade(r),'seq':start+i+1} for i,r in enumerate(rows)])

    def save(self,rows,digest=None,allow_duplicates=False):
        if not rows or len(rows)>5000:raise ValueError('Mỗi lần lưu cần từ 1 đến 5.000 dòng.')
        validated=[validate_trade(r) for r in rows]
        with self.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            if digest and con.execute('SELECT 1 FROM portfolio_imports WHERE digest=?',(digest,)).fetchone():
                raise ValueError('File này đã được nhập; chưa lưu thêm để tránh trùng.')
            old=[dict(r) for r in con.execute('SELECT * FROM portfolio_transactions ORDER BY date,seq')]
            # Assign future sequence numbers before validating backdated and same-day orders.
            start=max((r['seq'] for r in old),default=0)
            incoming=[{**r,'seq':start+i+1} for i,r in enumerate(validated)]
            calculate_ledger(old+incoming)
            seen={r['fingerprint'] for r in old}
            for r in validated:
                mark=fingerprint(r)
                if mark in seen and not allow_duplicates:raise ValueError('Có dòng giống giao dịch đã có hoặc trùng trong lô. Kiểm tra trước khi xác nhận lưu dòng trùng.')
                seen.add(mark)
                con.execute('INSERT INTO portfolio_transactions(date,symbol,kind,quantity,price,fee,tax,reference,fingerprint,batch) VALUES (?,?,?,?,?,?,?,?,?,?)',
                            tuple(r[k] for k in ('date','symbol','kind','quantity','price','fee','tax','reference'))+(mark,digest))
            if digest:con.execute('INSERT INTO portfolio_imports VALUES (?,?)',(digest,datetime.now(VN).isoformat()))
        return len(validated)


def value_positions(snapshot,quotes,now=None):
    now=now or datetime.now(VN);rows=[]
    for p in snapshot['positions']:
        if not p['quantity']:continue
        row={**p,'price':None,'value':None,'unrealized':None,'observed_at':None,'status':'Chưa có giá hợp lệ'}
        quote=quotes.get(p['symbol'])
        if quote:
            try:
                if quote['symbol']!=p['symbol']:raise ValueError()
                price,stamp=validate_quote(quote,now)
                if stamp.date()<date.fromisoformat(p['last_date']):raise ValueError()
                row.update(price=price,value=price*p['quantity'],unrealized=price*p['quantity']-p['cost'],observed_at=stamp.isoformat(),
                           status='Giá theo mốc nguồn; đối chiếu ngày giá, không bảo đảm trực tiếp')
                if quote.get('stale_source'):row['status']='Nguồn đánh dấu giá có thể cũ; cần kiểm tra'
            except (ValueError,KeyError,TypeError):row['status']='Giá không hợp lệ hoặc có trước giao dịch gần nhất; chưa tính lãi/lỗ đang giữ'
        rows.append(row)
    complete=bool(rows) and all(r['value'] is not None for r in rows)
    return dict(rows=rows,complete=complete,cost=sum((r['cost'] for r in rows),Decimal(0)),
                value=sum((r['value'] for r in rows),Decimal(0)) if complete else None,
                unrealized=sum((r['unrealized'] for r in rows),Decimal(0)) if complete else None)
