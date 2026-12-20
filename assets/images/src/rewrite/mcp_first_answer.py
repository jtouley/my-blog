"""Spawn an MCP server on stdio, send initialize and then tools/list, and print the milliseconds from spawn to
the tools/list answer and the number of tools. Standard library only.

    python3 mcp_first_answer.py -- <server command...>
"""

import json
import subprocess
import sys
import time

INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "race", "version": "0"}}}


def answer(p, want):
    while True:
        line = p.stdout.readline()
        if not line:
            sys.exit("the server closed stdout before answering")
        msg = json.loads(line)
        if msg.get("id") == want:
            return msg


def main():
    cmd = sys.argv[sys.argv.index("--") + 1:]
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    p.stdin.write(json.dumps(INIT) + "\n")
    p.stdin.flush()
    answer(p, 1)
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n")
    p.stdin.flush()
    tools = len(answer(p, 2)["result"]["tools"])
    ms = round((time.perf_counter() - t0) * 1000)
    print(ms, tools, flush=True)  # before the server's shutdown, which isn't part of the start
    p.stdin.close()
    p.wait(timeout=60)


if __name__ == "__main__":
    main()
