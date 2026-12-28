"""Сохранённые примеры и OpenAI Responses API."""

import json
import os
import time
from hashlib import sha256
from pathlib import Path

DEFAULT_API_MODEL = "gpt-5.4-mini"
CACHE = Path(__file__).parent / "responses"


class Model:
    def __init__(self, *, api_model=None, progress=None):
        self.api_model = api_model
        self.progress = progress
        self.calls = []

    def __call__(self, prompt, *, kind="worlds"):
        source = f"openai:{self.api_model}" if self.api_model else "offline-examples"
        key = sha256((source + prompt).encode()).hexdigest()[:20]
        path = CACHE / (key + ".json")
        cached = path.exists()
        if self.progress:
            stage = "Новые версии мира" if self.calls else "Первые версии мира"
            self.progress("План игрока" if kind == "plan" else stage, cached)
        if cached:
            data = json.loads(path.read_text())
        elif self.api_model:
            data = query_openai(prompt, self.api_model, kind)
            CACHE.mkdir(exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            raise RuntimeError("Для этого опыта нет записи. Запустите демо с --openai.")
        self.calls.append({"id": key, "cached": cached})
        return data["answer"]


def valid_answer(answer, kind):
    items = answer.get(kind) if isinstance(answer, dict) else None
    if not isinstance(items, list):
        return False
    if kind == "plan":
        return all(isinstance(obj, str) for obj in items)
    return bool(items) and all(
        isinstance(world, dict)
        and set(world) == set("ABCDEFGHI")
        and all(isinstance(expr, str) for expr in world.values())
        for world in items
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
