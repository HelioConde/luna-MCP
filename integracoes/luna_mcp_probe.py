"""Read-only smoke test of the local MCP protocol using an isolated empty state."""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

EXPECTED = {"luna_status", "luna_transfer_info", "luna_read_file_chunk",
            "luna_view_approved_image"}
EMPTY_STATUS = {"stopped": False, "maintenance": False,
                "bridge": "unknown", "file_offer_active": False}

def validate_status(result):
    if getattr(result, "isError", True):
        return False
    data = getattr(result, "structuredContent", None)
    if data is None:
        blocks = getattr(result, "content", [])
        if len(blocks) != 1 or getattr(blocks[0], "type", None) != "text":
            return False
        try:
            data = json.loads(blocks[0].text)
        except (ValueError, TypeError, AttributeError):
            return False
    return isinstance(data, dict) and data == EMPTY_STATUS and all(
        type(data[key]) is type(value) for key, value in EMPTY_STATUS.items())

async def probe():
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server = Path(__file__).resolve().with_name("luna_direct_mcp.py")
    with tempfile.TemporaryDirectory(prefix="luna-probe-") as root:
        params = StdioServerParameters(command=sys.executable, args=[str(server)],
                                      env={"LOCALAPPDATA": root})
        with anyio.fail_after(20):
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    if {tool.name for tool in tools.tools} != EXPECTED:
                        raise RuntimeError("unexpected tool list")
                    result = await session.call_tool("luna_status", arguments={})
                    if not validate_status(result):
                        raise RuntimeError("unexpected isolated status")

def main():
    try:
        asyncio.run(probe())
    except Exception as exc:
        print(json.dumps({"local_mcp": "failed", "error_type": type(exc).__name__}))
        return 1
    print(json.dumps({"local_mcp": "passed", "isolated_state": True,
                      "remote_mcp_verified": False}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
