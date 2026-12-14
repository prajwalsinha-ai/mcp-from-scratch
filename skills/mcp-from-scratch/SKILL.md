---
name: mcp-from-scratch
description: Build MCP servers at the protocol level and debug MCP connections. Use when creating a Model Context Protocol server, when a client cannot connect to one, or when you need to know what the SDK is actually sending.
---

# MCP from scratch

MCP is JSON-RPC 2.0 over stdio. Requests have an id and expect a
response. Notifications have no id and expect silence. That is the
wire format; everything else is method names.

## The methods that matter

- `initialize`: handshake. Client sends protocolVersion and
  clientInfo, server replies with capabilities and serverInfo.
- `notifications/initialized`: client confirms, no reply.
- `tools/list`, `tools/call`: actions the model can take. Each tool
  has a name, description and JSON Schema inputSchema.
- `resources/list`, `resources/read`: data the model can look at,
  addressed by URI.
- `prompts/list`, `prompts/get`: reusable prompt templates.
- `ping`: returns an empty result.

## Rules that save debugging hours

- Stdout is the protocol channel. Logs go to stderr, always. One
  stray print to stdout corrupts the stream and the client hangs.
- Tool errors are results with isError true, not protocol errors.
  The model should see the failure and adapt. Protocol errors
  (-32601 method not found, -32602 invalid params) are for the
  client, not the model.
- Sandbox file tools to a root directory and refuse paths that
  escape it. An MCP server runs with your permissions.
- Descriptions are prompts. The model chooses tools by reading
  them, so write them for the model, not for a changelog.
- Test with a raw client that prints every message. If you cannot
  see the bytes, you are guessing.
