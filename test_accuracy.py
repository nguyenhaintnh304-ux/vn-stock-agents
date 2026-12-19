"""Verify the audit detects a wrong saved amount, rather than simply trusting it."""
import json
import shutil

import verify_accuracy


def test_audit_detects_saved_report_scaling_error(tmp_path,monkeypatch):
    names=[f'business-{s}-2026-12-10.json' for s in ('FPT','MBB')]
    names += [f'cash-flow-{s}-source.json' for s in ('FPT','MBB')]
    names += [f'report-{s}-verified.json' for s in ('FPT','MBB')]
    names += [f'quarterly-{s}-{kind}-source.json' for s in ('FPT','MBB')
              for kind in ('income_statement','balance_sheet','cash_flow')]
    names += ['data-quality-check-2026-12-08.json']
    for name in names:
        shutil.copyfile(verify_accuracy.SOURCES/name,tmp_path/name)
    target=tmp_path/'report-FPT-verified.json'
    report=json.loads(target.read_text(encoding='utf-8'))
    report['financial']['revenue'] *= 1000
    target.write_text(json.dumps(report,ensure_ascii=False),encoding='utf-8')
    monkeypatch.setattr(verify_accuracy,'SOURCES',tmp_path)
    result=verify_accuracy.run_checks()
    failures=[c for c in result['checks'] if c['status']=='FAIL']
    assert result['failed']==1
    assert failures[0]['name']=='FPT/2025/revenue/saved-report'
    assert result['agents']=='not_run'
