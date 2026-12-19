"""One small end-to-end check: FHSC prices -> Python metrics -> two local agents."""
import json
from pathlib import Path
import time

import pandas as pd

from analysis import compare_prices
from market_data import fetch_prices, today_vn


def main():
    end = today_vn()
    start = (pd.Timestamp(end) - pd.DateOffset(months=6)).date()
    items = [fetch_prices(symbol, start, end) for symbol in ("FPT", "HPG")]
    metrics, _ = compare_prices({item.symbol: item.frame for item in items})
    records = json.loads(metrics.round(4).to_json(orient="records"))
    print("LIVE_DATA:", json.dumps({item.symbol: len(item.frame) for item in items}), flush=True)
    print("METRICS:", json.dumps(records, ensure_ascii=False), flush=True)
    print("PRICE_BASIS: Chua xac nhan dieu chinh co tuc/chia tach; khong phai total return.", flush=True)
    from agents import build_crew
    began = time.monotonic()
    result = build_crew(records, "So sánh FPT và HPG trong kỳ đã chọn về thay đổi giá và biến động.").kickoff()
    if json.loads(result.tasks_output[0].raw) != records:
        raise RuntimeError("Tool handoff mismatch")
    output = {"data_kind": "live_fhsc", "source": "FHSC / Finhay", "metrics": records,
              "price_basis": items[0].price_basis, "report": result.raw,
              "elapsed_agent_seconds": round(time.monotonic() - began, 1)}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/live-smoke.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print("LIVE_TOOL_HANDOFF: PASS", flush=True)
    print("REPORT:", result.raw, flush=True)
    print("AGENT_SECONDS:", output["elapsed_agent_seconds"], flush=True)


if __name__ == "__main__":
    main()
