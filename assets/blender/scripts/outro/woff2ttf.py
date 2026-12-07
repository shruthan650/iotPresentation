"""
WOFF 1.0 → TrueType/OpenType (sfnt) converter, so Blender (which cannot read .woff) can use the website's fonts.

    python woff2ttf.py in.woff out.ttf

Used for Pirata One (SIL Open Font License 1.1 — redistribution/conversion permitted; see docs/CREDITS.md).
"""
import struct
import sys
import zlib


def woff_to_sfnt(data: bytes) -> bytes:
    sig, flavor, length, num_tables = struct.unpack(">4sIIH", data[:14])
    if sig != b"wOFF":
        raise ValueError("not a WOFF 1.0 file")
    entries = []
    for i in range(num_tables):
        tag, off, comp, orig, csum = struct.unpack(">4sIIII", data[44 + i * 20: 64 + i * 20])
        raw = data[off:off + comp]
        entries.append((tag, csum, zlib.decompress(raw) if comp < orig else raw))
    entries.sort(key=lambda e: e[0])
    es = max(k for k in range(16) if 2 ** k <= num_tables)
    search = 2 ** es * 16
    out = bytearray(struct.pack(">IHHHH", flavor, num_tables, search, es, num_tables * 16 - search))
    offset = 12 + 16 * num_tables
    body = bytearray()
    for tag, csum, tbl in entries:
        out += struct.pack(">4sIII", tag, csum, offset + len(body), len(tbl))
        body += tbl + b"\0" * (-len(tbl) % 4)
    return bytes(out + body)


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, "rb") as f:
        sfnt = woff_to_sfnt(f.read())
    with open(dst, "wb") as f:
        f.write(sfnt)
    print(f"wrote {dst} ({len(sfnt)} bytes)")
