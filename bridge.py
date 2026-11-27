"""LAN network diagnostics and explicit Art-Net frame output for Windows."""
import argparse
import json
import socket
import subprocess
import platform
import ipaddress
import struct
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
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
                    "dmx_output": True, "hostname": socket.gethostname()}
        data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/artnet/frame":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 10000:
                raise ValueError("invalid request length")
            body = json.loads(self.rfile.read(length))
            target = str(ipaddress.IPv4Address(body["target_ip"]))
            universe = body["universe"]
            values = body["channels"]
            if type(universe) is not int or not 0 <= universe <= 32767:
                raise ValueError("invalid universe")
            if not isinstance(values, list) or len(values) != 512 or any(
                type(v) is not int or not 0 <= v <= 255 for v in values
            ):
                raise ValueError("channels must contain 512 bytes")
            packet = (b"Art-Net\x00" + struct.pack("<H", 0x5000) +
                      struct.pack(">HBB", 14, 0, 0) + struct.pack("<H", universe) +
                      struct.pack(">H", 512) + bytes(values))
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.sendto(packet, (target, 6454))
        except (KeyError, ValueError, TypeError, OSError) as exc:
            self.send_error(400, str(exc))
            return
        self.send_response(204)
        self.end_headers()

    def log_message(self, format, *args):
        # Do not log request headers or credentials.
        super().log_message(format, *args)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.bind, args.port), Handler)
    print("Open Bridge: диагностика и Art-Net; кадры только по команде", flush=True)
    print("Адрес: %s:%s" % server.server_address, flush=True)
    print("Доступ без пароля: только в доверенной локальной сети", flush=True)
    print("Остановка: Ctrl+C", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
