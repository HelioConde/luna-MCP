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

MAX_STATUS_TEXT_CHARS = 4096
DENIAL_MESSAGE = "No locally approved file offer."
TRANSFER_TOOLS = EXPECTED - {"luna_status"}


def _unique_object(pairs):
    """Reject ambiguous JSON, including repeated keys with equal values."""
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate status key")
        data[key] = value
    return data


def _valid_status_data(data):
    return isinstance(data, dict) and data == EMPTY_STATUS and all(
        type(data[key]) is type(value) for key, value in EMPTY_STATUS.items())


def validate_status(result):
    """Accept only the expected isolated status in each supplied representation."""
    if getattr(result, "isError", None) is not False:
        return False
    data = getattr(result, "structuredContent", None)
    if data is not None and not _valid_status_data(data):
        return False

    blocks = getattr(result, "content", [])
    if not isinstance(blocks, (list, tuple)):
        return False
    if not blocks:
        return data is not None
    if len(blocks) != 1 or getattr(blocks[0], "type", None) != "text":
        return False
    text = getattr(blocks[0], "text", None)
    if type(text) is not str or not 0 < len(text) <= MAX_STATUS_TEXT_CHARS:
        return False
    try:
        decoded = json.loads(text, object_pairs_hook=_unique_object)
    except (ValueError, RecursionError):
        return False
    return _valid_status_data(decoded)


def validate_tool_list(result):
    tools = getattr(result, "tools", None)
    if not isinstance(tools, (list, tuple)) or len(tools) != len(EXPECTED):
        return False
    names = [getattr(tool, "name", None) for tool in tools]
    return all(type(name) is str for name in names) and set(names) == EXPECTED


def validate_denial(result, tool_name):
    """Distinguish the expected offer refusal from unrelated protocol errors."""
    if type(tool_name) is not str or tool_name not in TRANSFER_TOOLS:
        return False
    if getattr(result, "isError", None) is not True:
        return False
    data = getattr(result, "structuredContent", None)
    if data is not None and (type(data) is not dict or data):
        return False
    blocks = getattr(result, "content", None)
    if not isinstance(blocks, (list, tuple)) or len(blocks) != 1:
        return False
    block = blocks[0]
    if getattr(block, "type", None) != "text":
        return False
    text = getattr(block, "text", None)
    if type(text) is not str:
        return False
    # Accept the server's fixed refusal directly or the tool-specific FastMCP
    # error wrapper. Unknown wrappers fail closed rather than imply a pass.
    return text in (DENIAL_MESSAGE,
                    f"Error executing tool {tool_name}: {DENIAL_MESSAGE}")


async def check_protocol(session):
    """Exercise only the isolated probe session, with no file offer or personal paths."""
    await session.initialize()
    tools = await session.list_tools()
    if not validate_tool_list(tools):
        raise RuntimeError("unexpected tool list")
    result = await session.call_tool("luna_status", arguments={})
    if not validate_status(result):
        raise RuntimeError("unexpected isolated status")
    dummy_offer = "0" * 32
    for name, arguments in (
        ("luna_transfer_info", {}),
        ("luna_read_file_chunk", {"offer": dummy_offer, "offset": 0}),
        ("luna_view_approved_image", {"offer": dummy_offer}),
    ):
        result = await session.call_tool(name, arguments=arguments)
        if not validate_denial(result, name):
            raise RuntimeError("unexpected result without authorized offer")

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
                    await check_protocol(session)

def main():
    try:
        asyncio.run(probe())
    except Exception as exc:
        print(json.dumps({"local_mcp": "failed", "error_type": type(exc).__name__}))
        return 1
    print(json.dumps({"local_mcp": "passed", "isolated_state": True,
                      "unapproved_transfers_denied": True, "remote_mcp_verified": False}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
