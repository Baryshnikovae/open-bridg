"""Read-only LAN diagnostics for the Windows lighting computer.

This initial bridge deliberately has no DMX or remote execution endpoints.
"""
import argparse
import hmac
import json
import secrets
import socket
import subprocess
import platform
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        token = self.headers.get("Authorization", "")
        if not hmac.compare_digest(token, "Bearer " + self.server.token):
            self.send_error(403)
            return
        if self.path not in ("/status", "/network"):
            self.send_error(404)
            return
        if self.path == "/network":
            if platform.system() != "Windows":
                data = {"error": "network diagnostics require Windows"}
            else:
                data = {}
                # Fixed read-only commands only; input cannot supply a command or arguments.
                for name, command in (("ipconfig", ["ipconfig", "/all"]),
                                      ("routes", ["route", "print", "-4"]),
                                      ("arp", ["arp", "-a"])):
                    try:
                        result = subprocess.run(command, capture_output=True, timeout=5)
                        data[name] = result.stdout.decode("cp866", errors="replace")[:50000]
                    except (OSError, subprocess.TimeoutExpired) as exc:
                        data[name] = "unavailable: " + str(exc)
        else:
            data = {"service": "open-bridg", "version": 1,
                    "dmx_output": False, "hostname": socket.gethostname()}
        data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        # Do not log request headers or credentials.
        super().log_message(format, *args)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.bind, args.port), Handler)
    server.token = secrets.token_urlsafe(32)
    print("Open Bridge: диагностика, DMX отключён", flush=True)
    print("Адрес: %s:%s" % server.server_address, flush=True)
    print("Одноразовый токен: " + server.token, flush=True)
    print("Остановка: Ctrl+C", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
