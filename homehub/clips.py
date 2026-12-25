"""What the photo frame has to know about a video: how long, which shape, from when. Reads MP4 and MOV files by itself, without other programs."""
import os
import struct

KINDS = (".mp4", ".mov", ".m4v")
SINCE_1904 = 2082844800


def boxes(data, start=0, end=None):
    """The parts of an MP4 file: (kind, first byte, last byte)."""
    end = len(data) if end is None else end
    while start + 8 <= end:
        size, kind = struct.unpack_from(">I4s", data, start)
        head = 8
        if size == 1 and start + 16 <= end:
            size, head = struct.unpack_from(">Q", data, start + 8)[0], 16
        elif size == 0:
            size = end - start
        if size < head or start + size > end:
            return
        yield kind, start + head, start + size
        start += size


def index(path):
    """The part of the file that describes the video. It may be at the very end, so skip over the pictures and sound."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        at = 0
        for _ in range(1000):
            f.seek(at)
            head = f.read(16)
            if len(head) < 8:
                break
            n, kind = struct.unpack_from(">I4s", head)
            skip = 8
            if n == 1 and len(head) == 16:
                n, skip = struct.unpack_from(">Q", head, 8)[0], 16
            elif n == 0:
                n = size - at
            if n < skip:
                break
            if kind == b"moov":
                if n > 64 * 1024 ** 2:
                    break
                f.seek(at + skip)
                return f.read(n - skip)
            at += n
    raise ValueError("Not a video")


def look_at(path):
    """{"ar": width / height as shown, "taken": unix time or 0, "secs": length}. ValueError when it is not a video."""
    try:
        data, taken, secs, ar = index(path), 0, 0, 0
        for kind, a, b in boxes(data):
            if kind == b"mvhd":
                made, scale, length = struct.unpack_from(">Q8xIQ" if data[a] else ">I4xII", data, a + 4)
                taken = made - SINCE_1904 if made > SINCE_1904 else 0
                secs = length / scale if scale else 0
            elif kind == b"trak" and not ar:
                parts = {k: (x, y) for k, x, y in boxes(data, a, b)}
                media = {k: x for k, x, y in boxes(data, *parts.get(b"mdia", (0, 0)))}
                if b"tkhd" not in parts or data[media.get(b"hdlr", -99) + 8:][:4] != b"vide":
                    continue
                x = parts[b"tkhd"][0]
                x += 52 if data[x] else 40                      # skip to how the picture is turned
                m = struct.unpack_from(">9i", data, x)
                w, h = (n / 65536 for n in struct.unpack_from(">II", data, x + 36))
                if w and h:
                    ar = h / w if abs(m[1]) > abs(m[0]) else w / h
    except (struct.error, IndexError, OverflowError):
        raise ValueError("Not a video") from None
    if not ar or not secs:
        raise ValueError("Not a video")
    return {"ar": round(ar, 3), "taken": int(taken), "secs": round(secs, 1)}
