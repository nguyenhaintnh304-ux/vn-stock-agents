"""Append-only local public-report snapshots and bounded comparisons."""
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import sqlite3

from portfolio import symbol_code

PATH=Path(__file__).resolve().parent/'data'/'report-history.sqlite3'
REPORT_KEYS=('symbol','fetched_at','requested_start','requested_end','price','financial','news','events',
             'highlights','risks','checks','sources','missing','component_errors','status')


class ReportHistory:
    def __init__(self,path=PATH):
        self.path=Path(path)

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        con=sqlite3.connect(self.path,timeout=5)
        con.row_factory=sqlite3.Row
        try:
            if con.execute('PRAGMA user_version').fetchone()[0] not in (0,1):
                raise ValueError('Phiên bản lịch sử chưa được hỗ trợ; chưa sửa dữ liệu.')
            con.execute('''CREATE TABLE IF NOT EXISTS report_snapshots(
                id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, fetched_at TEXT NOT NULL,
                saved_at TEXT NOT NULL, days INTEGER NOT NULL, digest TEXT NOT NULL UNIQUE,
                report_json TEXT NOT NULL, report_markdown TEXT NOT NULL)''')
            con.execute('PRAGMA user_version=1')
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    def save(self,report,days):
        from company_updates import VN
        from stock_report import export_report
        if days not in (90,180,365): raise ValueError('Khoảng giá chưa hợp lệ.')
        # Caller passes the public report, never the portfolio/session state. Reject extra fields.
        if not set(REPORT_KEYS).issubset(report) or set(report)-set(REPORT_KEYS)-{'quarterly'}:
            raise ValueError('Cấu trúc báo cáo không hợp lệ để lưu.')
        symbol=symbol_code(report['symbol'])
        stamp=datetime.fromisoformat(report['fetched_at'])
        if stamp.tzinfo is None: raise ValueError('Ngày tạo báo cáo thiếu múi giờ.')
        body=json.dumps(report,ensure_ascii=False,sort_keys=True,allow_nan=False)
        if len(body.encode('utf-8'))>2_000_000: raise ValueError('Báo cáo quá lớn để lưu.')
        digest=hashlib.sha256((str(days)+'\n'+body).encode()).hexdigest()
        markdown=export_report(report)
        with self.connect() as con:
            con.execute('INSERT OR IGNORE INTO report_snapshots(symbol,fetched_at,saved_at,days,digest,report_json,report_markdown) VALUES(?,?,?,?,?,?,?)',
                        (symbol,stamp.isoformat(),datetime.now(VN).isoformat(timespec='seconds'),days,digest,body,markdown))
            return con.execute('SELECT id FROM report_snapshots WHERE digest=?',(digest,)).fetchone()['id']

    def list(self,symbol):
        with self.connect() as con:
            return [dict(row) for row in con.execute('SELECT id,symbol,fetched_at,saved_at,days FROM report_snapshots WHERE symbol=? ORDER BY id DESC',
                                                     (symbol_code(symbol),))]

    def load(self,symbol,snapshot_id):
        with self.connect() as con:
            row=con.execute('SELECT * FROM report_snapshots WHERE symbol=? AND id=?',(symbol_code(symbol),snapshot_id)).fetchone()
            if row is None: raise ValueError('Không tìm thấy bản báo cáo cho mã này.')
            result=dict(row)
            result['report']=json.loads(result.pop('report_json'))
            return result

    def latest(self,symbol):
        """Newest report creation time, not import/insertion order."""
        with self.connect() as con:
            row=con.execute('SELECT id FROM report_snapshots WHERE symbol=? ORDER BY julianday(fetched_at) DESC,id DESC LIMIT 1',
                            (symbol_code(symbol),)).fetchone()
        return self.load(symbol,row['id']) if row else None

    def symbols(self):
        with self.connect() as con:
            return [row['symbol'] for row in con.execute('SELECT DISTINCT symbol FROM report_snapshots ORDER BY symbol')]


def compare_reports(older,newer):
    if older['symbol']!=newer['symbol']: raise ValueError('Chỉ so sánh hai bản của cùng một mã.')
    if datetime.fromisoformat(older['fetched_at'])>datetime.fromisoformat(newer['fetched_at']):
        raise ValueError('Bản trước có ngày tạo sau bản mới. Hãy chọn lại thứ tự.')
    rows=[]
    notes=[]
    def add(label,a,b,unit,comparable,reason):
        valid=all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in (a,b))
        rows.append({'Chỉ tiêu':label,'Bản trước':a,'Bản sau':b,'Đơn vị':unit,
                     'Chênh lệch':b-a if valid and comparable else None,
                     'Ghi chú':reason if not comparable else ('Cùng cơ sở so sánh; số sau trừ số trước.' if valid else 'Thiếu số ở ít nhất một bản; không coi là 0.')})
    a,b=older['price'] or {},newer['price'] or {}
    same_basis=bool(a.get('basis')==b.get('basis') and a.get('basis') and 'Chưa xác nhận' not in a['basis'])
    same_period=bool(a.get('start')==b.get('start') and a.get('end')==b.get('end') and a.get('sessions')==b.get('sessions') and a)
    add('Đóng cửa dòng cuối',a.get('last_close_vnd'),b.get('last_close_vnd'),'đồng/cp',same_basis,
        'Cơ sở điều chỉnh giá thiếu/khác; chỉ đọc hai giá theo ngày riêng, chưa tính chênh lệch.')
    for key,label in [('price_return_pct','Thay đổi giá cả khoảng'),('max_drawdown_pct','Giảm sâu nhất từ đỉnh'),('daily_volatility_pct','Dao động giữa các phiên')]:
        add(label,a.get(key),b.get(key),'điểm phần trăm',same_period and same_basis,
            'Khoảng phiên hoặc cơ sở giá thiếu/khác; không lấy hiệu để gọi là cải thiện/xấu đi.')
    notes.append('Giá bản trước: '+str(a.get('start','chưa có'))+' → '+str(a.get('end','chưa có'))+
                 '; bản sau: '+str(b.get('start','chưa có'))+' → '+str(b.get('end','chưa có'))+'.')
    a,b=older['financial'] or {},newer['financial'] or {}
    same_year=bool(a and b and a.get('year')==b.get('year') and a.get('company_type')==b.get('company_type'))
    valid_year=same_year and not a.get('selected_period_has_identity_issues') and not b.get('selected_period_has_identity_issues')
    notes.append('Năm tài chính bản trước: '+str(a.get('year','chưa có'))+'; bản sau: '+str(b.get('year','chưa có'))+
                 '. Cùng năm mà đổi số có thể do nguồn cập nhật/điều chỉnh; chưa tự xác định nguyên nhân.')
    for key,label in [('revenue','Doanh thu / thu nhập'),('profit','LNST toàn doanh nghiệp'),('assets','Tài sản'),('liabilities','Nợ phải trả'),('equity','Vốn chủ')]:
        add(label,a.get(key),b.get(key),'đồng',valid_year,'Năm/mẫu biểu khác hoặc có cảnh báo kế toán; không coi hiệu hai số là tăng trưởng.')
    ac,bc=a.get('cash_flow',{}),b.get('cash_flow',{})
    for key,label in [('operating','Tiền kinh doanh thuần'),('investing','Tiền đầu tư thuần'),('financing','Tiền tài chính thuần')]:
        add(label,ac.get(key),bc.get(key),'đồng',valid_year and not ac.get('issues') and not bc.get('issues'),
            'Kỳ/mẫu biểu khác hoặc cảnh báo kế toán/dòng tiền; chưa tính chênh lệch.')
    for key,label in [('pe','P/E nguồn'),('pb','P/B nguồn')]:
        comparable=bool(a.get(key+'_basis') and a.get(key+'_basis')==b.get(key+'_basis'))
        add(label,a.get(key+'_source'),b.get(key+'_source'),'lần',comparable,
            'Thiếu/khác cơ sở tỷ số; chưa tính chênh lệch.')
    qa,qb=older.get('quarterly') or {},newer.get('quarterly') or {}
    if qa or qb:
        notes.append('Quý bản trước: '+str(qa.get('period','chưa có'))+'; bản sau: '+str(qb.get('period','chưa có'))+'. Chỉ xem số quý cạnh nhau khi chưa xác minh cơ sở kỳ; không gọi khác số là tăng trưởng.')
        for key,label in [('revenue','Doanh thu / thu nhập gắn kỳ quý'),('profit','LNST gắn kỳ quý')]:
            add(label,qa.get(key),qb.get(key),'đồng',False,'Bản tổng hợp chưa xác minh cơ sở quý riêng/lũy kế và phạm vi; không tính hiệu.')
    def news_key(item): return (' '.join(item['title'].casefold().split()),item['publisher'].casefold())
    news_available=older['news'] is not None and newer['news'] is not None
    old_news={news_key(i) for i in older['news'] or []}
    new_news=[i for i in newer['news'] or [] if news_key(i) not in old_news] if news_available else []
    def event_key(item): return (item['event_type'],item['title'],item.get('record_date'),item.get('ex_right_date'))
    events_available=older['events'] is not None and newer['events'] is not None
    old_events={event_key(i):i for i in older['events'] or []}
    added_events=[]
    changed_events=[]
    if events_available:
        for event in newer['events']:
            old=old_events.get(event_key(event))
            if old is None: added_events.append(event)
            elif old!=event: changed_events.append({'before':old,'after':event})
    notes.extend(['Tin/sự kiện mới nghĩa là mới xuất hiện trong hai tập kết quả, có thể là bài cũ mới được nguồn đưa vào. Không bảo đảm vừa công bố.',
                  'Chênh lệch tài chính cùng năm là so số nguồn giữa hai lần lưu; phạm vi hợp nhất/riêng và kiểm toán chưa được xác minh độc lập.',
                  'Tin hoặc sự kiện biến mất có thể do cửa sổ truy vấn/giới hạn kết quả, không có nghĩa bị rút hay hủy.',
                  'Cảnh báo so theo câu chữ của báo cáo: hết xuất hiện chưa chứng minh rủi ro đã được giải quyết. Không chấm điểm an toàn.'])
    return {'rows':rows,'notes':notes,'news_comparable':news_available,'new_news':new_news,
            'events_comparable':events_available,'new_events':added_events,'changed_events':changed_events,
            'new_risk_text':[v for v in newer['risks'] if v not in older['risks']],
            'absent_risk_text':[v for v in older['risks'] if v not in newer['risks']],
            'new_missing':[v for v in newer['missing'] if v not in older['missing']],
            'absent_missing':[v for v in older['missing'] if v not in newer['missing']]}
