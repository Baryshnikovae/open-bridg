import base64
import json
import socket
import ssl
import subprocess
from pathlib import Path

PORT = 8765
MAX_FILE = 8 * 1024 * 1024
LIMIT = 12 * 1024 * 1024
ROOT = (Path.home() / "LabBridge").resolve()
ROOT.mkdir(exist_ok=True)
CERT = Path(__file__).resolve().with_name("bridge-cert.pem")

def send(sock, obj):
    sock.sendall(json.dumps(obj, ensure_ascii=True).encode() + b"\n")

def receive(stream):
    line = stream.readline(LIMIT + 1)
    if not line:
        return None
    if len(line) > LIMIT or not line.endswith(b"\n"):
        raise ValueError("Invalid message")
    return json.loads(line)

def local_path(name):
    p = (ROOT / name).resolve()
    if ROOT not in p.parents:
        raise ValueError("File must be inside LabBridge")
    return p

def execute(req):
    op = req.get("op")
    if op == "cmd":
        cmd = req["command"]
        print("PowerShell:", repr(cmd), flush=True)
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new(); " + cmd],
            cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace", timeout=120
        )
        return {"ok": True, "code": result.returncode,
                "stdout": result.stdout[-500000:], "stderr": result.stderr[-500000:]}
    if op == "put":
        p = local_path(req["name"])
        data = base64.b64decode(req["data"], validate=True)
        if len(data) > MAX_FILE:
            raise ValueError("File too large")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        print("Received:", p, flush=True)
        return {"ok": True, "path": str(p)}
    if op == "get":
        p = local_path(req["name"])
        if p.stat().st_size > MAX_FILE:
            raise ValueError("File too large")
        return {"ok": True, "data": base64.b64encode(p.read_bytes()).decode()}
    raise ValueError("Unknown operation")

def main():
    if not CERT.is_file():
        raise SystemExit("Missing bridge-cert.pem next to this script")
    host = input("Mac IPv4: ").strip()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile=str(CERT))
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    print("Connecting to Mac. Ctrl+C stops the bridge.")
    with socket.create_connection((host, PORT), timeout=15) as raw:
        with ctx.wrap_socket(raw, server_hostname="LabBridge") as sock:
            sock.settimeout(None)
            print("Authenticated Mac connected. Working folder:", ROOT, flush=True)
            with sock.makefile("rb") as stream:
                while True:
                    req = receive(stream)
                    if req is None or req.get("op") == "quit":
                        break
                    try:
                        reply = execute(req)
                    except Exception as e:
                        reply = {"ok": False, "error": str(e)}
                    send(sock, reply)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as e:
        print("Bridge stopped:", e)
