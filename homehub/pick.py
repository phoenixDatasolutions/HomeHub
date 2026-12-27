"""Which photos of a folder are not worth the wall: blurry, far too dark, a picture of a paper, or the same one again.
Only decides what the photo frame leaves out. Nothing is changed or deleted."""
import re

from PIL import Image, ImageFilter, ImageOps, ImageStat

BLURRY = 15                 # how much the edges differ. Sharp photos have 100 and more, clearly blurry ones less than 10
DARK = 28                   # of 255
BURST = 600                 # seconds. Photos taken after each other may be the same moment
PAPER = re.compile(r"receipt|invoice|statement|document|passport|cheque|boarding|voucher|payslip|_scan|rechnung|beleg|kassenbon|factuur|facture|factura|recibo", re.I)


def look(path):
    """What there is to see in a photo. It opens the whole picture, small, so this takes a moment."""
    with Image.open(path) as im:
        camera = bool(im.getexif().get(271))
        im.draft("RGB", (700, 700))
        im = ImageOps.exif_transpose(im).convert("L")
        im.thumbnail((512, 512))
        light = im.histogram()
        small = im.resize((9, 8), Image.BILINEAR).tobytes()
        alike = 0
        for y in range(8):
            for x in range(8):
                alike = alike << 1 | (small[y * 9 + x] > small[y * 9 + x + 1])
        edges = im.filter(ImageFilter.FIND_EDGES).crop((1, 1, max(2, im.width - 1), max(2, im.height - 1)))         # the filter leaves the border as it was
        return {"sharp": round(ImageStat.Stat(edges).var[0]), "light": round(ImageStat.Stat(im).mean[0]),
                "white": round(sum(light[226:]) / sum(light), 2), "alike": f"{alike:016x}", "camera": camera}


def poor(name, seen):
    return seen["sharp"] < BLURRY or seen["light"] < DARK or not seen["camera"] and (bool(PAPER.search(name)) or seen["white"] > .55 and seen["sharp"] > 40)


def doubles(photos):
    """photos: {id: (when it was taken, what look() said)}. All but the sharpest of each group of the same picture."""
    rows = sorted((when, id, int(seen["alike"], 16), seen["sharp"]) for id, (when, seen) in photos.items() if int(seen["alike"], 16) and seen["sharp"] > 5)
    group, exact = {}, {}

    def first(id):
        while group.get(id, id) != id:
            id = group[id]
        return id
    for i, (when, id, alike, _) in enumerate(rows):
        same = [exact.setdefault(alike, id)]
        for j in range(i - 1, -1, -1):
            if not when or when - rows[j][0] > BURST:
                break
            if bin(alike ^ rows[j][2]).count("1") <= 6:
                same.append(rows[j][1])
        for other in same:
            if first(other) != first(id):
                group[first(id)] = first(other)
    best = {}
    for _, id, _, sharp in rows:
        best[first(id)] = max(best.get(first(id), (0, "")), (sharp, id))
    return {id for _, id, _, _ in rows if best[first(id)][1] != id}
