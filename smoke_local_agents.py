"""Integration check with synthetic TEST data, never real market data or API keys."""
import json
import time

from agents import build_crew
from explanations import plain_report


def main():
    metrics = [{
        "symbol": "TEST",
        "start": "2025-01-01",
        "end": "2025-01-03",
        "sessions": 3,
        "price_return_pct": -10.0,
        "daily_volatility_pct": 31.8198,
        "max_drawdown_pct": -25.0,
    }]
    print("LOCAL INTEGRATION TEST — SYNTHETIC DATA, NOT MARKET DATA", flush=True)
    started = time.monotonic()
    crew = build_crew(metrics, "Giai thich ngan gon du lieu gia lap TEST. Khong khuyen nghi dau tu.")
    result = crew.kickoff()
    # result_as_answer must return the real tool payload. Do not accept invented JSON.
    first_output = result.tasks_output[0].raw
    try:
        received = json.loads(first_output)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Agent 1 khong tra ket qua JSON tu tool; can kiem tra tool calling.") from exc
    if received != metrics:
        raise RuntimeError("Ket qua agent 1 khac du lieu tool: " + json.dumps(received, ensure_ascii=False))
    if result.raw.strip() != plain_report(metrics).strip():
        raise RuntimeError("Agent 2 khong tra dung ban giai thich da kiem chung.")
    print("TOOL_HANDOFF: PASS", flush=True)
    print("REPORT:", result.raw, flush=True)
    print(f"ELAPSED_SECONDS: {time.monotonic() - started:.1f}", flush=True)


if __name__ == "__main__":
    main()
