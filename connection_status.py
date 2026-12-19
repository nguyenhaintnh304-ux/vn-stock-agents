"""Read-only local readiness checks. Never return credentials or provider exception text."""
import os

import requests


def local_ai_status() -> dict:
    model = os.getenv('OLLAMA_MODEL', 'qwen3:1.7b')
    try:
        response = requests.get('http://127.0.0.1:11434/api/tags', timeout=1.5)
        response.raise_for_status()
        models = response.json().get('models', [])
        ready = any(item.get('name') == model for item in models if isinstance(item, dict))
        return {'ready':ready, 'message':'Sẵn sàng tạo báo cáo' if ready else 'Thiếu model AI trên máy'}
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        return {'ready':False, 'message':'Phần AI chưa khởi động'}


def source_key_status() -> bool:
    try:
        import vnstock_oapi as oapi
        keys = oapi.source('fhsc').status().get('keys')
        return isinstance(keys, dict) and bool(keys)
    except Exception:
        return False
