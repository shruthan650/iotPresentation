"""
Verify an MP4 without ffprobe: walks the ISO-BMFF boxes and reports container brand, video codec (sample entry),
frame size, frame rate (stts/mdhd), frame count and duration.

    python verify_mp4.py video.mp4 [--expect 1920x1080@30:avc1]
"""
import struct
import sys

CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"dinf", b"udta"}


def boxes(buf, start, end):
    i = start
    while i + 8 <= end:
        size, typ = struct.unpack(">I4s", buf[i:i + 8])
        hdr = 8
        if size == 1:
            size = struct.unpack(">Q", buf[i + 8:i + 16])[0]; hdr = 16
        elif size == 0:
            size = end - i
        yield typ, i + hdr, i + size
        i += size


def find(buf, start, end, path):
    for typ, b, e in boxes(buf, start, end):
        if typ == path[0]:
            if len(path) == 1:
                yield b, e
            elif typ in CONTAINERS:
                yield from find(buf, b, e, path[1:])


def info(path):
    buf = open(path, "rb").read()
    out = {"bytes": len(buf)}
    for b, e in find(buf, 0, len(buf), [b"ftyp"]):
        out["brand"] = buf[b:b + 4].decode()
    for tb, te in find(buf, 0, len(buf), [b"moov", b"trak"]):
        hdlr = next(find(buf, tb, te, [b"mdia", b"hdlr"]))
        if buf[hdlr[0] + 8:hdlr[0] + 12] != b"vide":
            continue
        mb, me = next(find(buf, tb, te, [b"mdia", b"mdhd"]))
        ver = buf[mb]
        timescale, duration = (struct.unpack(">II", buf[mb + 12:mb + 20]) if ver == 0 else struct.unpack(">IQ", buf[mb + 20:mb + 32]))
        sb, se = next(find(buf, tb, te, [b"mdia", b"minf", b"stbl", b"stsd"]))
        entry = sb + 8
        codec = buf[entry + 4:entry + 8].decode()
        w, h = struct.unpack(">HH", buf[entry + 32:entry + 36])
        tb2, _ = next(find(buf, tb, te, [b"mdia", b"minf", b"stbl", b"stts"]))
        n = struct.unpack(">I", buf[tb2 + 4:tb2 + 8])[0]
        frames, deltas = 0, set()
        for k in range(n):
            cnt, d = struct.unpack(">II", buf[tb2 + 8 + 8 * k:tb2 + 16 + 8 * k]); frames += cnt; deltas.add(d)
        fps = timescale / min(deltas)
        out.update(codec=codec, width=w, height=h, fps=round(fps, 3), frames=frames, seconds=round(duration / timescale, 3), constant_rate=len(deltas) == 1)
    return out


if __name__ == "__main__":
    r = info(sys.argv[1])
    print(r)
    if "--expect" in sys.argv:
        exp = sys.argv[sys.argv.index("--expect") + 1]
        size, rest = exp.split("@"); fps, codec = rest.split(":")
        w, h = map(int, size.split("x"))
        ok = r.get("width") == w and r.get("height") == h and abs(r.get("fps", 0) - float(fps)) < 0.01 and r.get("codec") == codec
        print("PASS" if ok else "FAIL", exp)
        sys.exit(0 if ok else 1)
