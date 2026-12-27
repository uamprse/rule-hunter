"""Чтение сохранённых ответов и запросы к Codex CLI в режиме --online."""

import json
import subprocess
import tempfile
import time
from hashlib import sha256
from pathlib import Path

MODEL = "gpt-6.3-astra"
CACHE = Path(__file__).parent / "responses"


class Model:
    def __init__(self, online=False):
        self.online = online
        self.calls = []

    def __call__(self, prompt):
        prompt = (
            "Use only this message. No tools, no files, no web, no commentary. "
            "Output a single valid JSON object without markdown.\n" + prompt
        )
        key = sha256((MODEL + prompt).encode()).hexdigest()[:20]
        path = CACHE / (key + ".json")
        cached = path.exists()
        if cached:
            data = json.loads(path.read_text())
        else:
            if not self.online:
                raise RuntimeError(f"Нет записи {key}. Для нового запроса добавьте --online.")
            print(f"  Запрос {key}…", flush=True)
            data = query(prompt)
            CACHE.mkdir(exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        self.calls.append(
            {"id": key, "cached": cached, "seconds": data["seconds"], "usage": data["usage"]}
        )
        return data["answer"]


def query(prompt):
    command = [
        "codex",
        "exec",
        "--ephemeral",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--web-search",
        "disabled",
        "--no-read-memories",
        "--no-subagents",
        "--effort",
        "low",
        "-m",
        MODEL,
        "--json",
        "-",
    ]
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as folder:
        result = subprocess.run(
            command,
            input=prompt,
            text=True,
            cwd=folder,
            capture_output=True,
            timeout=160,
            check=True,
        )
    text = ""
    usage = {}
    for line in result.stdout.splitlines():
        event = json.loads(line)
        if event["type"] == "item.completed":
            item = event["item"]
            if item["type"] == "agent_message":
                text = item["text"]
            elif item["type"] not in ("reasoning", "plan"):
                raise RuntimeError("Ответ с вызовом инструментов не принимается")
        if event["type"] == "turn.completed":
            usage = event.get("usage", {})
    answer = json.loads(text.removeprefix("```json").strip().removesuffix("```"))
    return {
        "model": MODEL,
        "prompt": prompt,
        "answer": answer,
        "usage": usage,
        "seconds": round(time.monotonic() - start, 3),
    }
