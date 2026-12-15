#!/usr/bin/env python3
# ruff: noqa
"""Forward Discord Rich Presence from your games to MediaLedger "Playing now".

Games talk to Discord over a local socket (discord-ipc-N). This script listens on
one of those sockets, answers the handshake, and forwards each SET_ACTIVITY it
receives to MediaLedger's open endpoint. Start it before Discord, or use a free
slot with --ipc 1 when Discord already holds slot 0 (most games try 0 to 9).

    ML_URL=http://127.0.0.1:8100 ML_TOKEN=... ./ml-game-watcher.py --names 123456=Warframe

Only the Python standard library is used. Linux and macOS (unix sockets).
"""

import argparse
import json
import os
import socket
import struct
import threading
import urllib.request

HEARTBEAT = 30


def post(url, token, body):
    req = urllib.request.Request(  # noqa: S310
        url.rstrip("/") + "/ml/games/playing",
        json.dumps(body).encode(),
        {"Authorization": f"Token {token}", "Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=10).read()  # noqa: S310
    except OSError as err:
        print("send failed:", err)


def read_frame(conn):
    head = conn.recv(8)
    if len(head) < 8:  # noqa: PLR2004
        return None, None
    op, size = struct.unpack("<II", head)
    data = b""
    while len(data) < size:
        chunk = conn.recv(size - len(data))
        if not chunk:
            return None, None
        data += chunk
    return op, json.loads(data or b"{}")


def send_frame(conn, op, payload):
    raw = json.dumps(payload).encode()
    conn.sendall(struct.pack("<II", op, len(raw)) + raw)


def serve(conn, args):
    client_id, current = "", None
    stop = threading.Event()

    def beat():
        while not stop.wait(HEARTBEAT):
            if current:
                post(args.url, args.token, current)

    threading.Thread(target=beat, daemon=True).start()
    try:
        while True:
            op, msg = read_frame(conn)
            if op is None or op == 2:  # noqa: PLR2004
                break
            if op == 0:  # handshake
                client_id = str(msg.get("client_id", ""))
                send_frame(
                    conn,
                    1,
                    {
                        "cmd": "DISPATCH",
                        "evt": "READY",
                        "data": {"v": 1, "user": {"id": "0", "username": "ml"}},
                        "nonce": None,
                    },
                )
            elif op == 1 and msg.get("cmd") == "SET_ACTIVITY":
                act = (msg.get("args") or {}).get("activity")
                if act:
                    start = (act.get("timestamps") or {}).get("start")
                    current = {
                        "title": act.get("name")
                        or args.names.get(client_id)
                        or act.get("details")
                        or client_id,
                        "source": "Discord RPC",
                        "details": act.get("details", ""),
                        "state": act.get("state", ""),
                        "started_at": (
                            start / 1000 if start and start > 1e11 else start
                        ),
                    }
                    current = {k: v for k, v in current.items() if v}
                    post(args.url, args.token, current)
                else:
                    if current:
                        post(
                            args.url,
                            args.token,
                            {"stopped": True, "source": "Discord RPC"},
                        )
                    current = None
                send_frame(
                    conn,
                    1,
                    {
                        "cmd": "SET_ACTIVITY",
                        "data": act,
                        "evt": None,
                        "nonce": msg.get("nonce"),
                    },
                )
    finally:
        stop.set()
        if current:
            post(args.url, args.token, {"stopped": True, "source": "Discord RPC"})
        conn.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default=os.environ.get("ML_URL", "http://127.0.0.1:8100"))
    ap.add_argument("--token", default=os.environ.get("ML_TOKEN", ""))
    ap.add_argument("--ipc", type=int, default=0, help="socket slot, discord-ipc-N")
    ap.add_argument(
        "--names",
        nargs="*",
        default=[],
        help="client_id=Game name, for games that send no name",
    )
    args = ap.parse_args()
    args.names = dict(n.split("=", 1) for n in args.names if "=" in n)
    if not args.token:
        raise SystemExit("set ML_TOKEN (your MediaLedger token) or pass --token")
    base = os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("TMPDIR") or "/tmp"  # noqa: S108
    path = os.path.join(base, f"discord-ipc-{args.ipc}")
    if os.path.exists(path):
        try:
            os.unlink(path)
        except OSError:
            raise SystemExit(
                f"{path} is in use (is Discord running? try --ipc 1)"
            ) from None
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(path)
    srv.listen(5)
    print("listening on", path)
    while True:
        conn, _ = srv.accept()
        threading.Thread(target=serve, args=(conn, args), daemon=True).start()


if __name__ == "__main__":
    main()
