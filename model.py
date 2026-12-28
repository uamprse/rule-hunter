"""Кеш ответов для демо, OpenAI API и исходного эксперимента с Codex CLI."""

import json
import os
import subprocess
import tempfile
import time
from hashlib import sha256
from pathlib import Path

MODEL = "gpt-6.3-astra"
DEFAULT_API_MODEL = "gpt-5.4-mini"
CACHE = Path(__file__).parent / "responses"
STAGES = {
    "objects": "Гипотезы для объектов",
    "templates": "Общие правила",
    "plan": "План игрока",
}


class Model:
    def __init__(self, online=False, *, api_model=None, progress=None):
        self.online = online
        self.api_model = api_model
        self.progress = progress
        self.calls = []

    def __call__(self, prompt, *, kind="objects"):
        prompt = (
            "Use only this message. No tools, no files, no web, no commentary. "
            "Output a single valid JSON object without markdown.\n" + prompt
        )
        # У записей исходного эксперимента ключ строился без префикса.
        source = f"openai:{self.api_model}" if self.api_model else MODEL
        key = sha256((source + prompt).encode()).hexdigest()[:20]
        path = CACHE / (key + ".json")
        cached = path.exists()
        if self.progress:
            stage = "Уточнение гипотез" if kind == "objects" and self.calls else STAGES[kind]
            self.progress(stage, cached)
        if cached:
            data = json.loads(path.read_text())
        else:
            if self.api_model:
                data = query_openai(prompt, self.api_model, kind)
            elif self.online:
                print(f"  Запрос {key}…", flush=True)
                data = query(prompt)
            else:
                raise RuntimeError(f"Нет записи {key}. Для нового запроса добавьте --online.")
            CACHE.mkdir(exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        self.calls.append(
            {"id": key, "cached": cached, "seconds": data["seconds"], "usage": data["usage"]}
        )
        return data["answer"]


def valid_answer(answer, kind):
    def strings(values):
        return isinstance(values, list) and all(isinstance(v, str) for v in values)

    if not isinstance(answer, dict):
        return False
    value = answer.get(kind)
    if kind == "plan":
        return strings(value)
    if kind == "objects":
        return isinstance(value, dict) and bool(value) and all(strings(v) for v in value.values())
    return isinstance(value, list) and all(
        isinstance(t, dict)
        and isinstance(t.get("rule"), str)
        and strings(t.get("sources"))
        and isinstance(t.get("objects"), dict)
        and all(isinstance(expr, str) for expr in t["objects"].values())
        for t in value
    )


def query_openai(prompt, model, kind):
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Ответа нет в кеше. Задайте OPENAI_API_KEY и перезапустите демо.")
    from openai import APIConnectionError, APIStatusError, OpenAI

    start = time.monotonic()
    try:
        with OpenAI(timeout=90, max_retries=0) as client:
            response = client.responses.create(
                model=model, input=prompt, text={"format": {"type": "json_object"}}, store=False
            )
    except APIStatusError as error:
        message = {
            401: "Проверьте OPENAI_API_KEY.",
            403: "Нет доступа к модели.",
            404: "Проверьте название модели.",
            429: "Проверьте квоту и лимит запросов.",
        }.get(error.status_code, "Повторите попытку позже.")
        raise RuntimeError(f"OpenAI API ({error.status_code}). {message}") from None
    except APIConnectionError:
        raise RuntimeError("Нет ответа от OpenAI API. Проверьте подключение.") from None

    try:
        answer = json.loads(response.output_text)
    except json.JSONDecodeError:
        answer = None
    if response.status != "completed" or not valid_answer(answer, kind):
        raise RuntimeError("Модель вернула неполный или некорректный ответ. Запустите ещё раз.")
    return {
        "model": model,
        "prompt": prompt,
        "answer": answer,
        "usage": response.usage.model_dump() if response.usage else {},
        "seconds": round(time.monotonic() - start, 3),
    }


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
