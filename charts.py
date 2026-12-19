"""Audited chart/code templates; no arbitrary model-generated code execution."""
import io
import json

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def price_volume_chart(frame: pd.DataFrame, symbol: str):
    known = frame.attrs.get('price_unit') == 'thousand_vnd'
    multiplier = 1000 if known else 1
    price_unit = 'Đồng/cổ phiếu' if known else 'Giá nguồn (chưa xác minh đơn vị)'
    volume_unit = 'Cổ phiếu' if frame.attrs.get('volume_unit') == 'shares' else 'KL nguồn (chưa xác minh đơn vị)'
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True,
                          vertical_spacing=.08, row_heights=[.7, .3])
    figure.add_trace(go.Candlestick(x=frame.date, open=frame.open * multiplier, high=frame.high * multiplier,
                                   low=frame.low * multiplier, close=frame.close * multiplier, name=symbol), row=1, col=1)
    figure.add_trace(go.Bar(x=frame.date, y=frame.volume, name='Khối lượng nguồn'), row=2, col=1)
    figure.update_layout(title=f'{symbol} · Giá và khối lượng (kiểm tra cơ sở điều chỉnh trong bảng nguồn)', height=560,
                         xaxis_rangeslider_visible=False, showlegend=False)
    figure.update_yaxes(title_text=price_unit, row=1, col=1)
    figure.update_yaxes(title_text=volume_unit, row=2, col=1)
    return figure


def export_python(frames: dict[str, pd.DataFrame]) -> str:
    """Return a standalone reproducible script containing public market data only."""
    payload = {symbol: frame.assign(date=frame.date.astype(str)).to_csv(index=False)
               for symbol, frame in frames.items()}
    units = {symbol: frame.attrs.get('price_unit', 'unknown') for symbol, frame in frames.items()}
    return '''"""OHLCV snapshot from FHSC. Historical adjustment basis requires verification.
Raw CSV prices: see UNITS; chart converts thousand_vnd to VND once. No API keys needed.
Requires pandas and plotly. Run: python stock_analysis.py
Writes one HTML chart per symbol next to this script.
"""
import io
import json
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

DATA = json.loads(''' + repr(json.dumps(payload, ensure_ascii=False)) + ''')
UNITS = json.loads(''' + repr(json.dumps(units)) + ''')
for symbol, csv_text in DATA.items():
    frame = pd.read_csv(io.StringIO(csv_text), parse_dates=['date'])
    known = UNITS[symbol] == 'thousand_vnd'
    if known:
        frame[['open', 'high', 'low', 'close']] *= 1000
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True)
    figure.add_trace(go.Candlestick(x=frame.date, open=frame.open, high=frame.high,
                                   low=frame.low, close=frame.close, name=symbol), row=1, col=1)
    figure.add_trace(go.Bar(x=frame.date, y=frame.volume, name='Volume'), row=2, col=1)
    figure.update_layout(title=symbol + (' - VND/share' if known else ' - unknown source units'),
                         xaxis_rangeslider_visible=False)
    figure.write_html(Path(__file__).with_name(symbol + '-ohlcv.html'), include_plotlyjs=True)
'''
