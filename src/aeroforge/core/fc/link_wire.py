import json
import zlib
from typing import Any

from aeroforge.domain.uav import canonical_contract_json as encode


def wire(raw: bytes) -> dict[str, Any]:
    """Validate and decode wire-encoded JSON data containing a CRC32 checksum.
    
    Args:
        raw: Wire-encoded bytes.
    
    Returns:
        The original dictionary including the crc32 field.
    
    Raises:
        ValueError: If the data is invalid, crc32 is missing or incorrect,
                    or if decoding fails (e.g., Unicode, recursion).
    """
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError, UnicodeError, RecursionError):
        raise ValueError("Invalid JSON")
    
    if not isinstance(data, dict):
        raise ValueError("Data must be a dict")
    
    if "crc32" not in data:
        raise ValueError("Missing crc32")
    
    # crc32 must be an exact int, not bool
    if isinstance(data["crc32"], bool) or not isinstance(data["crc32"], int):
        raise ValueError("crc32 must be an exact int")
    
    # Encode the original data and verify it matches raw bytes
    try:
        encoded_data = encode(data)
    except RecursionError:
        raise ValueError("Invalid JSON")
    
    if encoded_data != raw:
        raise ValueError("Invalid JSON")
    
    # Create a copy of the data with crc32 removed
    data_copy = {k: v for k, v in data.items() if k != "crc32"}
    
    # Encode the copy and compute expected CRC
    try:
        encoded_copy = encode(data_copy)
    except RecursionError:
        raise ValueError("Invalid JSON")
    
    expected_crc = zlib.crc32(encoded_copy)
    
    if data["crc32"] != expected_crc:
        raise ValueError("CRC32 mismatch")
    
    return data
