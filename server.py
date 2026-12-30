"""Serve the research interface and its Python simulation endpoint."""

import argparse
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from maneuver import maneuver
from dispatch import evaluate_schedule, simulate_interval
from model import compare_modes, simulate


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        if self.command in ("GET", "HEAD"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_POST(self):
        endpoint = {"/api/maneuver": maneuver, "/api/simulate": simulate, "/api/dispatch": evaluate_schedule,
                    "/api/dispatch/simulate": simulate_interval, "/api/compare": compare_modes}.get(self.path)
        if endpoint is None:
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 4096:
                raise ValueError("Tamaño de solicitud inválido.")
            result = endpoint(json.loads(self.rfile.read(length)))
            body = json.dumps(result, allow_nan=False).encode()
            status = 200
        except (ValueError, UnicodeError) as error:
            body = json.dumps({"error": str(error)}).encode()
            status = 400
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=3000, type=int)
    args = parser.parse_args()
    web = Path(__file__).resolve().parent / "web"
    with ThreadingHTTPServer((args.host, args.port), partial(Handler, directory=str(web))) as server:
        print(f"Simulador disponible en http://{args.host}:{args.port}", flush=True)
        server.serve_forever()
