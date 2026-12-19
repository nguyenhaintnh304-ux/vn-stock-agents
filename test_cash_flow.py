"""Synthetic accounting cases, not market/company claims."""
import json

import pytest

from business import business_facts, business_plain_report, report_years, year_metrics
from cash_flow import ITEMS, cash_flow_metrics, cash_flow_observations, reconciles
from test_business import frame, sample_snapshot


def sample_cash_snapshot(kind='regular', operating=15e9, investing=-8e9, financing=-2e9):
    snapshot=sample_snapshot('MBB' if kind=='bank' else 'FPT',kind)
    rows=[]
    for year in (2023,2024,2025):
        net=operating+investing+financing
        values=dict(operating=operating,investing=investing,financing=financing,net=net,
                    opening=10e9,fx=-1e9,closing=10e9+net-1e9)
        rows.extend((year,ITEMS[k],v,'dong') for k,v in values.items())
    snapshot.cash_flow=frame('cash_flow',rows,kind)
    return snapshot


def change(snapshot,key,value,year='2025'):
    f=snapshot.cash_flow
    f.loc[f.report_period.eq(year)&f.item_id.eq(ITEMS[key]),'item_value']=value


def test_cash_flow_sign_units_and_fx_reconcile():
    m=cash_flow_metrics(sample_cash_snapshot(),'2025')
    assert m['operating']==15e9 and m['investing']==-8e9 and m['financing']==-2e9
    assert m['net']==5e9 and m['fx']==-1e9 and m['closing']==14e9
    assert m['flow_reconciles'] is True and m['cash_reconciles'] is True
    assert m['operating_profit_ratio']==pytest.approx(1.25)
    assert not m['issues']


@pytest.mark.parametrize('key',['operating','investing','financing','net','opening','fx','closing'])
def test_missing_fields_not_zero_or_invented(key):
    s=sample_cash_snapshot()
    change(s,key,float('nan'))
    m=cash_flow_metrics(s,'2025')
    assert m[key] is None
    assert m['cash_reconciles'] is None if key in ('net','opening','fx','closing') else m['flow_reconciles'] is None
    json.dumps(m,allow_nan=False)


def test_missing_year_not_filled_with_previous_report():
    s=sample_cash_snapshot()
    s.cash_flow=s.cash_flow.loc[s.cash_flow.report_period.ne('2025')].copy()
    m=cash_flow_metrics(s,'2025')
    assert all(m[k] is None for k in ITEMS)
    assert m['operating_profit_ratio'] is None


@pytest.mark.parametrize('field',['net','closing'])
def test_failed_equations_block_ratio_and_observations(field):
    s=sample_cash_snapshot()
    change(s,field,999e9)
    m=cash_flow_metrics(s,'2025')
    assert m['issues'] and m['operating_profit_ratio'] is None
    assert 'chưa suy luận' in ' '.join(cash_flow_observations(m))


def test_positive_profit_negative_operating_cash_and_consecutive_years():
    s=sample_cash_snapshot(operating=-2e9)
    m=cash_flow_metrics(s,'2025')
    text=' '.join(cash_flow_observations(m))
    assert m['operating_profit_ratio']==pytest.approx(-1/6)
    assert m['negative_operating_years']==['2025','2024','2023']
    assert 'báo lãi nhưng' in text and 'chưa xác định nguyên nhân' in text
    s.cash_flow=s.cash_flow.loc[s.cash_flow.report_period.ne('2024')].copy()
    assert cash_flow_metrics(s,'2025')['negative_operating_years']==['2025']


@pytest.mark.parametrize('profit',[0,-5e9])
def test_nonpositive_profit_has_no_conversion_ratio(profit):
    s=sample_cash_snapshot()
    s.income.loc[s.income.report_period.eq('2025')&s.income.item_id.eq('IS_NET_PROFIT_AFTER_TAX'),'item_value']=profit
    m=cash_flow_metrics(s,'2025')
    assert m['operating_profit_ratio'] is None
    assert 'không tính tiền kinh doanh/lợi nhuận' in ' '.join(cash_flow_observations(m))


def test_bank_no_generic_profit_ratio_or_negative_flow_alarm():
    s=sample_cash_snapshot('bank',operating=-2e9)
    m=cash_flow_metrics(s,'2025')
    assert m['company_type']=='bank' and m['operating_profit_ratio'] is None
    assert m['negative_operating_years']==[]
    assert 'không dùng tỷ lệ' in ' '.join(cash_flow_observations(m)).lower()


def test_scope_conflict_stops_cross_statement_comparison():
    s=sample_cash_snapshot()
    s.income.attrs['scope']='consolidated'
    s.cash_flow.attrs['scope']='separate'
    m=cash_flow_metrics(s,'2025')
    assert m['scope_conflict'] and not m['profit_comparable'] and m['operating_profit_ratio'] is None


def test_identity_failures_are_period_specific_and_income_failure_blocks_ratio():
    s=sample_cash_snapshot()
    s.cash_flow.attrs['identities']['failed']=[{'period':'2007','identity':'cash'}]
    assert not cash_flow_metrics(s,'2025')['issues']
    s.income.attrs['identities']['failed']=[{'period':'2025','identity':'profit'}]
    assert cash_flow_metrics(s,'2025')['operating_profit_ratio'] is None
    s.cash_flow.attrs['identities']['failed']=[{'period':'2025','identity':'cash'}]
    assert cash_flow_metrics(s,'2025')['issues']


def test_cash_only_years_can_be_selected_and_mismatched_templates_rejected():
    s=sample_cash_snapshot()
    assert '2023' in report_years(s)
    assert year_metrics(s,'2023')['profit'] is None
    s.cash_flow.attrs['company_type']='bank'
    with pytest.raises(ValueError): cash_flow_metrics(s,'2025')
    with pytest.raises(ValueError): year_metrics(s,'2025')


def test_report_contains_cash_facts_without_private_portfolio_or_fcf_estimates():
    s=sample_cash_snapshot()
    s.private_holdings={'cost':1234567,'quantity':1000}
    facts=business_facts(s,year_metrics(s,'2025'))
    encoded=json.dumps(facts,ensure_ascii=False,allow_nan=False)
    assert '1234567' not in encoded and 'quantity' not in encoded
    assert facts['cash_flow']['operating']==15e9
    text=business_plain_report(facts)
    assert 'Dòng tiền năm 2025' in text and 'Chưa tách CAPEX' in text
    assert 'mục tiêu' not in text


def test_no_cash_frame_still_serializable_and_tolerance_bounded():
    m=cash_flow_metrics(sample_snapshot(),'2025')
    assert all(m[k] is None for k in ITEMS)
    assert m['operating_profit_ratio'] is None
    assert reconciles([100e9,-50e9],50e9+1) is True
    assert reconciles([100e9,-50e9],51e9) is False
    json.dumps(m,allow_nan=False)
