# mcp-from-scratch

An MCP server with no SDK, so you can see every byte.

Everyone building agents eventually writes an MCP server, usually by installing the SDK, decorating a function, and trusting the magic. That works until it does not, and then you are debugging a protocol you have never actually seen.

The Model Context Protocol is JSON-RPC 2.0 over stdio. Requests have an id and expect a response. Notifications have no id and expect silence. On top of that sit a handful of methods: `initialize` for the handshake, `tools/list` and `tools/call` for actions the model can take, `resources/list` and `resources/read` for data it can look at, `prompts/list` and `prompts/get` for reusable templates, and `ping`. That is genuinely most of the protocol.

This repo implements all of it directly, in plain Python, standard library only.

```bash
python client.py
# server: {"name": "workspace", "version": "0.1.0"}
# tool: read_file - Read a text file from the workspace
# tool: list_dir - List files in a workspace directory
# tool: word_count - Count words, lines and characters in text

python client.py call word_count '{"text": "build on Mac ship on Windows too"}'
```

The client is raw too. It spawns the server as a subprocess and speaks JSON-RPC to it, printing exactly what comes back. If the two agree, the protocol is right.

## Writing your own server

```python
from server import McpServer

server = McpServer("my-server", "0.1.0")

@server.tool(
    "add",
    "Add two numbers",
    {"type": "object",
     "properties": {"a": {"type": "number"},
                    "b": {"type": "number"}},
     "required": ["a", "b"]})
def add(a, b):
    return {"sum": a + b}

server.serve()
```

Resources and prompts register the same way. Point a real client at it:

```bash
claude mcp add workspace -- python /path/to/examples/workspace_server.py
```

The example server's file tools are sandboxed to the workspace directory, and paths that escape it are refused. That check is three lines long and it is the difference between a demo and a liability, because an MCP server runs with your permissions.

## Details the SDK hides, which matter

Stdout is the protocol channel. Logs go to stderr, always. One stray print to stdout corrupts the stream and the client hangs waiting for a response that will never parse. This is the single most common MCP debugging hour, and now you know why.

Tool errors are results with `isError: true`, not protocol errors. The model should see that the file was not found and adapt. Protocol errors, -32601 method not found, -32602 invalid params, are for the client. Mixing those two up is the second most common debugging hour.

Tool descriptions are prompts. The model picks tools by reading them, so write them for the model.

## Honest limits

Stdio transport only. The streamable HTTP transport, sessions, OAuth, sampling, elicitation and roots are real parts of the spec that this does not implement, because the point is the core protocol made visible, not a replacement for the official SDK in production. Protocol version is 2024-11-05, the widely supported baseline.

Input schemas are advertised to the client but not validated server-side beyond argument names. A production server should validate properly.

## Files

- jsonrpc.py: JSON-RPC 2.0 parsing, responses, error codes
- server.py: McpServer with tools, resources, prompts, stdio loop
- client.py: raw client that spawns a server and talks to it
- examples/workspace_server.py: sandboxed file tools, ready to use
- skills/mcp-from-scratch: the agent skill

## Tests

```bash
python -m pytest test_mcp.py -v
```

Nine tests, including a real subprocess round trip: handshake, tools/list, tools/call, and a sandbox escape attempt refused.
