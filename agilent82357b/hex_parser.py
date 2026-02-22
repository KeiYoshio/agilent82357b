"""
Intel HEX file parser for EZ-USB firmware loading.

Supports record types:
  00 - Data
  01 - End Of File
  02 - Extended Segment Address (ignored; firmware stays in 64 KB window)
  04 - Extended Linear Address (ignored for EZ-USB firmware)

Returns a list of (address, data_bytes) tuples for data segments.
"""

from __future__ import annotations
from pathlib import Path


def parse_hex_file(path: str | Path) -> list[tuple[int, bytes]]:
    """
    Parse an Intel HEX file and return a list of (address, data) segments.

    Contiguous records are merged into larger segments.
    """
    segments: list[tuple[int, bytes]] = []
    current_addr: int | None = None
    current_data: bytearray = bytearray()

    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                continue
            if not line.startswith(":"):
                raise ValueError(f"Invalid Intel HEX record: {line!r}")

            # Parse fields
            byte_count = int(line[1:3], 16)
            address    = int(line[3:7], 16)
            rec_type   = int(line[7:9], 16)
            data_hex   = line[9:9 + byte_count * 2]
            # checksum   = int(line[9 + byte_count * 2 : 11 + byte_count * 2], 16)

            if rec_type == 0x01:   # EOF
                break
            if rec_type not in (0x00, 0x02, 0x04):
                raise ValueError(f"Unsupported HEX record type: 0x{rec_type:02x}")
            if rec_type != 0x00:   # skip extended address records
                continue

            data = bytes.fromhex(data_hex)

            # Merge contiguous records
            if current_addr is None:
                current_addr = address
                current_data = bytearray(data)
            elif address == current_addr + len(current_data):
                current_data.extend(data)
            else:
                segments.append((current_addr, bytes(current_data)))
                current_addr = address
                current_data = bytearray(data)

    if current_addr is not None and current_data:
        segments.append((current_addr, bytes(current_data)))

    return segments
