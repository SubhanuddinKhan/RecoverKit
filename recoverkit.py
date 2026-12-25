"""RecoverKit - a small digital forensics tool.  Run:  python recoverkit.py"""
import os, hashlib, datetime
import gap_carver, fat32, photo, usblog

OUT = "case_output"

def log(text):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "case_log.txt"), "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n")

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""): h.update(block)
    return h.hexdigest()

def save(name, data):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with open(p, "wb") as f: f.write(data)
    return p

def do_hash(path):
    h = sha256(path); print("SHA-256:", h); log(f"HASH {path} {h}")

def do_recover(path):
    with open(path, "rb") as f: img = f.read()
    vol = fat32.Fat32(img)
    for n, item in enumerate(x for x in vol.files() if x["deleted"] and x["size"]):
        data, note = vol.recover(item)
        p = save(f"deleted{n}_{os.path.basename(item['name'])}", data)
        print(f"{item['name']:14} {item['size']:8} bytes  {note}  -> {p}")
        log(f"RECOVER {item['name']} {note} {hashlib.sha256(data).hexdigest()}")

def do_carve(path):
    with open(path, "rb") as f: img = f.read()
    found = 0
    for kind in gap_carver.SIG:
        for r in gap_carver.carve(img, kind):
            p = save(f"carved_block{r['header']}.{kind}", r["data"])
            print(f"{p}  layout={r['layout']}  tests={r['tried']}")
            log(f"CARVE {p} {r['layout']} {hashlib.sha256(r['data']).hexdigest()}")
            found += 1
    print(found, "file(s) recovered")

def do_photo(path):
    os.makedirs(OUT, exist_ok=True)
    n, out = photo.check(path, os.path.join(OUT, "marked.png"))
    msg = f"SUSPICIOUS: {n} matching points, see {out}" if n else "no copied area found (this does not prove it is real)"
    print(msg); log(f"PHOTO {path} {msg}")

def do_usb(path):
    rows = usblog.read(path)
    for r in rows: print("  ".join(r.values()))
    print(len(rows), "USB record(s)"); log(f"USB {path} {len(rows)} records")

MENU = {"1": ("Hash a file", do_hash), "2": ("Recover deleted files (FAT32 image)", do_recover),
        "3": ("Carve fragmented JPEG/PNG", do_carve), "4": ("Check a photo for copied areas", do_photo),
        "5": ("Read USB log (XML)", do_usb)}

def main():
    while True:
        print("\n=== RecoverKit ===")
        for k, (label, _) in MENU.items(): print(f"{k}. {label}")
        choice = input("Choose 1-5 (0 = exit): ").strip()
        if choice == "0": break
        if choice not in MENU: continue
        path = input("File path: ").strip().strip('"')
        try:
            before = sha256(path)
            MENU[choice][1](path)
            print("Evidence unchanged:", sha256(path) == before)
        except Exception as e:
            print("Error:", e)

if __name__ == "__main__":
    main()
