import ast
import json
import subprocess
import sys
from types import SimpleNamespace

import pandas as pd
import pytest

from charts import export_python, price_volume_chart
import server


def test_exported_script_recreates_ohlcv_html(tmp_path):
    frame = pd.DataFrame({'date': pd.date_range('2026-01-01', periods=3),
                          'open': [10, 11, 12], 'high': [12, 13, 14],
                          'low': [9, 10, 11], 'close': [11, 12, 13], 'volume': [100, 200, 300]})
    chart = price_volume_chart(frame, 'MBB')
    assert list(chart.data[0].high) == [12, 13, 14]
    assert list(chart.data[1].y) == [100, 200, 300]
    code = export_python({'MBB': frame})
    ast.parse(code)
    script = tmp_path / 'stock_analysis.py'
    script.write_text(code, encoding='utf-8')
    subprocess.run([sys.executable, str(script)], check=True, timeout=30)
    assert (tmp_path / 'MBB-ohlcv.html').stat().st_size > 1000


def test_mcp_only_accepts_known_snapshot_ids():
    with pytest.raises(ValueError):
        server.save_code('../escape')
    with pytest.raises(ValueError):
        server.run_code_and_show_plot("print('arbitrary code')")
