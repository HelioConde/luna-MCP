"""Local, read-only MCP tool; no command or file access."""
from mcp.server.fastmcp import FastMCP
import platform

mcp = FastMCP("Luna Status")

@mcp.tool()
def luna_status() -> dict:
    """Return basic availability of the host without exposing personal data."""
    return {"online": True, "os": platform.system(), "version": "0.4.0"}

if __name__ == "__main__":
    mcp.run(transport="stdio")
