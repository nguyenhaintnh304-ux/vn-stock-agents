"""Reproducible checks against saved public source rows, without credentials or holdings.

Default: offline. --with-agents additionally calls the already installed local Ollama.
This checks transformations against one provider, not independently audited filings.
"""
import argparse
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import statistics
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd

from analysis import compare_prices
from answers import answer_question
from business import BusinessSnapshot, normalize_statement, year_metrics, year_growth
from cash_flow import cash_flow_metrics
from portfolio import validate_holding, valuation
from quarterly import QuarterlySnapshot, quarter_metrics

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / 'reports'


def source_value(payload, period, code, unit='dong'):
    """Independent lookup on original JSON, before app normalization/scaling."""
    rows = [r for r in payload['rows'] if r['report_period'] == period and r['item_id'] == code]
    if len(rows) != 1 or rows[0]['item_unit'] != unit:
        raise ValueError('Missing/duplicate source row or unexpected unit')
    value = rows[0]['item_value']
    return None if value is None else Decimal(str(value))


def run_checks(with_agents=False):
    checks, files = [], {}

    def read(name):
        content = (SOURCES / name).read_bytes()
        files[name] = hashlib.sha256(content).hexdigest()
        return json.loads(content)

    def check(name, actual, expected, evidence):
        if expected is None or isinstance(expected, (bool, str)):
            passed = actual == expected
        else:
            passed = actual is not None and math.isclose(float(actual), float(expected), rel_tol=1e-10, abs_tol=1e-6)
        checks.append(dict(name=name, status='PASS' if passed else 'FAIL',
                           actual=actual, expected=expected, evidence=evidence))

    def frame(payload, kind, period='year'):
        result = pd.DataFrame(payload['rows'])
        result.attrs.update(payload['metadata'])
        return normalize_statement(result, kind, period=period)

    cash_codes = {
        'operating':'CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES',
        'investing':'CF_NET_CASH_FLOWS_FROM_INVESTING_ACTIVITIES',
        'financing':'CF_NET_CASH_FLOWS_FROM_FINANCING_ACTIVITIES',
        'net':'CF_NET_CASH_FLOWS_DURING_THE_PERIOD',
        'opening':'CF_CASH_AND_CASH_EQUIVALENTS_AT_BEGINNING_OF_PERIOD',
        'fx':'CF_EFFECT_OF_FOREIGN_EXCHANGE_DIFFERENCES',
        'closing':'CF_CASH_AND_CASH_EQUIVALENTS_AT_END_OF_PERIOD',
    }
    for symbol in ('FPT', 'MBB'):
        name = f'business-{symbol}-2026-12-10.json'
        original = read(name)
        cash_name = f'cash-flow-{symbol}-source.json'
        cash = read(cash_name)
        saved_name = f'report-{symbol}-verified.json'
        saved = read(saved_name)
        revenue = 'IS_TOTAL_OPERATING_INCOME' if symbol == 'MBB' else 'IS_NET_REVENUE'
        codes = {'revenue':('income', revenue), 'profit':('income','IS_NET_PROFIT_AFTER_TAX'),
                 'assets':('balance','BS_TOTAL_ASSETS'), 'liabilities':('balance','BS_TOTAL_LIABILITIES'),
                 'equity':('balance','BS_EQUITY')}
        snapshot = BusinessSnapshot(symbol, original['facts']['fetched_at'])
        snapshot.income = frame(original['statements']['income'], 'income_statement')
        snapshot.balance = frame(original['statements']['balance'], 'balance_sheet')
        snapshot.cash_flow = frame(cash, 'cash_flow')
        for year in ('2024', '2025'):
            m = year_metrics(snapshot, year)
            raw = {key:source_value(original['statements'][part], year, code) for key,(part,code) in codes.items()}
            for key, value in raw.items():
                check(f'{symbol}/{year}/{key}/source-to-app', m[key], value, name)
                if saved['financial']['year'] == year:
                    check(f'{symbol}/{year}/{key}/saved-report', saved['financial'][key], value, saved_name+' + '+name)
            residual = abs(raw['assets'] - raw['liabilities'] - raw['equity'])
            check(f'{symbol}/{year}/balance-equation', residual <= max(Decimal(1),abs(raw['assets'])*Decimal('0.000001')), True, name)
            cm = cash_flow_metrics(snapshot, year)
            raw_cash = {key:source_value(cash, year, code) for key,code in cash_codes.items()}
            for key,value in raw_cash.items():
                check(f'{symbol}/{year}/cash/{key}', cm[key], value, cash_name)
            for keys,total in [(('operating','investing','financing'),'net'), (('opening','net','fx'),'closing')]:
                tolerance = max(Decimal(1),max(abs(v) for v in raw_cash.values())*Decimal('0.000001'))
                check(f'{symbol}/{year}/cash-equation/{total}', abs(sum(raw_cash[k] for k in keys)-raw_cash[total])<=tolerance, True, cash_name)
            if symbol == 'MBB':
                check(f'{symbol}/{year}/bank-no-generic-cash-profit-ratio', cm['operating_profit_ratio'], None, 'cash_flow.py + '+cash_name)
        for key in ('revenue','profit'):
            part, code = codes[key]
            current = source_value(original['statements'][part], '2025', code)
            previous = source_value(original['statements'][part], '2024', code)
            expected = (current / previous - 1) * 100
            actual = year_growth(float(current),float(previous))[0]
            check(f'{symbol}/2025/{key}/growth', actual, expected, name)
            check(f'{symbol}/2025/{key}/saved-growth', saved['financial'][key+'_growth_pct'], expected, saved_name+' + '+name)
        q = QuarterlySnapshot(symbol, '')
        quarter_sources = {}
        for part,kind in [('income','income_statement'), ('balance','balance_sheet'), ('cash_flow','cash_flow')]:
            payload = read(f'quarterly-{symbol}-{kind}-source.json')
            quarter_sources[part] = payload
            setattr(q,part,frame(payload,kind,'quarter'))
        qm = quarter_metrics(q,'2026-Q3')
        for key,(part,code) in codes.items():
            check(f'{symbol}/Q3/{key}/source-to-app', qm[key],
                  source_value(quarter_sources[part],'2026-Q3',code), f'quarterly-{symbol}-{part}-source.json')
        for key,code in cash_codes.items():
            check(f'{symbol}/Q3/cash/{key}/source-to-app', qm['cash'][key],
                  source_value(quarter_sources['cash_flow'],'2026-Q3',code), f'quarterly-{symbol}-cash_flow-source.json')
        for key in ('income_basis','cash_basis'):
            check(f'{symbol}/Q3/{key}/unconfirmed', qm[key], 'unknown', 'quarterly-'+symbol+'-*-source.json')
        check(f'{symbol}/Q3/no-growth-from-unknown-basis', qm['profit_growth_pct'], None, 'quarterly.py')

    evidence = read('data-quality-check-2026-12-08.json')
    bar, quote = evidence['ohlcv_last'][0], evidence['quote'][0]
    check('MBB/2026-12-08/same-provider-close', bar['close'], quote['close'], 'data-quality-check-2026-12-08.json')
    check('MBB/price-unit-contract', evidence['metadata']['price_unit'], 'thousand_vnd', 'data-quality-check-2026-12-08.json')
    expected_label = f"{Decimal(str(bar['close']))*1000:,.0f}".replace(',','.')+' đồng/cổ phiếu'
    check('MBB/price-unit-display', evidence['quality'][0]['Giá đóng cửa dòng cuối'], expected_label, 'data-quality-check-2026-12-08.json')

    # Clearly synthetic prices: independent stdlib formulas, not a market-data assertion.
    fixture = pd.DataFrame({'date':pd.to_datetime(['2025-01-01','2025-01-02','2025-01-03']),
                            'close':[100.,120.,90.], 'high':[105.,125.,95.], 'low':[95.,110.,85.]})
    fixture.attrs['price_unit']='thousand_vnd'
    metrics,_ = compare_prices({'TEST':fixture})
    row = metrics.iloc[0]
    check('synthetic/price-return', row.price_return_pct, -10, 'verify_accuracy.py synthetic fixture')
    check('synthetic/max-drawdown', row.max_drawdown_pct, -25, 'verify_accuracy.py synthetic fixture')
    check('synthetic/daily-volatility', row.daily_volatility_pct, statistics.stdev([.2,-.25])*100, 'verify_accuracy.py synthetic fixture')
    # The question is scoped to loaded TEST data; select known code through data rather than regex length.
    answer = answer_question({'TEST':SimpleNamespace(frame=fixture)}, [], 'Giá cao nhất TEST?')
    check('synthetic/high-not-close', '125.000 đồng/cổ phiếu' in answer.text and '2025-01-02' in answer.text, True, 'answers.py + synthetic fixture')
    holding = validate_holding('FPT', '20000', 100)
    stamp = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat()
    price = {'symbol':'FPT','price_vnd':'22000','source':'FHSC / Finhay','unit':'vnd_per_share',
             'observed_at':stamp,'fetched_at':stamp}
    pnl = valuation([holding],{'FPT':price})
    check('synthetic/holding-pnl-vnd', pnl['total_pnl_vnd'], Decimal(200000), 'portfolio.py + synthetic fixture; no personal DB')
    check('synthetic/holding-pnl-pct', pnl['total_pnl_pct'], Decimal(10), 'portfolio.py + synthetic fixture; excludes fees/taxes/dividends')

    if with_agents:
        from agents import build_crew
        from stock_report import agent_facts,report_text
        saved = read('report-FPT-verified.json')
        facts, text = [agent_facts(saved)], report_text(saved)
        result = build_crew(facts,'Đọc đúng báo cáo FPT đã lưu, giữ nguyên ngày và giới hạn dữ liệu.',text).kickoff()
        check('local-agents/exact-metrics-handoff', json.loads(result.tasks_output[0].raw)==facts, True, 'report-FPT-verified.json + agents.py')
        check('local-agents/exact-final-answer', result.raw.strip()==text.strip(), True, 'report-FPT-verified.json + agents.py')
    return dict(checked_at=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(),
                scope='Saved public FHSC snapshots + synthetic calculation cases. No independent exchange/filing audit.',
                agents='tested_local' if with_agents else 'not_run', source_sha256=files, checks=checks,
                passed=sum(c['status']=='PASS' for c in checks), failed=sum(c['status']=='FAIL' for c in checks),
                limitations=['No fresh provider/API calls or personal holdings read.',
                             'Saved full OHLCV series unavailable: real historical return/drawdown not independently recomputed.',
                             'Quarterly flow basis remains unconfirmed; no quarterly growth assertion.',
                             'Not proof of financial-statement accuracy or investment suitability.'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-agents',action='store_true')
    args=parser.parse_args()
    result=run_checks(args.with_agents)
    target=SOURCES/('accuracy-local-agents-2026-12-13.json' if args.with_agents else 'accuracy-check-2026-12-13.json')
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str,allow_nan=False),encoding='utf-8')
    print(f"ACCURACY: {result['passed']} PASS, {result['failed']} FAIL; agents={result['agents']}",flush=True)
    print(target,flush=True)
    raise SystemExit(1 if result['failed'] else 0)


if __name__=='__main__':main()
