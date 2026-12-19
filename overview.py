"""Read public saved reports for watched symbols. No account or provider calls on open."""
import json
import sqlite3

from catalog import CACHE,normalize_catalog
from portfolio import symbol_code
from stock_report import build_report


def local_company_names(session_catalog=None):
    if session_catalog is not None: return session_catalog.companies
    try:
        data=json.loads(CACHE.read_text(encoding='utf-8'))
        return normalize_catalog(data['companies']) if data.get('source')=='fhsc' else {}
    except (OSError,ValueError,KeyError,TypeError): return {}


def overview_items(symbols,history,companies=None):
    result=[]
    companies=companies or {}
    for value in symbols:
        symbol=symbol_code(value)
        item={'symbol':symbol,'name':companies.get(symbol,symbol),'saved':None,'error':None,'fallback_price':None}
        try:
            saved=history.latest(symbol)
            if saved and saved['report']['symbol']!=symbol: raise ValueError('Report symbol mismatch')
            item['saved']=saved
            if saved and not saved['report']['price']:
                for row in history.list(symbol):
                    previous=history.load(symbol,row['id'])
                    if previous['report'].get('price') and previous['report']['symbol']==symbol:
                        item['fallback_price']={'price':previous['report']['price'],'report_at':previous['fetched_at']}
                        break
        except (OSError,sqlite3.Error,ValueError,KeyError,TypeError):
            item['error']='Chưa đọc được báo cáo lưu cho mã này. Không tự đặt lại hoặc xóa dữ liệu.'
        result.append(item)
    return result


def attention_text(item):
    if item['error']: return item['error']
    if not item['saved']: return 'Chưa có báo cáo lưu. Tạo báo cáo để xem bức tranh doanh nghiệp.'
    report=item['saved']['report']
    if any(e.get('cash_title_conflict') for e in report.get('events') or []):
        return 'Số cổ tức cần đối chiếu: tiêu đề nguồn ghi 0, cột chuẩn hóa có số dương; chưa xác minh tiền thực trả.'
    if report['missing']: return 'Bản báo cáo có phần thiếu: '+report['missing'][0]
    if report['risks']: return report['risks'][0]
    return None


def update_overview(symbols,history,fetcher,progress=None):
    """Explicit refresh; preserve previous reports if no section can be loaded."""
    if not 1<=len(symbols)<=3: raise ValueError('Chọn 1–3 mã để cập nhật mỗi lượt.')
    results={}
    for value in symbols:
        symbol=symbol_code(value)
        try:
            raw=fetcher(symbol,days=180,progress=progress)
            if raw.symbol!=symbol: raise ValueError('Report symbol mismatch')
            report=build_report(raw)
            if not any(report.get(k) is not None for k in ('price','financial','quarterly','news','events')):
                results[symbol]={'error':'Lượt tải chưa có phần dữ liệu hợp lệ. Giữ bản cũ theo ngày đã lưu, không gắn ngày mới vào số cũ.'}
                continue
            try:
                snapshot_id=history.save(report,180)
                results[symbol]={'report':report,'id':snapshot_id,'error':None}
            except (OSError,sqlite3.Error,ValueError,TypeError):
                results[symbol]={'report':report,'id':None,'error':'Đã tải được nhưng chưa ghi lịch sử. Bản mới chỉ còn trong phiên; tải tệp để giữ lại.'}
        except Exception:
            results[symbol]={'error':'Chưa cập nhật được. Bản cũ được giữ theo ngày nguồn; kiểm tra kết nối/quyền nguồn rồi thử lại.'}
    return results
