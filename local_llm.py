"""A small CrewAI adapter for Ollama's native local API.

Use CrewAI's text tool protocol so a small local model does not need the
OpenAI-compatible endpoint's native function-calling conversion.
"""
from typing import Any

import requests
from crewai import BaseLLM


class LocalOllamaLLM(BaseLLM):
    provider: str = "ollama"

    def supports_function_calling(self) -> bool:
        return False

    def call(self, messages, tools=None, callbacks=None, available_functions=None,
             from_task=None, from_agent=None, response_model=None) -> str:
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        options: dict[str, Any] = {
            "temperature": 0,
            "num_ctx": self.context_window_size or 4096,
            "num_predict": self.max_tokens or 700,
        }
        if self.stop_sequences:
            options["stop"] = self.stop_sequences
        response = requests.post(
            "http://127.0.0.1:11434/api/chat",
            json={"model": self.model, "messages": messages, "stream": False,
                  "think": False, "keep_alive": "5m", "options": options},
            timeout=(5, 240),
        )
        response.raise_for_status()
        body = response.json()
        content = body.get("message", {}).get("content", "").strip()
        if not content:
            raise RuntimeError("Ollama tra noi dung rong; chua the viet bao cao.")
        return content
