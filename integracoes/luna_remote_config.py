"""Offline classifier for the limited Funnel status shape used by PR #11.

This is a conservative preflight component, not an ownership proof or permission
to enable/disable any route. It makes no network, filesystem or process calls.
Unknown shapes must remain blocked until a reviewed adapter supports them.
"""
import json
import re
from enum import Enum


class ConfigState(str, Enum):
    EMPTY = "empty"
    MATCHING_LAYOUT = "matching_layout"
    OTHER = "other"
    UNKNOWN = "unknown"


MAX_STATUS_CHARS = 128 * 1024
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z", re.ASCII)


def _valid_authority(authority):
    if type(authority) is not str or not authority.endswith(":443"):
        return False
    host = authority[:-4]
    return 0 < len(host) <= 253 and all(
        _LABEL.fullmatch(label) for label in host.split("."))


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _invalid_constant(_value):
    raise ValueError("non-JSON constant")


def classify_status(returncode, output, expected_authority, port):
    """Classify a synthetic/read-only status snapshot; never grant ownership.

    EMPTY means the recognized snapshot has no routes, not that enable is safe.
    MATCHING_LAYOUT means a single recognized HTTPS proxy matches the requested
    authority and loopback port, not that Luna created it. An independent ownership
    check and explicit local consent are required before any future mutation.
    """
    if (type(returncode) is not int or returncode != 0
            or type(output) is not str or not 0 < len(output) <= MAX_STATUS_CHARS
            or not _valid_authority(expected_authority)
            or type(port) is not int or not 1 <= port <= 65535):
        return ConfigState.UNKNOWN
    try:
        config = json.loads(output, object_pairs_hook=_unique_object,
                            parse_constant=_invalid_constant)
    except (ValueError, RecursionError):
        return ConfigState.UNKNOWN
    if type(config) is not dict:
        return ConfigState.UNKNOWN
    if not config:
        return ConfigState.EMPTY
    if set(config) != {"TCP", "Web"}:
        return ConfigState.UNKNOWN
    tcp, web = config["TCP"], config["Web"]
    if type(tcp) is not dict or type(web) is not dict:
        return ConfigState.UNKNOWN
    if not tcp and not web:
        return ConfigState.EMPTY
    if tcp != {"443": {"HTTPS": True}} or tcp["443"]["HTTPS"] is not True:
        return ConfigState.OTHER
    target = f"http://127.0.0.1:{port}"
    expected = {expected_authority: {"Handlers": {"/": {"Proxy": target}}}}
    if web != expected:
        return ConfigState.OTHER
    return ConfigState.MATCHING_LAYOUT
