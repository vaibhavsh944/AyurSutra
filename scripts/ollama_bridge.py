"""Zero-dependency reverse TCP bridge exposing host Ollama (127.0.0.1:11434)
to Docker containers inside WSL2 on host.docker.internal (172.18.0.1:11434).

Bypasses Windows Hyper-V/Firewall inbound blocks cleanly by having Windows
initiate outbound TCP connections to the WSL2 guest on demand.
"""

from __future__ import annotations

import queue
import socket
import subprocess
import sys
import threading
import time

WSL_SERVER_CODE = r"""
import queue, select, socket, sys, threading

BRIDGE_PORT = 11435
CTRL_PORT = 11436
OLLAMA_PORT = 11434

def bind_ip():
    try:
        out = socket.gethostbyname(socket.gethostname())
    except Exception:
        out = "0.0.0.0"
    return "0.0.0.0"

pending_conns = queue.Queue()
ctrl_lock = threading.Lock()
ctrl_sock_holder = {"sock": None}

def pipe(a, b):
    try:
        while True:
            r, _, _ = select.select([a, b], [], [], 120.0)
            if not r:
                break
            for s in r:
                data = s.recv(65536)
                if not data:
                    return
                dst = b if s is a else a
                dst.sendall(data)
    except Exception:
        pass
    finally:
        for s in (a, b):
            try:
                s.close()
            except Exception:
                pass

def ctrl_loop():
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", CTRL_PORT))
    srv.listen(4)
    while True:
        c, _ = srv.accept()
        with ctrl_lock:
            old = ctrl_sock_holder["sock"]
            if old:
                try: old.close()
                except Exception: pass
            ctrl_sock_holder["sock"] = c

def bridge_loop():
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", BRIDGE_PORT))
    srv.listen(64)
    while True:
        c, _ = srv.accept()
        pending_conns.put(c)

def client_handler(client):
    with ctrl_lock:
        cs = ctrl_sock_holder["sock"]
    if not cs:
        client.close()
        return
    try:
        with ctrl_lock:
            cs.sendall(b"\x01")
        upstream = pending_conns.get(timeout=5.0)
    except Exception:
        client.close()
        return
    pipe(client, upstream)

threading.Thread(target=ctrl_loop, daemon=True).start()
threading.Thread(target=bridge_loop, daemon=True).start()

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("172.18.0.1", OLLAMA_PORT))
srv.listen(64)
print("WSL_BRIDGE_READY", flush=True)
while True:
    c, _ = srv.accept()
    threading.Thread(target=client_handler, args=(c,), daemon=True).start()
"""


def _pipe(a: socket.socket, b: socket.socket) -> None:
    import select
    try:
        while True:
            r, _, _ = select.select([a, b], [], [], 120.0)
            if not r:
                break
            for s in r:
                data = s.recv(65536)
                if not data:
                    return
                dst = b if s is a else a
                dst.sendall(data)
    except Exception:
        pass
    finally:
        for s in (a, b):
            try:
                s.close()
            except Exception:
                pass


def _handle_pair(wsl_ip: str) -> None:
    try:
        local = socket.create_connection(("127.0.0.1", 11434), timeout=5)
        remote = socket.create_connection((wsl_ip, 11435), timeout=5)
        _pipe(local, remote)
    except Exception:
        pass


def main() -> None:
    wsl_proc = subprocess.Popen(
        ["wsl", "python3", "-u", "-c", WSL_SERVER_CODE],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert wsl_proc.stdout is not None
    for line in wsl_proc.stdout:
        print(f"[wsl] {line.strip()}", flush=True)
        if "WSL_BRIDGE_READY" in line:
            break

    wsl_ip = subprocess.check_output(["wsl", "hostname", "-I"], text=True).strip().split()[0]
    print(f"[win] Connecting control channel to {wsl_ip}:11436", flush=True)

    while True:
        try:
            ctrl = socket.create_connection((wsl_ip, 11436), timeout=5)
            ctrl.settimeout(None)
            print("[win] Reverse Ollama bridge active -> containers can reach host.docker.internal:11434", flush=True)
            while True:
                data = ctrl.recv(1)
                if not data:
                    raise ConnectionResetError("control closed")
                threading.Thread(target=_handle_pair, args=(wsl_ip,), daemon=True).start()
        except Exception as exc:
            print(f"[win] Bridge reconnect after error: {exc}", flush=True)
            time.sleep(1.5)


if __name__ == "__main__":
    main()
