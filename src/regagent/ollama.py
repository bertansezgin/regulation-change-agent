"""A local model through Ollama's own API, which also reports speed."""
from __future__ import annotations

import json
import urllib.request


class Local:
    def __init__(self, model: str, think: bool = False, base: str = "http://127.0.0.1:11434", context: int = 12288):
        self.model, self.think, self.base, self.context = model, think, base, context
        self.read = self.wrote = 0
        self.read_s = self.write_s = 0.0
        self.longest = 0

    def __call__(self, messages: list[dict], schema: dict) -> str:
        body = {"model": self.model, "messages": messages, "format": schema, "stream": False, "think": self.think, "keep_alive": "10m",
                "options": {"temperature": 0, "seed": 1, "num_ctx": self.context, "num_predict": 3000 if self.think else 450}}
        req = urllib.request.Request(f"{self.base}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            d = json.loads(r.read())
        self.read += d.get("prompt_eval_count", 0)
        self.read_s += d.get("prompt_eval_duration", 0) / 1e9
        self.wrote += d.get("eval_count", 0)
        self.write_s += d.get("eval_duration", 0) / 1e9
        self.longest = max(self.longest, d.get("prompt_eval_count", 0) + d.get("eval_count", 0))
        return d["message"]["content"]
