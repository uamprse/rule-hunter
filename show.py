"""Локальное демо с повторным расчётом экспериментов по сохранённым ответам модели."""

import argparse
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from benchmark import CASES, run

ROOT = Path(__file__).parent
PAGE = ROOT / "demo.html"


def calculate(seed=42):
    result = run(seed, "structured" if seed == 42 else CASES[seed], "epig", show=True)
    view = {k: result[k] for k in ("seed", "family", "strategy", "frames", "score", "player")}
    for frame, event in zip(view["frames"][1:], result["trace"]):
        frame["weights"] = event["weights"]
        frame["different"] = event["different"]
        frame["repair"] = event["repair"]
    view["templates"] = [t["rule"] for t in result["templates"]]
    n = len(view["templates"])
    view["frames"][0]["weights"] = [0.5] + [0.5 / n] * n if n else [1]
    return json.dumps(view, ensure_ascii=False).replace("</", "<\\/")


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
            self.send(calculate(int(seed)), "application/json")
        else:
            self.send_error(404)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Сохранить автономную запись HTML")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    record = calculate()
    if args.export:
        html = PAGE.read_text().replace(
            "<script>", f"<script>window.RECORD={record};</script>\n<script>", 1
        )
        args.export.write_text(html)
    else:
        with HTTPServer(("127.0.0.1", args.port), Demo) as server:
            server.record = record
            url = f"http://127.0.0.1:{server.server_port}/"
            print(f"{url}   Для остановки нажмите Ctrl+C", flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
