"""Synthetic quarterly/YTD examples; no remote data or private accounts."""
from copy import deepcopy
from datetime import datetime
import json

import pandas as pd
import pytest

from business import normalize_statement,VN
from quarterly import QuarterlySnapshot,quarter_periods,quarter_metrics,flow_value,quarter_report
from cash_flow import ITEMS
from stock_report import build_report,report_text
from report_history import ReportHistory,compare_reports
from test_stock_report import report_input,NOW


def statement(kind,rows,company_type='regular'):
    f=pd.DataFrame([{'report_period':period,'item_id':item,'item_name':item,'item_value':value,'item_unit':'dong'}
                    for period,item,value in rows])
    f.attrs.update(source='fhsc',profile='v6',route='fundamental.equity.'+kind,
                   company_type=company_type,template='TCTD' if company_type=='bank' else 'DN',
                   identities={'failed':[]})
    return normalize_statement(f,kind,NOW,period='quarter')


def sample_quarters(kind='regular',basis='quarter'):
    income=[]; balance=[]; cash=[]
    rev_key='IS_TOTAL_OPERATING_INCOME' if kind=='bank' else 'IS_NET_REVENUE'
    for year,mult in [(2025,1),(2026,2)]:
        cumulative=0
        for q,rev in [(1,100e9),(2,120e9),(3,130e9)]:
            cumulative+=rev
            value=(rev if basis=='quarter' else cumulative)*mult
            period=f'{year}-Q{q}'
            income.extend([(period,rev_key,value),(period,'IS_NET_PROFIT_AFTER_TAX',value*.1)])
            balance.extend((period,item,v) for item,v in [('BS_TOTAL_ASSETS',1000e9),('BS_TOTAL_LIABILITIES',600e9),('BS_EQUITY',400e9)])
            cf={'operating':value*.2,'investing':-value*.1,'financing':-value*.05,'net':value*.05,
                'opening':10e9,'fx':0,'closing':10e9+value*.05}
            cash.extend((period,ITEMS[k],v) for k,v in cf.items())
    return QuarterlySnapshot('MBB' if kind=='bank' else 'FPT',NOW.isoformat(),
                             statement('income_statement',income,kind),statement('balance_sheet',balance,kind),
                             statement('cash_flow',cash,kind))


def confirmation(basis):
    c={'basis':basis,'same_scope':True,'evidence':'BCTC giả lập xác nhận cột kỳ — chỉ dùng test',
       'periods':[f'{y}-Q{q}' for y in (2025,2026) for q in (1,2,3)],'origin':'user_confirmation'}
    return {'income':c,'cash_flow':deepcopy(c)}


def test_default_unknown_preserves_numbers_without_guessing_or_percent():
    m=quarter_metrics(sample_quarters(),'2026-Q3')
    assert m['revenue']==260e9 and m['profit']==26e9
    assert m['previous_profit']==13e9 and m['comparison_period']=='2025-Q3'
    assert m['income_basis']=='unknown' and m['cash_basis']=='unknown'
    assert m['profit_growth_pct'] is None
    assert m['assets']==1000e9 and m['balance_ok'] is True
    assert m['source_flow_ok'] is True and m['source_cash_ok'] is True
    assert 'chưa xác minh' in quarter_report('FPT',m)
    json.dumps(m,allow_nan=False)


def test_period_format_is_canonical_and_previous_year_matches():
    from quarterly import prior_year
    assert prior_year('2026-Q3')=='2025-Q3'


def test_confirmed_standalone_to_ytd_sums_exact_quarters_and_keeps_stocks_separate():
    s=sample_quarters()
    m=quarter_metrics(s,'2026-Q3',confirmation('quarter'),'ytd')
    assert m['revenue']==700e9 and m['profit']==70e9
    assert m['profit_growth_pct']==pytest.approx(100)
    assert m['cash']['opening'] is None and m['cash']['closing'] is None
    assert m['assets']==1000e9


def test_confirmed_ytd_to_quarter_subtracts_previous_same_year_and_never_crosses_year():
    s=sample_quarters(basis='ytd')
    c=confirmation('ytd')
    m=quarter_metrics(s,'2026-Q3',c,'quarter')
    assert m['revenue']==260e9 and m['profit']==26e9
    assert m['profit_growth_pct']==pytest.approx(100)
    first=quarter_metrics(s,'2026-Q1',c,'quarter')
    assert first['revenue']==200e9


def test_missing_quarter_or_missing_confirmation_does_not_fabricate_derivative():
    s=sample_quarters()
    s.income=s.income.loc[s.income.report_period.ne('2026-Q2')].copy()
    assert quarter_metrics(s,'2026-Q3',confirmation('quarter'),'ytd')['revenue'] is None
    assert quarter_metrics(s,'2026-Q3',None,'quarter')['revenue'] is None
    c=confirmation('quarter'); c['income']['evidence']=''
    assert quarter_metrics(s,'2026-Q3',c)['income_basis']=='unknown'
    s=sample_quarters(basis='ytd')
    s.income=s.income.loc[s.income.report_period.ne('2026-Q2')].copy()
    assert quarter_metrics(s,'2026-Q3',confirmation('ytd'),'quarter')['revenue'] is None


def test_confirmation_is_period_bound_and_requires_scope_check():
    s=sample_quarters()
    c=confirmation('quarter'); c['income']['same_scope']=False
    assert quarter_metrics(s,'2026-Q3',c)['profit_growth_pct'] is None
    c=confirmation('quarter'); c['income']['periods']=['2026-Q3']
    assert quarter_metrics(s,'2026-Q3',c)['profit_growth_pct'] is None


def test_closed_quarters_only_and_annual_default_still_rejects_quarter():
    f=sample_quarters().income
    f.loc[f.report_period.eq('2026-Q3'),'report_period']='2026-Q4'
    normalized=normalize_statement(f,'income_statement',NOW,period='quarter')
    assert '2026-Q4' not in normalized.report_period.tolist()
    assert normalized.attrs['excluded_periods']==['2026-Q4']
    with pytest.raises(ValueError): normalize_statement(f,'income_statement',NOW)
    f=sample_quarters().income
    exact_end=datetime(2026,9,30,23,59,tzinfo=VN)
    assert '2026-Q3' not in normalize_statement(f,'income_statement',exact_end,period='quarter').report_period.tolist()


@pytest.mark.parametrize('problem',['duplicate','unit','period','infinite','source','template'])
def test_bad_quarter_schema_fails_closed(problem):
    f=sample_quarters().income
    if problem=='duplicate': f=pd.concat([f,f.iloc[:1]])
    elif problem=='unit': f.loc[0,'item_unit']='billion_vnd'
    elif problem=='period': f.loc[0,'report_period']='2026'
    elif problem=='infinite': f.loc[0,'item_value']=float('inf')
    elif problem=='source': f.attrs['source']='other'
    else: f.attrs['template']='TCTD'
    with pytest.raises(ValueError): normalize_statement(f,'income_statement',NOW,period='quarter')


def test_older_identity_issue_does_not_hide_current_but_current_issue_blocks_growth():
    s=sample_quarters()
    s.income.attrs['identities']['failed']=[{'period':'2014-Q3','total':'profit'}]
    assert quarter_metrics(s,'2026-Q3',confirmation('quarter'))['profit_growth_pct']==pytest.approx(100)
    s.income.attrs['identities']['failed']=[{'period':'2026-Q3','total':'profit'}]
    assert quarter_metrics(s,'2026-Q3',confirmation('quarter'))['profit_growth_pct'] is None


def test_bank_income_label_and_no_generic_cash_profit_quality_ratio():
    s=sample_quarters('bank')
    m=quarter_metrics(s,'2026-Q3')
    assert m['revenue_label']=='Tổng thu nhập hoạt động'
    assert 'operating_profit_ratio' not in m
    s.balance.attrs['company_type']='regular'
    with pytest.raises(ValueError): quarter_metrics(s,'2026-Q3')


def test_nonpositive_prior_profit_and_missing_balance_stay_explicit():
    s=sample_quarters()
    s.income.loc[s.income.report_period.eq('2025-Q3')&s.income.item_id.eq('IS_NET_PROFIT_AFTER_TAX'),'item_value']=0
    s.balance=s.balance.loc[s.balance.report_period.ne('2026-Q3')].copy()
    m=quarter_metrics(s,'2026-Q3',confirmation('quarter'))
    assert m['profit_growth_pct'] is None and m['assets'] is None


def test_quarters_integrate_in_report_and_history_old_format_still_opens(tmp_path):
    raw=report_input(); old=build_report(raw,NOW)
    raw.quarterly=sample_quarters()
    new=build_report(raw,NOW)
    assert new['quarterly']['period']=='2026-Q3'
    assert new['quarterly']['income_basis']=='unknown'
    assert 'Báo cáo quý gần nhất' in report_text(new)
    store=ReportHistory(tmp_path/'history.sqlite3')
    first=store.save(old,180); second=store.save(new,180)
    assert store.load('FPT',first)['report']==old
    assert store.load('FPT',second)['report']==new
    diff=compare_reports(old,new)
    assert any('gắn kỳ quý' in r['Chỉ tiêu'] for r in diff['rows'])


def test_quarter_fetch_pipeline_and_agent_facts_keep_unknown_basis_without_private_notes():
    from stock_report import fetch_report,agent_facts
    sample=report_input()
    calls=[]
    def quarter_fetch(symbol,progress=None):
        calls.append(symbol)
        return sample_quarters()
    raw=fetch_report('FPT',180,now=NOW,price_fetcher=lambda *a:sample.prices,
                     business_fetcher=lambda *a,**k:sample.business,updates_fetcher=lambda *a,**k:sample.updates,
                     quarterly_fetcher=quarter_fetch)
    report=build_report(raw,NOW)
    assert calls==['FPT'] and report['quarterly']['period']=='2026-Q3'
    facts=agent_facts(report)
    assert facts['quarterly']['income_basis']=='unknown'
    assert 'confirmations' not in facts['quarterly']
