"""Optional stdio MCP bridge. Only validated FHSC requests and audited templates."""
import json
from pathlib import Path
from uuid import uuid4

from mcp.server.fastmcp import FastMCP

from analysis import compare_prices
from answers import answer_question, comparison_answer
from charts import export_python, price_volume_chart
from market_data import fetch_prices, today_vn
from queries import parse_query

mcp = FastMCP('vn-stock-analyst')
_snapshots = {}
REPORTS = Path(__file__).resolve().parent / 'reports'


@mcp.tool()
def analyze_stock(query: str) -> dict:
    """Fetch Vietnamese stocks and compute a bounded analysis. Example:
    'So sánh MBB, BID trong 3 tháng gần nhất'. Uses existing FHSC keyring credentials.
    Returns a snapshot id for save_code/run_code_and_show_plot. No trading or account reads.
    """
    try:
        plan = parse_query(query, today_vn())
        items = {s: fetch_prices(s, plan.start, plan.end) for s in plan.symbols}
        metrics, _ = compare_prices({s: item.frame for s, item in items.items()})
        records = json.loads(metrics.round(4).to_json(orient='records'))
        if plan.action in ('high', 'low'):
            question = ('Giá cao nhất ' if plan.action == 'high' else 'Giá thấp nhất ') + ', '.join(plan.symbols)
            if plan.closing_only:
                question = question.replace('Giá ', 'Giá đóng cửa ')
            answer = answer_question(items, records, question).text
        elif plan.action == 'volume':
            answer = answer_question(items, records, 'Khối lượng ' + ', '.join(plan.symbols)).text
        else:
            answer = comparison_answer(records)
        analysis_id = uuid4().hex
        _snapshots[analysis_id] = items
        return {'analysis_id': analysis_id, 'plan': plan.model_dump(mode='json'), 'metrics': records,
                'answer': answer, 'source': 'FHSC / Finhay',
                'price_unit': 'thousand_vnd (CSV/source); Vietnamese answers convert to VND/share',
                'volume_unit': 'shares',
                'price_basis': {s: item.price_basis for s, item in items.items()},
                'metadata': {s: item.audit for s, item in items.items()},
                'limitations': 'Nến ngày, không phải giá trực tiếp. Chưa đối chiếu lịch giao dịch và hệ số điều chỉnh độc lập.'}
    except Exception as exc:
        # Never send provider error strings, headers or credentials to the MCP host.
        return {'error': str(exc) if isinstance(exc, ValueError) else
                'Không đọc được dữ liệu; kiểm tra kết nối/key/quyền nguồn trên máy.'}


def snapshot(analysis_id: str):
    if analysis_id not in _snapshots:
        raise ValueError('Không tìm thấy analysis_id trong phiên server này. Gọi analyze_stock trước.')
    return _snapshots[analysis_id]


@mcp.tool()
def save_code(analysis_id: str) -> str:
    """Save a fixed Python chart template embedding the public snapshot; accepts no arbitrary code."""
    items = snapshot(analysis_id)
    directory = REPORTS / analysis_id
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / 'stock_analysis.py'
    target.write_text(export_python({s: item.frame for s, item in items.items()}), encoding='utf-8')
    return str(target)


@mcp.tool()
def run_code_and_show_plot(analysis_id: str) -> list[str]:
    """Render audited chart templates to local HTML. Never exec user/model supplied Python."""
    items = snapshot(analysis_id)
    directory = REPORTS / analysis_id
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for symbol, item in items.items():
        path = directory / f'{symbol}-ohlcv.html'
        price_volume_chart(item.frame, symbol).write_html(path, include_plotlyjs=True)
        paths.append(str(path))
    return paths


if __name__ == '__main__':
    mcp.run(transport='stdio')
