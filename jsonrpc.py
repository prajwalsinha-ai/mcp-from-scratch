"""JSON-RPC 2.0, the transport MCP is built on.

MCP messages are JSON-RPC: requests have an id and expect a response,
notifications have no id and expect silence, errors carry a code and
a message. That is the whole wire format. Everything else in MCP is
method names and payload shapes on top of this.
"""

import json

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


class RpcError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def parse_message(line):
    """Parse one line into a message dict, or raise RpcError."""
    try:
        message = json.loads(line)
    except json.JSONDecodeError as err:
        raise RpcError(PARSE_ERROR, "Parse error: %s" % err)
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        raise RpcError(INVALID_REQUEST,
                       "Invalid Request: not a JSON-RPC 2.0 message")
    if "method" not in message:
        raise RpcError(INVALID_REQUEST,
                       "Invalid Request: missing method")
    return message


def is_notification(message):
    return "id" not in message


def result_response(request_id, result):
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def error_response(request_id, error):
    payload = {"code": error.code, "message": error.message}
    if error.data is not None:
        payload["data"] = error.data
    return {"jsonrpc": "2.0", "id": request_id, "error": payload}
