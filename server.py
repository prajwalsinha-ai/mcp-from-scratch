"""An MCP server at the protocol level. No SDK.

The Model Context Protocol is JSON-RPC 2.0 over stdio with a handful
of methods: initialize for the handshake, tools/list and tools/call
for actions the model can take, resources/list and resources/read
for data it can look at, prompts/list and prompts/get for reusable
prompt templates, and ping. That is genuinely most of it.

This server implements those methods directly, so every byte on the
wire is visible in this file. Register a tool with a name, a
description, a JSON Schema for its inputs, and a function. The
server handles the handshake, dispatch, and error shapes.
"""

import json
import sys

from jsonrpc import (INTERNAL_ERROR, INVALID_PARAMS, METHOD_NOT_FOUND,
                     RpcError, error_response, is_notification,
                     parse_message, result_response)

PROTOCOL_VERSION = "2024-11-05"


class Tool:
    def __init__(self, name, description, input_schema, func):
        self.name = name
        self.description = description
        self.input_schema = input_schema
        self.func = func

    def describe(self):
        return {"name": self.name, "description": self.description,
                "inputSchema": self.input_schema}


class Resource:
    def __init__(self, uri, name, description, mime_type, func):
        self.uri = uri
        self.name = name
        self.description = description
        self.mime_type = mime_type
        self.func = func

    def describe(self):
        return {"uri": self.uri, "name": self.name,
                "description": self.description,
                "mimeType": self.mime_type}


class Prompt:
    def __init__(self, name, description, arguments, func):
        self.name = name
        self.description = description
        self.arguments = arguments
        self.func = func

    def describe(self):
        return {"name": self.name, "description": self.description,
                "arguments": self.arguments}


class McpServer:
    def __init__(self, name, version="0.1.0"):
        self.name = name
        self.version = version
        self.tools = {}
        self.resources = {}
        self.prompts = {}
        self.initialised = False
        self.client_info = None

    def tool(self, name, description, input_schema):
        def register(func):
            self.tools[name] = Tool(name, description,
                                    input_schema, func)
            return func
        return register

    def resource(self, uri, name, description,
                 mime_type="text/plain"):
        def register(func):
            self.resources[uri] = Resource(uri, name, description,
                                           mime_type, func)
            return func
        return register

    def prompt(self, name, description, arguments=None):
        def register(func):
            self.prompts[name] = Prompt(name, description,
                                        arguments or [], func)
            return func
        return register

    # --- protocol methods ---

    def handle(self, message):
        """One message in, one response dict or None out."""
        method = message["method"]
        params = message.get("params") or {}
        request_id = message.get("id")
        try:
            result = self._dispatch(method, params)
        except RpcError as err:
            if is_notification(message):
                return None
            return error_response(request_id, err)
        except Exception as err:
            if is_notification(message):
                return None
            return error_response(request_id, RpcError(
                INTERNAL_ERROR, "Internal error: %s" % err))
        if is_notification(message):
            return None
        return result_response(request_id, result)

    def _dispatch(self, method, params):
        if method == "initialize":
            return self._initialize(params)
        if method == "notifications/initialized":
            self.initialised = True
            return {}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": [t.describe()
                              for t in self.tools.values()]}
        if method == "tools/call":
            return self._call_tool(params)
        if method == "resources/list":
            return {"resources": [r.describe()
                                  for r in self.resources.values()]}
        if method == "resources/read":
            return self._read_resource(params)
        if method == "prompts/list":
            return {"prompts": [p.describe()
                                for p in self.prompts.values()]}
        if method == "prompts/get":
            return self._get_prompt(params)
        raise RpcError(METHOD_NOT_FOUND,
                       "Method not found: %s" % method)

    def _initialize(self, params):
        self.client_info = params.get("clientInfo")
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {
                "tools": {},
                "resources": {},
                "prompts": {},
            },
            "serverInfo": {"name": self.name,
                           "version": self.version},
        }

    def _call_tool(self, params):
        name = params.get("name")
        arguments = params.get("arguments") or {}
        tool = self.tools.get(name)
        if tool is None:
            raise RpcError(INVALID_PARAMS, "Unknown tool: %s" % name)
        try:
            output = tool.func(**arguments)
        except TypeError as err:
            raise RpcError(INVALID_PARAMS,
                           "Bad arguments for %s: %s" % (name, err))
        except Exception as err:
            # Tool errors are results with isError, not protocol
            # errors. The model should see them and adapt.
            return {"content": [{"type": "text",
                                 "text": "Error: %s" % err}],
                    "isError": True}
        text = output if isinstance(output, str) else json.dumps(
            output, indent=2)
        return {"content": [{"type": "text", "text": text}],
                "isError": False}

    def _read_resource(self, params):
        uri = params.get("uri")
        resource = self.resources.get(uri)
        if resource is None:
            raise RpcError(INVALID_PARAMS,
                           "Unknown resource: %s" % uri)
        return {"contents": [{
            "uri": uri,
            "mimeType": resource.mime_type,
            "text": resource.func(),
        }]}

    def _get_prompt(self, params):
        name = params.get("name")
        arguments = params.get("arguments") or {}
        prompt = self.prompts.get(name)
        if prompt is None:
            raise RpcError(INVALID_PARAMS,
                           "Unknown prompt: %s" % name)
        text = prompt.func(**arguments)
        return {
            "description": prompt.description,
            "messages": [{
                "role": "user",
                "content": {"type": "text", "text": text},
            }],
        }

    # --- stdio transport ---

    def serve(self, stdin=None, stdout=None):
        """Read newline-delimited JSON-RPC from stdin, write
        responses to stdout. Logs go to stderr, never stdout,
        because stdout is the protocol channel."""
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = parse_message(line)
            except RpcError as err:
                response = error_response(None, err)
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()
                continue
            response = self.handle(message)
            if response is not None:
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()
