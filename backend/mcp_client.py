"""Calls InvoiceGuard's tools through the FastMCP server, in the same process."""
from typing import Any, Dict

from fastmcp import Client

from .mcp_server import mcp


async def call_tool(name: str, **arguments: Any) -> Dict[str, Any]:
    """Runs one registered tool. Raises ToolError if it is unknown, refuses its input, or fails."""
    async with Client(mcp) as client:
        result = await client.call_tool(name, arguments)
    return result.structured_content
