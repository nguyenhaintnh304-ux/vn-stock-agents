"""Public annual statements and explicitly separated valuation assumptions."""
from dataclasses import dataclass, field
from datetime import datetime
import math
import re
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from portfolio import symbol_code, fetch_valuation_quote

VN=ZoneInfo('Asia/Ho_Chi_Minh')
TEMPLATES={'regular':'DN','bank':'TCTD','securities':'CTCK','insurance':'DNPNT'}


@dataclass
class BusinessSnapshot:
    symbol: str
    fetched_at: str
    income: pd.DataFrame | None = None
    balance: pd.DataFrame | None = None
    summary: pd.DataFrame | None = None
    quote: dict | None = None
    errors: dict = field(default_factory=dict)
    cash_flow: pd.DataFrame | None = None


def statement_metadata(frame):
    return {k:frame.attrs[k] for k in ['source','route','profile','template','company_type','statement',
            'taxonomy','identities','retrieved_at','scope','currency','excluded_periods'] if k in frame.attrs}


def normalize_statement(frame, kind, now=None, period='year'):
    now=now or datetime.now(VN)
    required={'report_period','item_id','item_name','item_unit','item_value'}
    if not required.issubset(frame.columns):
        raise ValueError('Bảng báo cáo thiếu cột chuẩn; chưa phân tích.')
    attrs=frame.attrs
    if (attrs.get('source')!='fhsc' or attrs.get('profile')!='v6' or attrs.get('truncated')
            or attrs.get('route') != 'fundamental.equity.'+kind):
        raise ValueError('Nguồn/hồ sơ/báo cáo không khớp hoặc dữ liệu bị cắt.')
    if TEMPLATES.get(attrs.get('company_type')) != attrs.get('template'):
        raise ValueError('Chưa xác minh được mẫu biểu doanh nghiệp; không tự đoán theo mã.')
    result=frame.copy()
    if result[['report_period','item_id','item_name','item_unit']].isna().any().any():
        raise ValueError('Báo cáo thiếu định danh kỳ, chỉ tiêu hoặc đơn vị.')
    result['report_period']=result['report_period'].astype(str)
    pattern=r'(19|20)\d{2}' if period=='year' else r'(19|20)\d{2}-Q[1-4]' if period=='quarter' else None
    if pattern is None or not result.report_period.str.fullmatch(pattern).all():
        raise ValueError('Kỳ báo cáo không đúng loại năm/quý đã yêu cầu; không trộn kỳ.')
    if period=='quarter':
        # A quarter's label does not prove publication; keep only quarters already ended.
        completed=result.report_period.map(lambda p:pd.Period(p,freq='Q-DEC').end_time.date()<now.date())
    else:
        completed=result.report_period.astype(int)<=now.year
    excluded=sorted(result.loc[~completed,'report_period'].unique())
    result=result.loc[completed].copy()
    result.attrs['excluded_periods']=excluded
    if result.duplicated(['report_period','item_id']).any():
        raise ValueError('Nguồn có dòng chỉ tiêu trùng kỳ; chưa tự gộp hay chọn một dòng.')
    if not result.item_unit.isin(['dong','dong_per_share']).all():
        raise ValueError('Đơn vị báo cáo chưa xác minh; không tự đoán triệu/tỷ đồng.')
    result['item_value']=pd.to_numeric(result.item_value,errors='raise')
    values=result.item_value.dropna().to_numpy(dtype='float64')
    if not np.isfinite(values).all():
        raise ValueError('Báo cáo có giá trị vô hạn; chưa phân tích.')
    return result.sort_values(['report_period','item_id']).reset_index(drop=True)


def normalize_summary(frame,symbol,contract):
    if (frame.attrs.get('source')!='fhsc' or frame.attrs.get('profile')!='v6'
            or frame.attrs.get('truncated') or len(frame)!=1 or 'symbol' not in frame
            or str(frame.iloc[0]['symbol'])!=symbol):
        raise ValueError('Bảng định giá không khớp mã/nguồn/hồ sơ.')
    if any(contract.get('units',{}).get(k)!='ratio' for k in ('pe','pb')):
        raise ValueError('Đơn vị P/E hoặc P/B đã thay đổi; chưa hiển thị.')
    result=frame.copy()
    for key in ('pe','pb'):
        if key not in result:
            raise ValueError('Bảng định giá thiếu P/E hoặc P/B.')
        result[key]=pd.to_numeric(result[key],errors='raise')
        if not result[key].dropna().map(math.isfinite).all():
            raise ValueError('Chỉ số định giá không hữu hạn.')
    return result


def fetch_business(symbol,progress=None):
    symbol=symbol_code(symbol)
    from vnstock import Fundamental,Market,_core
    import json
    snapshot=BusinessSnapshot(symbol,datetime.now(VN).isoformat(timespec='seconds'))
    for name,label in [('income','Kết quả kinh doanh'),('balance','Cân đối kế toán'),('cash_flow','Lưu chuyển tiền tệ'),('summary','P/E và P/B theo nguồn'),('quote','Giá bảng giá gần nhất')]:
        if progress:
            progress('Đang lấy '+label+'…')
        try:
            if name in ('income','balance','cash_flow'):
                kind={'income':'income_statement','balance':'balance_sheet','cash_flow':'cash_flow'}[name]
                frame=getattr(Fundamental('fhsc').equity(symbol),kind)(period='year',format='long',compat='v6')
                setattr(snapshot,name,normalize_statement(frame,kind))
            elif name=='summary':
                frame=Market('fhsc').equity(symbol).summary(compat='v6')
                contract=json.loads(_core.contract_route('market.equity.summary') or '{}')
                snapshot.summary=normalize_summary(frame,symbol,contract)
            else:
                snapshot.quote=fetch_valuation_quote(symbol)
        except Exception as exc:
            # Provider exceptions can contain request details; return only a machine error code.
            code=getattr(exc,'code',None)
            suffix=f' ({code})' if isinstance(code,str) and re.fullmatch('[A-Z0-9_]+',code) else ''
            snapshot.errors[name]=label+': chưa lấy/kiểm chứng được dữ liệu'+suffix+'.'
    snapshot.fetched_at=datetime.now(VN).isoformat(timespec='seconds')
    return snapshot


def report_years(snapshot):
    years=set()
    for frame in (snapshot.income,snapshot.balance,snapshot.cash_flow):
        if frame is not None:
            years.update(frame.report_period.tolist())
    return sorted(years,reverse=True)


def item_value(frame,year,item_id,unit='dong'):
    if frame is None:
        return None
    rows=frame.loc[frame.report_period.eq(str(year)) & frame.item_id.eq(item_id)]
    if rows.empty:
        return None
    if len(rows)!=1 or rows.iloc[0].item_unit!=unit:
        raise ValueError('Chỉ tiêu trùng hoặc sai đơn vị; chưa tính.')
    value=rows.iloc[0].item_value
    return None if pd.isna(value) else float(value)


def period_identity_failures(frame,year):
    if frame is None:
        return []
    failed=frame.attrs.get('identities',{}).get('failed',[])
    relevant=[]
    for failure in failed:
        if isinstance(failure,dict):
            period=failure.get('report_period',failure.get('period'))
            if period is None or str(period)==str(year):
                relevant.append(failure)
            continue
        text=str(failure)
        periods=re.findall(r'\b(?:19|20)\d{2}(?:-Q[1-4])?\b',text)
        if not periods or str(year) in periods:
            relevant.append(failure)
    return relevant


def year_metrics(snapshot,year):
    year=str(year)
    types={f.attrs.get('company_type') for f in (snapshot.income,snapshot.balance,snapshot.cash_flow) if f is not None}
    if len(types)>1:
        raise ValueError('Hai báo cáo dùng mẫu biểu khác nhau; chưa ghép số liệu.')
    kind=next(iter(types),'unknown')
    revenue_id={'regular':'IS_NET_REVENUE','bank':'IS_TOTAL_OPERATING_INCOME'}.get(kind)
    revenue_label='Tổng thu nhập hoạt động' if kind=='bank' else 'Doanh thu thuần'
    get_i=lambda key,unit='dong':item_value(snapshot.income,year,key,unit)
    get_b=lambda key:item_value(snapshot.balance,year,key)
    result={'year':year,'company_type':kind,'revenue_label':revenue_label,'revenue_id':revenue_id,
            'revenue':get_i(revenue_id) if revenue_id else None,
            'profit':get_i('IS_NET_PROFIT_AFTER_TAX'),
            'parent_profit':get_i('IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY'),
            'assets':get_b('BS_TOTAL_ASSETS'),'liabilities':get_b('BS_TOTAL_LIABILITIES'),
            'equity':get_b('BS_EQUITY'),'deposits':get_b('BS_CUSTOMER_DEPOSITS') if kind=='bank' else None,
            'eps':get_i('IS_BASIC_EARNINGS_PER_SHARE','dong_per_share')}
    issues=period_identity_failures(snapshot.income,year)+period_identity_failures(snapshot.balance,year)
    a,l,e=result['assets'],result['liabilities'],result['equity']
    balance_ok=None
    if all(value is not None for value in (a,l,e)):
        balance_ok=abs(a-l-e)<=max(1,abs(a)*1e-6)
        if not balance_ok:
            issues.append('Tài sản không khớp nợ phải trả + vốn chủ sở hữu trong kỳ đã chọn.')
    result.update(issues=issues,balance_ok=balance_ok,liabilities_assets_pct=None,net_margin_pct=None)
    if not issues:
        if a is not None and l is not None and a>0 and l>=0:
            result['liabilities_assets_pct']=l/a*100
        if kind=='regular' and result['revenue'] is not None and result['revenue']>0 and result['profit'] is not None:
            result['net_margin_pct']=result['profit']/result['revenue']*100
    return result


def year_growth(current,previous):
    if current is None or previous is None:
        return None,'Thiếu số năm hiện tại hoặc năm liền trước; không tự nội suy.'
    if previous<=0:
        return None,'Không tính tăng trưởng % vì số năm liền trước không dương; hãy đọc mức lãi/lỗ tuyệt đối.'
    return (current/previous-1)*100,'So với đúng năm liền trước từ cùng nguồn; cần đối chiếu cùng phạm vi báo cáo.'


def pe_scenarios(eps,multiples):
    if eps is None or not math.isfinite(float(eps)) or eps<=0:
        raise ValueError('Chưa có EPS năm dương; không tính giá tham chiếu P/E.')
    if not multiples or any(not math.isfinite(float(p)) or p<=0 or p>200 for p in multiples):
        raise ValueError('P/E giả định phải dương và không quá 200 lần trong công cụ minh họa.')
    return [{'P/E giả định (lần)':float(p),'Giá theo giả định (đồng/cp)':float(eps)*float(p)} for p in multiples]


def business_facts(snapshot,metrics):
    from cash_flow import cash_flow_metrics
    facts={key:metrics[key] for key in ['year','company_type','revenue_label','revenue','profit','parent_profit',
                                      'assets','liabilities','equity','eps']}
    facts.update(symbol=snapshot.symbol,fetched_at=snapshot.fetched_at,
                 selected_period_has_identity_issues=bool(metrics['issues']))
    facts['cash_flow']=cash_flow_metrics(snapshot,metrics['year'])
    for key in ('pe','pb'):
        value=None if snapshot.summary is None else snapshot.summary.iloc[0][key]
        facts[key+'_source']=None if value is None or pd.isna(value) else float(value)
        facts[key+'_basis']=None if snapshot.summary is None else snapshot.summary.attrs.get('column_basis',{}).get(key)
    return facts


def business_plain_report(facts):
    from explanations import number
    amount=lambda value:'chưa có số liệu' if value is None else number(value/1e9)+' tỷ đồng'
    lines=[f"**{facts['symbol']} — báo cáo năm {facts['year']} theo FHSC / Finhay.**",
           f"- {facts['revenue_label']}: **{amount(facts['revenue'])}**; lợi nhuận sau thuế toàn doanh nghiệp: **{amount(facts['profit'])}**.",
           f"- Tổng tài sản: **{amount(facts['assets'])}**; tổng nợ phải trả: **{amount(facts['liabilities'])}**; vốn chủ sở hữu: **{amount(facts['equity'])}**.",
           'Nợ phải trả không đồng nghĩa toàn bộ là nợ vay có lãi. Lợi nhuận kế toán không đồng nghĩa dòng tiền thực thu.']
    if facts['company_type']=='bank':
        lines.append('Đây là mẫu ngân hàng: thu nhập hoạt động thay cho doanh thu bán hàng; nợ phải trả có tiền gửi khách hàng. Không dùng ngưỡng nợ của doanh nghiệp sản xuất để chấm điểm ngân hàng.')
    if 'cash_flow' in facts:
        from cash_flow import cash_flow_plain_report
        lines.append(cash_flow_plain_report(facts['cash_flow']))
    for key in ('pe','pb'):
        value=facts[key+'_source']
        text='chưa có chỉ số dương phù hợp để diễn giải' if value is None or value<=0 else number(value)+' lần'
        lines.append(f"- {key.upper()[0]}/{key.upper()[1]} ở bảng tổng quan: **{text}**; cơ sở nguồn: {facts[key+'_basis'] or 'chưa ghi rõ'}.")
    if facts['selected_period_has_identity_issues']:
        lines.append('Kỳ đã chọn có cảnh báo đối chiếu kế toán. Chưa dùng kỳ này để tính tỷ lệ hoặc tăng trưởng.')
    lines.append(f"Tải về {facts['fetched_at']}. P/E/P/B là bảng tổng quan lúc tải, không phải chỉ số lịch sử của năm trên. "
                 'Chưa xác minh độc lập toàn bộ báo cáo, phạm vi hợp nhất/riêng và kiểm toán. Không suy giá hiện tại bằng EPS năm × P/E TTM, không kết luận mua/bán từ các chỉ số này.')
    return '\n\n'.join(lines)
