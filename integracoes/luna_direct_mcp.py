"""Optional local stdio MCP server; never opens a network listener."""
import os
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP, Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import luna_remote_auth as remote
import luna_transfer as transfer
from luna_history import read_health, stopped, update_paused

STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "LunaMCP"
mcp = FastMCP("LUNA local")

def current():
    d = transfer.read_marker(STATE)
    if not d or not transfer.active(STATE, d.get("pid")):
        raise transfer.TransferError("No locally approved file offer.")
    return d

@mcp.tool()
def luna_status() -> dict:
    """Check the local bridge and file offer without reading personal data."""
    d = transfer.read_marker(STATE)
    pid = d.get("pid") if d else None
    return {"stopped": stopped(STATE), "maintenance": update_paused(STATE),
            "bridge": read_health(STATE, pid) if type(pid) is int else "unknown",
            "file_offer_active": bool(type(pid) is int and transfer.active(STATE, pid)),
            "remote_mcp_active": bool(remote.active(STATE))}

@mcp.tool()
def luna_transfer_info() -> dict:
    """Read information about the single locally approved offer."""
    d = current()
    return transfer.run({"action": "transfer_session"}, STATE, d["pid"])

@mcp.tool()
def luna_read_file_chunk(offer: str, offset: int = 0) -> dict:
    """Read one chunk of the file explicitly offered in the Luna panel."""
    d = current()
    if type(offset) is not int or not 0 <= offset < transfer.MAX_BYTES:
        raise transfer.TransferError("Invalid offset.")
    return transfer.run({"action": "transfer_read", "offer": offer, "offset": offset}, STATE, d["pid"])

@mcp.tool()
def luna_view_approved_image(offer: str) -> Image:
    """Return a locally approved PNG or JPEG as native MCP image content."""
    d = current()
    data, ext = transfer.source_bytes(STATE, d["pid"], offer)
    if ext not in (".png", ".jpg", ".jpeg"):
        raise transfer.TransferError("Only PNG and JPEG are supported by this image tool.")
    return Image(data=data, format="png" if ext == ".png" else "jpeg")

if __name__ == "__main__":
    mcp.run(transport="stdio")
