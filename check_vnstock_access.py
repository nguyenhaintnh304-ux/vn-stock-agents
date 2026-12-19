"""Check account and one configured read-only price route; never print secrets."""
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


def main():
    from vnstock import Market, account, sources

    try:
        status = account.status()
        print("ACCOUNT:", json.dumps(
            {name: status.get(name) for name in ("authenticated", "tier", "expires_at")},
            ensure_ascii=False, default=str), flush=True)
    except Exception as exc:
        print("ACCOUNT_ERROR:", type(exc).__name__, getattr(exc, "code", "UNKNOWN"), flush=True)
        return 1
    if not status.get("authenticated"):
        print("NOT_LOGGED_IN: Chua nhan dien dang nhap trong moi truong nay.", flush=True)
        return 1
    try:
        config_path = Path(os.getenv("VNSTOCK_SOURCES") or sources.default_path())
        if config_path.is_file():
            sources.load(config_path)
        selection = sources.which("market.equity.ohlcv")
        chosen = selection.get("sources", [])
        print("CONFIGURED_PRICE_SOURCES:", json.dumps(chosen), flush=True)
        if not chosen:
            print("SOURCE_NOT_CONFIGURED: Can chon nguon gia truoc khi lay du lieu.", flush=True)
            print("SUPPORTED_PRICE_SOURCES:", json.dumps(selection.get("readers", [])), flush=True)
            return 2
        import vnstock_oapi as oapi
        provider = chosen[0]
        local_status = oapi.source(provider).status()  # Local metadata only, no network.
        has_key = isinstance(local_status.get("keys"), dict) and bool(local_status["keys"])
        print(provider.upper() + "_KEY_PRESENT:", has_key, flush=True)
        if not has_key:
            print("SOURCE_SETUP_REQUIRED: Tu nhap key nguon bang vnstock keys set " + provider, flush=True)
            return 2
        if local_status.get("auth") == "otp_token":
            active = local_status.get("session") == "còn hạn"
            print(provider.upper() + "_SESSION_ACTIVE:", active, flush=True)
            if not active:
                print("SOURCE_AUTH_REQUIRED: Tu mo phien bang vnstock auth " + provider, flush=True)
                return 2
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
        start = today - timedelta(days=14)
        frame = Market().equity("FPT").ohlcv(start=start.isoformat(), end=today.isoformat(), interval="1D")
        print("PRICE_CHECK:", json.dumps({"symbol": "FPT", "rows": len(frame),
                                          "columns": list(frame.columns),
                                          "source": frame.attrs.get("source")},
                                         ensure_ascii=False, default=str), flush=True)
        if frame.empty:
            print("EMPTY_DATA: Khong co du lieu de xac nhan ket noi.", flush=True)
            return 3
        print("PRICE_ACCESS: PASS", flush=True)
        return 0
    except Exception as exc:
        print("PRICE_ERROR:", type(exc).__name__, getattr(exc, "code", "UNKNOWN"), flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
