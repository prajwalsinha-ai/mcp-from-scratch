"""Tests for mcp-from-scratch, including a real subprocess round trip."""

import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from client import RawClient
from jsonrpc import parse_message, RpcError
from server import McpServer

REPO = os.path.dirname(os.path.abspath(__file__))


def make_server():
    server = McpServer("test", "0.1.0")

    @server.tool("add", "Add two numbers",
                 {"type": "object",
                  "properties": {"a": {"type": "number"},
                                 "b": {"type": "number"}},
                  "required": ["a", "b"]})
    def add(a, b):
        return {"sum": a + b}

    @server.tool("explode", "Always fails",
                 {"type": "object", "properties": {}})
    def explode():
        raise RuntimeError("kaboom")

    @server.resource("test://hello", "Hello", "A greeting")
    def hello():
        return "hello resource"

    @server.prompt("greet", "Greet someone",
                   [{"name": "name", "required": True}])
    def greet(name):
        return "Say hello to %s" % name

    return server


def call(server, method, params=None, request_id=1):
    return server.handle({"jsonrpc": "2.0", "id": request_id,
                          "method": method, "params": params or {}})


def test_initialize_handshake():
    response = call(make_server(), "initialize",
                    {"protocolVersion": "2024-11-05",
                     "clientInfo": {"name": "t", "version": "1"}})
    result = response["result"]
    assert result["serverInfo"]["name"] == "test"
    assert "tools" in result["capabilities"]


def test_tools_list_and_call():
    server = make_server()
    tools = call(server, "tools/list")["result"]["tools"]
    assert {t["name"] for t in tools} == {"add", "explode"}
    response = call(server, "tools/call",
                    {"name": "add", "arguments": {"a": 2, "b": 3}})
    content = response["result"]["content"][0]["text"]
    assert json.loads(content) == {"sum": 5}
    assert response["result"]["isError"] is False


def test_tool_error_is_result_not_protocol_error():
    response = call(make_server(), "tools/call",
                    {"name": "explode", "arguments": {}})
    assert response["result"]["isError"] is True
    assert "kaboom" in response["result"]["content"][0]["text"]


def test_unknown_tool_and_method():
    server = make_server()
    response = call(server, "tools/call", {"name": "nope"})
    assert response["error"]["code"] == -32602
    response = call(server, "no/such/method")
    assert response["error"]["code"] == -32601


def test_resources_and_prompts():
    server = make_server()
    read = call(server, "resources/read", {"uri": "test://hello"})
    assert read["result"]["contents"][0]["text"] == "hello resource"
    prompt = call(server, "prompts/get",
                  {"name": "greet", "arguments": {"name": "Prajwal"}})
    text = prompt["result"]["messages"][0]["content"]["text"]
    assert text == "Say hello to Prajwal"


def test_notifications_get_silence():
    server = make_server()
    assert server.handle(
        {"jsonrpc": "2.0", "method": "notifications/initialized"}
    ) is None
    assert server.initialised is True


def test_stdio_transport():
    server = make_server()
    incoming = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"})
        + "\nnot json\n")
    outgoing = io.StringIO()
    server.serve(stdin=incoming, stdout=outgoing)
    lines = [json.loads(l) for l in outgoing.getvalue().splitlines()]
    assert lines[0]["result"] == {}
    assert lines[1]["error"]["code"] == -32700


def test_parse_rejects_garbage():
    for bad in ("not json", '{"hello": 1}', '[1,2]'):
        try:
            parse_message(bad)
            raise AssertionError("should have raised")
        except RpcError:
            pass


def test_real_subprocess_round_trip():
    client = RawClient([sys.executable,
                        os.path.join(REPO, "examples",
                                     "workspace_server.py")])
    try:
        hello = client.handshake()
        assert hello["result"]["serverInfo"]["name"] == "workspace"
        tools = client.request("tools/list")["result"]["tools"]
        assert "word_count" in {t["name"] for t in tools}
        result = client.request("tools/call", {
            "name": "word_count",
            "arguments": {"text": "one two three"}})
        payload = json.loads(
            result["result"]["content"][0]["text"])
        assert payload["words"] == 3
        # Sandbox: escaping the workspace is refused as a tool error.
        escape = client.request("tools/call", {
            "name": "read_file",
            "arguments": {"path": "../../etc/passwd"}})
        assert escape["result"]["isError"] is True
    finally:
        client.close()
