"""A raw MCP client: speaks JSON-RPC to a server subprocess.

No SDK on this side either. If this client and the example server
agree, the protocol is right.

  python client.py                      # handshake + list tools
  python client.py call word_count '{"text": "hello world"}'
"""

import json
import os
import subprocess
import sys

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "examples", "workspace_server.py")


class RawClient:
    def __init__(self, command):
        self.process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True)
        self.next_id = 0

    def request(self, method, params=None):
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": self.next_id,
                   "method": method, "params": params or {}}
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("server closed the connection")
        return json.loads(line)

    def notify(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method,
                   "params": params or {}}
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def handshake(self):
        response = self.request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "raw-client", "version": "0.1.0"},
        })
        self.notify("notifications/initialized")
        return response

    def close(self):
        self.process.stdin.close()
        self.process.wait(timeout=5)


def main():
    client = RawClient([sys.executable, SERVER])
    try:
        hello = client.handshake()
        print("server:", json.dumps(hello["result"]["serverInfo"]))
        if len(sys.argv) >= 3 and sys.argv[1] == "call":
            result = client.request("tools/call", {
                "name": sys.argv[2],
                "arguments": json.loads(sys.argv[3])
                if len(sys.argv) > 3 else {},
            })
            print(json.dumps(result, indent=2))
        else:
            tools = client.request("tools/list")
            for tool in tools["result"]["tools"]:
                print("tool:", tool["name"], "-", tool["description"])
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
