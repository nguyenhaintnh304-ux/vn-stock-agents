from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from business import (BusinessSnapshot,normalize_statement,normalize_summary,year_metrics,
                      report_years,year_growth,pe_scenarios,business_facts,business_plain_report)

NOW=datetime(2026,12,10,tzinfo=ZoneInfo('Asia/Ho_Chi_Minh'))


def frame(kind,rows,company_type='regular'):
    result=pd.DataFrame([{'report_period':str(year),'item_id':key,'item_name':key,
                          'item_unit':unit,'item_value':value} for year,key,value,unit in rows])
    result.attrs.update(source='fhsc',profile='v6',route='fundamental.equity.'+kind,
                        company_type=company_type,template='TCTD' if company_type=='bank' else 'DN',
                        identities={'checked':1,'passed':1,'failed':[]})
    return normalize_statement(result,kind,NOW)


def sample_snapshot(symbol='FPT',company_type='regular'):
    revenue_id='IS_TOTAL_OPERATING_INCOME' if company_type=='bank' else 'IS_NET_REVENUE'
    income=frame('income_statement',[(year,key,value,unit) for year,rev,profit in [(2024,100e9,10e9),(2025,120e9,12e9)]
                                     for key,value,unit in [(revenue_id,rev,'dong'),('IS_NET_PROFIT_AFTER_TAX',profit,'dong'),
                                                           ('IS_BASIC_EARNINGS_PER_SHARE',5000,'dong_per_share')]],company_type)
    balance=frame('balance_sheet',[(year,key,value,'dong') for year in (2024,2025)
                                   for key,value in [('BS_TOTAL_ASSETS',100e9),('BS_TOTAL_LIABILITIES',60e9),
                                                     ('BS_EQUITY',40e9),('BS_CUSTOMER_DEPOSITS',50e9)]],company_type)
    summary=pd.DataFrame([{'symbol':symbol,'pe':10.0,'pb':2.0,'eps':9999}])
    summary.attrs.update(source='fhsc',profile='v6',column_basis={'pe':'current_price_trailing_12m','pb':'current_price_latest_book'})
    return BusinessSnapshot(symbol,'2026-12-10T10:00:00+07:00',income,balance,summary)


def test_units_revenue_profit_liabilities_and_equity_are_not_multiplied_by_price_scale():
    snapshot=sample_snapshot()
    result=year_metrics(snapshot,'2025')
    assert result['revenue']==120e9 and result['profit']==12e9
    assert result['liabilities_assets_pct']==pytest.approx(60)
    assert result['net_margin_pct']==pytest.approx(10)
    assert result['balance_ok'] is True


def test_bank_uses_operating_income_and_does_not_assign_generic_profit_margin():
    result=year_metrics(sample_snapshot('MBB','bank'),'2025')
    assert result['revenue_id']=='IS_TOTAL_OPERATING_INCOME'
    assert result['revenue_label']=='Tổng thu nhập hoạt động'
    assert result['deposits']==50e9 and result['net_margin_pct'] is None


def test_missing_annual_value_stays_missing_and_zero_is_not_missing():
    snapshot=sample_snapshot()
    snapshot.income.loc[snapshot.income.report_period.eq('2025') & snapshot.income.item_id.eq('IS_NET_REVENUE'),'item_value']=float('nan')
    snapshot.income.loc[snapshot.income.report_period.eq('2025') & snapshot.income.item_id.eq('IS_NET_PROFIT_AFTER_TAX'),'item_value']=0
    result=year_metrics(snapshot,'2025')
    assert result['revenue'] is None and result['profit']==0
    assert result['net_margin_pct'] is None


def test_growth_requires_previous_positive_value_and_preserves_loss():
    assert year_growth(120,100)[0]==pytest.approx(20)
    assert year_growth(-20,100)[0]==pytest.approx(-120)
    for previous in (None,0,-100):
        assert year_growth(100,previous)[0] is None


def test_does_not_substitute_an_older_balance_year():
    snapshot=sample_snapshot()
    snapshot.balance=snapshot.balance.loc[snapshot.balance.report_period.eq('2024')].copy()
    result=year_metrics(snapshot,'2025')
    assert result['revenue']==120e9 and result['assets'] is None and result['liabilities_assets_pct'] is None


def test_balance_failure_blocks_derived_ratios_without_changing_source_values():
    snapshot=sample_snapshot()
    snapshot.balance.loc[snapshot.balance.report_period.eq('2025') & snapshot.balance.item_id.eq('BS_EQUITY'),'item_value']=1e9
    result=year_metrics(snapshot,'2025')
    assert result['equity']==1e9 and result['balance_ok'] is False
    assert result['issues'] and result['liabilities_assets_pct'] is None and result['net_margin_pct'] is None


def test_historical_identity_failure_is_not_assigned_to_current_year():
    snapshot=sample_snapshot()
    snapshot.income.attrs['identities']['failed']=[{'period':'2007','identity':'IS_PROFIT_BEFORE_TAX'}]
    assert not year_metrics(snapshot,'2025')['issues']
    snapshot.income.attrs['identities']['failed']=[{'period':'2025','identity':'IS_PROFIT_BEFORE_TAX'}]
    assert year_metrics(snapshot,'2025')['issues']


@pytest.mark.parametrize('issue',['duplicate','unit','quarter','template','infinite'])
def test_report_schema_errors_fail_closed(issue):
    snapshot=sample_snapshot()
    raw=snapshot.income.copy()
    if issue=='duplicate': raw=pd.concat([raw,raw.iloc[:1]])
    elif issue=='unit': raw.loc[0,'item_unit']='billion_vnd'
    elif issue=='quarter': raw.loc[0,'report_period']='2025-Q4'
    elif issue=='template': raw.attrs['template']='TCTD'
    else: raw.loc[0,'item_value']=float('inf')
    with pytest.raises(ValueError): normalize_statement(raw,'income_statement',NOW)


def test_future_reporting_years_are_excluded_and_disclosed():
    snapshot=sample_snapshot()
    raw=snapshot.income.copy()
    raw.loc[raw.report_period.eq('2025'),'report_period']='2099'
    snapshot.income=normalize_statement(raw,'income_statement',NOW)
    assert '2099' not in report_years(snapshot)
    assert snapshot.income.attrs['excluded_periods']==['2099']


def test_eps_year_and_source_pe_ttm_are_not_used_to_infer_current_price():
    snapshot=sample_snapshot()
    metrics=year_metrics(snapshot,'2025')
    facts=business_facts(snapshot,metrics)
    assert facts['eps']==5000 and facts['pe_source']==10
    assert facts['pe_basis']=='current_price_trailing_12m'
    assert pe_scenarios(metrics['eps'],[8,12])[0]['Giá theo giả định (đồng/cp)']==40000
    assert 'Không suy giá hiện tại' in business_plain_report(facts)


@pytest.mark.parametrize('eps,multiples',[(None,[10]),(0,[10]),(-5,[10]),(5000,[0]),(5000,[float('inf')])])
def test_invalid_pe_scenarios_do_not_generate_target_prices(eps,multiples):
    with pytest.raises(ValueError): pe_scenarios(eps,multiples)


def test_summary_rejects_wrong_units_and_keeps_negative_pe_uninterpreted():
    snapshot=sample_snapshot()
    snapshot.summary['pe']=-5
    checked=normalize_summary(snapshot.summary,'FPT',{'units':{'pe':'ratio','pb':'ratio'}})
    snapshot.summary=checked
    assert checked.pe.iloc[0]==-5
    report=business_plain_report(business_facts(snapshot,year_metrics(snapshot,'2025')))
    assert 'chưa có chỉ số dương phù hợp' in report
    with pytest.raises(ValueError): normalize_summary(checked,'FPT',{'units':{'pe':'percent','pb':'ratio'}})
