"""Quarter-labelled statements with explicit flow basis and bounded derivations."""
from dataclasses import dataclass,field
from datetime import datetime

import pandas as pd

from business import VN,normalize_statement,item_value,period_identity_failures,statement_metadata,year_growth
from cash_flow import ITEMS,reconciles
from portfolio import symbol_code


@dataclass
class QuarterlySnapshot:
    symbol:str
    fetched_at:str
    income:object=None
    balance:object=None
    cash_flow:object=None
    errors:dict=field(default_factory=dict)


def fetch_quarterly(symbol,progress=None):
    from vnstock import Fundamental
    symbol=symbol_code(symbol)
    result=QuarterlySnapshot(symbol,datetime.now(VN).isoformat(timespec='seconds'))
    for name,kind in [('income','income_statement'),('balance','balance_sheet'),('cash_flow','cash_flow')]:
        if progress: progress(symbol+' · tải '+{'income':'kết quả kinh doanh quý','balance':'cân đối cuối quý','cash_flow':'dòng tiền gắn kỳ quý'}[name]+'…')
        try:
            raw=getattr(Fundamental('fhsc').equity(symbol),kind)(period='quarter',format='long',compat='v6')
            # Explicit mismatches are rejected even when old providers omit symbol metadata.
            if raw.attrs.get('symbol',symbol)!=symbol or raw.attrs.get('symbols',[symbol])!=[symbol]:
                raise ValueError('Mã nguồn không khớp.')
            setattr(result,name,normalize_statement(raw,kind,period='quarter'))
        except Exception:
            result.errors[name]='Chưa tải/kiểm chứng được '+{'income':'kết quả kinh doanh quý','balance':'cân đối cuối quý','cash_flow':'dòng tiền gắn kỳ quý'}[name]+'.'
    result.fetched_at=datetime.now(VN).isoformat(timespec='seconds')
    return result


def quarter_periods(snapshot):
    periods=set()
    for f in (snapshot.income,snapshot.balance,snapshot.cash_flow):
        if f is not None: periods.update(f.report_period.tolist())
    return sorted(periods,reverse=True)


def prior_year(period):
    q=pd.Period(period,freq='Q-DEC')
    p=q-4
    return f'{p.year}-Q{p.quarter}'


def same_scope(frame,period,confirmation):
    return bool(confirmation and confirmation.get('basis') in ('quarter','ytd')
                and str(confirmation.get('evidence','')).strip() and confirmation.get('same_scope') is True
                and period in confirmation.get('periods',[]))


def flow_value(frame,period,item,confirmation=None,mode='source'):
    value=item_value(frame,period,item)
    basis=confirmation['basis'] if same_scope(frame,period,confirmation) else 'unknown'
    if mode=='source': return value,basis
    if basis=='unknown': return None,'unknown'
    p=pd.Period(period,freq='Q-DEC')
    if mode=='quarter':
        if basis=='quarter' or p.quarter==1: return value,'quarter'
        prev=p-1
        previous=f'{prev.year}-Q{prev.quarter}'
        if not same_scope(frame,previous,confirmation) or period_identity_failures(frame,period) or period_identity_failures(frame,previous):
            return None,'quarter'
        previous_value=item_value(frame,previous,item)
        return (value-previous_value if value is not None and previous_value is not None else None),'quarter'
    if mode=='ytd':
        if basis=='ytd': return value,'ytd'
        periods=[f'{p.year}-Q{n}' for n in range(1,p.quarter+1)]
        if any(not same_scope(frame,q,confirmation) or period_identity_failures(frame,q) for q in periods):
            return None,'ytd'
        values=[item_value(frame,q,item) for q in periods]
        return (sum(values) if all(v is not None for v in values) else None),'ytd'
    raise ValueError('Chỉ hỗ trợ số nguồn/quý riêng/lũy kế.')


def quarter_metrics(snapshot,period,confirmations=None,mode='source'):
    confirmations=confirmations or {}
    if period not in quarter_periods(snapshot): raise ValueError('Chưa có kỳ quý đã yêu cầu.')
    types={f.attrs.get('company_type') for f in (snapshot.income,snapshot.balance,snapshot.cash_flow) if f is not None}
    if len(types)>1: raise ValueError('Mẫu biểu các báo cáo quý không khớp.')
    kind=next(iter(types),'unknown')
    revenue_id={'regular':'IS_NET_REVENUE','bank':'IS_TOTAL_OPERATING_INCOME'}.get(kind)
    previous=prior_year(period)
    income_confirmation=confirmations.get('income')
    cash_confirmation=confirmations.get('cash_flow')
    income_issues=period_identity_failures(snapshot.income,period)
    cash_issues=period_identity_failures(snapshot.cash_flow,period)
    balance_issues=period_identity_failures(snapshot.balance,period)
    get_income=lambda item,p=period:flow_value(snapshot.income,p,item,income_confirmation,mode)[0]
    result={'period':period,'comparison_period':previous,'fetched_at':snapshot.fetched_at,'company_type':kind,
            'revenue_label':'Tổng thu nhập hoạt động' if kind=='bank' else 'Doanh thu thuần',
            'revenue':get_income(revenue_id) if revenue_id else None,
            'profit':get_income('IS_NET_PROFIT_AFTER_TAX'),
            'previous_revenue':get_income(revenue_id,previous) if revenue_id else None,
            'previous_profit':get_income('IS_NET_PROFIT_AFTER_TAX',previous),
            'parent_profit':get_income('IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY'),
            'income_basis':flow_value(snapshot.income,period,'IS_NET_PROFIT_AFTER_TAX',income_confirmation,mode)[1],
            'cash_basis':flow_value(snapshot.cash_flow,period,ITEMS['operating'],cash_confirmation,mode)[1],
            'mode':mode,'confirmations':confirmations,
            'assets':item_value(snapshot.balance,period,'BS_TOTAL_ASSETS'),
            'liabilities':item_value(snapshot.balance,period,'BS_TOTAL_LIABILITIES'),
            'equity':item_value(snapshot.balance,period,'BS_EQUITY'),
            'cash':{k:flow_value(snapshot.cash_flow,period,code,cash_confirmation,mode)[0] for k,code in ITEMS.items()},
            'revenue_growth_pct':None,'profit_growth_pct':None,'income_issues':income_issues,
            'cash_issues':cash_issues,'balance_issues':balance_issues,'notes':[]}
    # Cash stock values must never be summed/subtracted as if they were flows.
    for key in ('opening','closing'):
        result['cash'][key]=item_value(snapshot.cash_flow,period,ITEMS[key]) if mode=='source' else None
    a,l,e=(result[k] for k in ('assets','liabilities','equity'))
    result['balance_ok']=reconciles([l,e],a)
    if result['balance_ok'] is False: balance_issues.append('Tài sản không khớp nợ phải trả + vốn chủ.')
    source_cash={k:item_value(snapshot.cash_flow,period,code) for k,code in ITEMS.items()}
    result['source_flow_ok']=reconciles([source_cash[k] for k in ('operating','investing','financing')],source_cash['net'])
    result['source_cash_ok']=reconciles([source_cash[k] for k in ('opening','net','fx')],source_cash['closing'])
    if result['source_flow_ok'] is False or result['source_cash_ok'] is False: cash_issues.append('Số nguồn dòng tiền không khớp phép đối chiếu.')
    if result['income_basis']=='unknown': result['notes'].append('Nguồn chỉ gắn nhãn kỳ quý; chưa xác minh kết quả kinh doanh là quý riêng hay lũy kế. Chưa tính tăng trưởng hoặc tổng 4 quý.')
    if result['cash_basis']=='unknown': result['notes'].append('Dòng tiền chưa xác minh quý riêng/lũy kế. Không so tiền kinh doanh với lợi nhuận khi chưa chắc cùng phạm vi kỳ.')
    if (not income_issues and not period_identity_failures(snapshot.income,previous)
            and same_scope(snapshot.income,period,income_confirmation) and same_scope(snapshot.income,previous,income_confirmation)):
        for key,item in [('revenue',revenue_id),('profit','IS_NET_PROFIT_AFTER_TAX')]:
            prev_value=get_income(item,previous) if item else None
            result[key+'_growth_pct']=year_growth(result[key],prev_value)[0]
    if income_issues: result['notes'].append('Có cảnh báo kế toán kết quả kinh doanh ở kỳ này; chưa dùng tăng trưởng để nhận xét.')
    if cash_issues: result['notes'].append('Có cảnh báo đối chiếu dòng tiền kỳ này; giữ số nguồn để kiểm tra.')
    if mode!='source': result['notes'].append('Số quy đổi do Python cộng/trừ trên các kỳ đã được người dùng xác nhận. Thiếu quý hoặc kỳ bị lỗi thì giữ trống; tiền đầu/cuối kỳ không cộng dồn.')
    result['notes'].append('Quý mới nhất là kỳ mới nhất nguồn trả có đủ nhãn và đã kết thúc, chưa chứng minh đây là công bố mới nhất. Chưa xác minh độc lập ngày công bố, kiểm toán hoặc phạm vi hợp nhất/riêng.')
    result['notes'].append('So cùng quý năm trước hoặc cùng số tháng lũy kế. Chưa tự điều chỉnh thay đổi phạm vi hợp nhất, chính sách kế toán hay tính thời vụ; chưa tính EPS/TTM hoặc nhân 4 lợi nhuận quý.')
    return result


def quarter_report(symbol,metrics):
    from explanations import number
    amount=lambda v:'chưa có số liệu phù hợp' if v is None else number(v/1e9)+' tỷ đồng'
    label={'unknown':'chưa xác minh quý riêng/lũy kế','quarter':'quý riêng đã được người dùng xác nhận cơ sở','ytd':'lũy kế từ đầu năm đã được người dùng xác nhận cơ sở'}
    m=metrics
    lines=[f"**{symbol} — số nguồn gắn kỳ {m['period']}**",
           'Kết quả kinh doanh: '+label[m['income_basis']]+'. Dòng tiền: '+label[m['cash_basis']]+'.',
           m['revenue_label']+': '+amount(m['revenue'])+'; LNST toàn doanh nghiệp: '+amount(m['profit'])+'.',
           'Tại cuối kỳ: tài sản '+amount(m['assets'])+'; nợ phải trả '+amount(m['liabilities'])+'; vốn chủ '+amount(m['equity'])+'.',
           'Tiền kinh doanh thuần '+amount(m['cash']['operating'])+'; đầu tư thuần '+amount(m['cash']['investing'])+'; tài chính thuần '+amount(m['cash']['financing'])+'.']
    for key,title in [('revenue','Doanh thu/thu nhập'),('profit','LNST')]:
        growth=m[key+'_growth_pct']
        lines.append(title+' so với '+m['comparison_period']+': '+(number(growth,signed=True)+'%' if growth is not None else 'chưa đủ cơ sở tính %')+'.')
    lines.extend(m['notes'])
    return '\n\n'.join(lines)


def quarterly_metadata(snapshot):
    return {name:statement_metadata(f) for name in ('income','balance','cash_flow') if (f:=getattr(snapshot,name)) is not None}
