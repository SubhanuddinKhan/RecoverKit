"""
Gap Carving for two-fragment PNG and JPEG files (in-order and out-of-order).
  python gap_carver.py carve disk.img     # recover files from a raw image
  python gap_carver.py demo               # build test images and measure results
Needs: numpy, opencv-python, scikit-image (demo only)
"""
import os, sys, time, zlib, struct, hashlib, tempfile
import numpy as np, cv2

B = 4096                      # block (cluster) size
MAXB = 160                    # largest search window, in blocks
SIG = {"png": (b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82"),
       "jpg": (b"\xff\xd8\xff", b"\xff\xd9")}

# ---------- validators ----------
def check_png(d):
    """Strict check: every chunk CRC, the zlib stream, IEND at the end."""
    p, idat = 8, []
    while p + 12 <= len(d):
        n = struct.unpack(">I", d[p:p+4])[0]
        end = p + 12 + n
        if end > len(d): return None
        if zlib.crc32(d[p+4:p+8+n]) != struct.unpack(">I", d[p+8+n:end])[0]:
            return None
        if d[p+4:p+8] == b"IDAT": idat.append(d[p+8:p+8+n])
        if d[p+4:p+8] == b"IEND":
            try: zlib.decompress(b"".join(idat))
            except zlib.error: return None
            return 0.0 if end == len(d) else None
        p = end
    return None

def check_jpg(d):
    """Decode with libjpeg. Reject if it warns. Return a seam score (lower = better)."""
    with tempfile.TemporaryFile() as log:
        old = os.dup(2); os.dup2(log.fileno(), 2)
        try: im = cv2.imdecode(np.frombuffer(d, np.uint8), cv2.IMREAD_COLOR)
        finally: os.dup2(old, 2); os.close(old)
        log.seek(0); warned = log.read()
    if im is None or warned: return None
    a = im.astype(np.int16)
    rows = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))   # change between pixel rows
    seam = rows[7::8]                                     # changes on 8x8 block borders
    return float(np.sort(seam)[-3:].mean() + 4 * seam.mean() / (rows.mean() + 1e-6))

CHECK = {"png": check_png, "jpg": check_jpg}

# ---------- carving ----------
def find(img, kind):
    head, foot = SIG[kind]
    heads = [i for i in range(len(img)//B) if img[i*B:i*B+len(head)] == head]
    foots, p = [], img.find(foot)
    while p != -1:
        foots.append(((p + len(foot) - 1)//B, p + len(foot)))   # (block, end byte)
        p = img.find(foot, p + 1)
    return heads, foots

def layouts(s1, e2, end, nblocks):
    """Yield (name, list_of_byte_ranges) candidates for one header/footer pair."""
    if e2 >= s1:                                   # footer after header
        yield "contiguous", [(s1*B, end)]
        span = e2 - s1 + 1
        if span > MAXB: return
        for g in range(1, span - 1):               # gap size (Garfinkel's loop)
            for e1 in range(s1, e2 - g):           # last block of fragment 1
                yield "in-order", [(s1*B, (e1+1)*B), ((e1+1+g)*B, end)]
    else:                                          # footer before header
        for extra in range(0, MAXB):               # total extra blocks tried
            for a in range(extra + 1):             # a: fragment 1, extra-a: fragment 2
                e1, s2 = s1 + a, e2 - (extra - a)
                if e1 < nblocks and s2 >= 0:
                    yield "out-of-order", [(s1*B, (e1+1)*B), (s2*B, end)]

def carve(img, kind):
    heads, foots = find(img, kind)
    results = []
    for s1 in heads:
        best, tried, t0 = None, 0, time.perf_counter()
        for e2, end in foots:
            for name, parts in layouts(s1, e2, end, len(img)//B):
                data = b"".join(img[a:b] for a, b in parts)
                tried += 1
                score = CHECK[kind](data)
                if score is None: continue
                if best is None or score < best["score"]:
                    best = dict(score=score, data=data, layout=name, parts=parts)
                if kind == "png" or name == "contiguous": break   # exact proof
            if best and (kind == "png" or best["layout"] == "contiguous"): break
        if best:
            best.update(tried=tried, secs=time.perf_counter()-t0, header=s1)
            results.append(best)
    return results

# ---------- experiments ----------
def make_image(data, layout, gap, filler, seed):
    rng = np.random.default_rng(seed)
    def junk(n):
        if filler == "text":
            return (b"This is an unrelated text document. " * (n*B//36 + 1))[:n*B]
        if filler == "jpeg":                      # hard case: middle of another JPEG
            other = cv2.imencode(".jpg", rng.integers(0, 256, (600, 800), np.uint8))[1].tobytes()
            return other[B:B*(n+1)]
        return rng.bytes(n*B).replace(b"\xff", b"\xfe")     # random, no markers
    blocks = [data[i:i+B].ljust(B, b"\0") for i in range(0, len(data), B)]
    cut = len(blocks)//2
    one, two = b"".join(blocks[:cut]), b"".join(blocks[cut:])
    mid = {"contiguous": one + two,
           "in-order": one + junk(gap) + two,
           "out-of-order": two + junk(gap) + one}[layout]
    return junk(3) + mid + junk(3)

def demo():
    from skimage import data as sk
    names = ["astronaut", "coffee", "chelsea", "rocket", "camera"]
    rows = []
    for kind in ("png", "jpg"):
        for n, name in enumerate(names):
            im = getattr(sk, name)()
            if im.ndim == 3: im = cv2.cvtColor(im, cv2.COLOR_RGB2BGR)
            im = cv2.resize(im, (640, 480))
            opt = [cv2.IMWRITE_JPEG_QUALITY, 92] if kind == "jpg" else []
            data = cv2.imencode("."+kind, im, opt)[1].tobytes()
            for layout in ("contiguous", "in-order", "out-of-order"):
                for gap in ([0] if layout == "contiguous" else [1, 4, 8]):
                    for filler in ("random", "text", "jpeg"):
                        img = make_image(data, layout, gap, filler, n*100+gap)
                        heads, foots = find(img, kind)
                        naive = any(e >= heads[0] and img[heads[0]*B:end] == data for e, end in foots)
                        t0 = time.perf_counter()
                        res = carve(img, kind)
                        t = time.perf_counter() - t0
                        ok = any(r["data"] == data for r in res)
                        wrong = bool(res) and not ok
                        rows.append((kind, name, layout, gap, filler, len(data), int(naive),
                                     int(ok), int(wrong), res[0]["tried"] if res else 0, round(t, 4)))
    with open("results.csv", "w") as f:
        f.write("type,image,layout,gap,filler,bytes,header_footer_ok,gap_carving_ok,wrong,candidates,seconds\n")
        for r in rows: f.write(",".join(map(str, r)) + "\n")
    for kind in ("png", "jpg"):
        for layout in ("contiguous", "in-order", "out-of-order"):
            s = [r for r in rows if r[0] == kind and r[2] == layout]
            print(kind, layout, "cases=%d naive=%d carved=%d wrong=%d cand=%.0f sec=%.3f" %
                  (len(s), sum(r[6] for r in s), sum(r[7] for r in s), sum(r[8] for r in s),
                   np.mean([r[9] for r in s]), np.mean([r[10] for r in s])))

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "carve":
        img = open(sys.argv[2], "rb").read()
        for kind in SIG:
            for r in carve(img, kind):
                out = f"recovered_block{r['header']}.{kind}"
                open(out, "wb").write(r["data"])
                print(out, r["layout"], "candidates:", r["tried"],
                      "sha256:", hashlib.sha256(r["data"]).hexdigest()[:16])
    elif len(sys.argv) == 2 and sys.argv[1] == "demo":
        demo()
    else:
        print(__doc__)
