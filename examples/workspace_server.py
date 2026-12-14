"""A working MCP server you can point a real client at.

  python examples/workspace_server.py

Tools are sandboxed to the current directory: paths that escape it
are refused. That check is the difference between a demo and a
liability, and it is three lines long.

Claude Code config:
  claude mcp add workspace -- python /path/to/workspace_server.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from server import McpServer

ROOT = os.path.abspath(os.environ.get("MCP_WORKSPACE", "."))
server = McpServer("workspace", "0.1.0")


def _safe_path(path):
    full = os.path.abspath(os.path.join(ROOT, path))
    if full != ROOT and not full.startswith(ROOT + os.sep):
        raise ValueError("path escapes the workspace: %s" % path)
    return full


@server.tool(
    "read_file",
    "Read a text file from the workspace",
    {"type": "object",
     "properties": {"path": {"type": "string"}},
     "required": ["path"]})
def read_file(path):
    with open(_safe_path(path), encoding="utf-8") as f:
        return f.read()


@server.tool(
    "list_dir",
    "List files in a workspace directory",
    {"type": "object",
     "properties": {"path": {"type": "string", "default": "."}}})
def list_dir(path="."):
    return sorted(os.listdir(_safe_path(path)))


@server.tool(
    "word_count",
    "Count words, lines and characters in text",
    {"type": "object",
     "properties": {"text": {"type": "string"}},
     "required": ["text"]})
def word_count(text):
    return {"words": len(text.split()),
            "lines": text.count("\n") + 1 if text else 0,
            "characters": len(text)}


@server.resource("workspace://readme", "Workspace README",
                 "The README of the current workspace",
                 "text/markdown")
def readme():
    path = os.path.join(ROOT, "README.md")
    if not os.path.exists(path):
        return "(no README.md in this workspace)"
    with open(path, encoding="utf-8") as f:
        return f.read()


@server.prompt(
    "review_file",
    "Ask for a careful review of a file",
    [{"name": "path", "description": "File to review",
      "required": True}])
def review_file(path):
    return ("Review %s carefully. Name the three most important "
            "problems, with line numbers, and say what you would "
            "change first." % path)


if __name__ == "__main__":
    print("workspace MCP server on stdio, root=%s" % ROOT,
          file=sys.stderr)
    server.serve()
