"""Демо Rule Hunter с сохранёнными ответами или генерацией через OpenAI API."""

import argparse
import json
import os
import sys
import webbrowser
from getpass import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.util import find_spec
from pathlib import Path

from benchmark import CASES, run
from game import FAMILIES
from model import DEFAULT_API_MODEL, Model

PAGE = Path(__file__).with_name("demo.html")


def calculate(seed=42, family=None, ask=None):
    family = family or CASES.get(seed, "structured")
    result = run(seed, family, "epig", show=True, ask=ask)
    view = {k: result[k] for k in ("seed", "family", "strategy", "frames", "score", "player")}
    for frame, event in zip(view["frames"][1:], result["trace"]):
        frame["weights"] = event["weights"]
        frame["different"] = event["different"]
        frame["repair"] = event["repair"]
    view["templates"] = [t["rule"] for t in result["templates"]]
    n = len(view["templates"])
    view["frames"][0]["weights"] = [0.5] + [0.5 / n] * n if n else [1]
    if ask is not None:
        view["model"] = ask.api_model
        view["requests"] = sum(not call["cached"] for call in ask.calls)
        view["cached"] = len(ask.calls) - view["requests"]
    return view


class Demo(BaseHTTPRequestHandler):
    def send(self, body, content_type):
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.send(PAGE.read_text(), "text/html")
        elif self.path == "/data":
            self.send(self.server.record, "application/json")
        else:
            self.send_error(404)

    def do_POST(self):
        seed = self.path.removeprefix("/live/")
        if self.path.startswith("/live/") and seed in {str(s) for s in [42, *CASES]}:
            self.send(json.dumps(calculate(int(seed))), "application/json")
            return

        if not self.server.api_model or not self.path.startswith("/openai/"):
            return self.send_error(404)
        # Только страница нашего локального сервера может запустить платный запрос.
        if self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}":
            return self.send_error(403)
        family, _, seed = self.path.removeprefix("/openai/").partition("/")
        if family not in FAMILIES or not (seed.isascii() and seed.isdigit() and len(seed) <= 9):
            return self.send_error(400)

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.end_headers()

        def emit(event):
            self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode())

        def progress(stage, cached):
            emit({"stage": stage, "cached": cached})

        ask = Model(api_model=self.server.api_model, progress=progress)
        try:
            emit({"result": calculate(int(seed), family, ask)})
        except RuntimeError as error:
            emit({"error": str(error)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Сохранить автономную запись HTML")
    parser.add_argument(
        "--openai", action="store_true", help="Разрешить новые миры через OpenAI API"
    )
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    record = calculate()
    if args.export:
        data = json.dumps(record, ensure_ascii=False).replace("</", "<\\/")
        html = PAGE.read_text().replace(
            "<script>", f"<script>window.RECORD={data};</script>\n<script>", 1
        )
        args.export.write_text(html)
    else:
        with HTTPServer(("127.0.0.1", args.port), Demo) as server:
            server.api_model = None
            if args.openai:
                if not find_spec("openai"):
                    parser.error(
                        "Установите зависимости командой python -m pip install -r requirements.txt"
                    )
                if not os.getenv("OPENAI_API_KEY") and sys.stdin.isatty():
                    os.environ["OPENAI_API_KEY"] = getpass(
                        "Ключ OpenAI (Enter для работы по кешу): "
                    ).strip()
                server.api_model = os.getenv("OPENAI_MODEL") or DEFAULT_API_MODEL
                record["available_model"] = server.api_model
            server.record = json.dumps(record, ensure_ascii=False)
            url = f"http://127.0.0.1:{server.server_port}/"
            print(f"{url}   Для остановки нажмите Ctrl+C", flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
