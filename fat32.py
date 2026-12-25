"""Small FAT32 reader: list and recover files (root folder, short 8.3 names)."""
import struct

class Fat32:
    def __init__(self, img):
        bps, spc, res, nfat = struct.unpack_from("<HBHB", img, 11)
        if bps not in (512, 1024, 2048, 4096) or img[82:87] != b"FAT32":
            raise ValueError("this is not a FAT32 volume image")
        fatsz, _, _, root = struct.unpack_from("<IHHI", img, 36)
        self.img, self.size = img, bps * spc
        self.fat_at = res * bps
        self.data_at = (res + nfat * fatsz) * bps
        self.root = root

    def fat(self, c):
        return struct.unpack_from("<I", self.img, self.fat_at + 4*c)[0] & 0x0FFFFFFF

    def cluster(self, c):
        at = self.data_at + (c - 2) * self.size
        return self.img[at:at + self.size]

    def chain(self, c):
        seen = []
        while 2 <= c < 0x0FFFFFF7 and c not in seen:
            seen.append(c); c = self.fat(c)
        return seen

    def files(self):
        for c in self.chain(self.root):
            block = self.cluster(c)
            for i in range(0, len(block), 32):
                e = block[i:i+32]
                if not e or e[0] == 0: return
                if e[11] & 0x18 or e[11] == 0x0F: continue   # folder, label, long name
                deleted = e[0] == 0xE5
                base = (b"_" + e[1:8] if deleted else e[0:8]).decode("latin1").rstrip()
                ext = e[8:11].decode("latin1").rstrip()
                hi, lo, size = struct.unpack_from("<H", e, 20)[0], *struct.unpack_from("<HI", e, 26)
                yield dict(name=base + ("." + ext if ext else ""), deleted=deleted,
                           start=(hi << 16) | lo, size=size)

    def recover(self, f):
        """Return (data, note). A deleted file has no FAT chain, so clusters are assumed in a row."""
        need = -(-f["size"] // self.size)
        run = list(range(f["start"], f["start"] + need)) if f["deleted"] else self.chain(f["start"])
        data = b"".join(self.cluster(c) for c in run)[:f["size"]]
        used = sum(1 for c in run if self.fat(c)) if f["deleted"] else 0
        note = f"WARNING: {used} cluster(s) used again, file may be damaged" if used else "ok"
        return data, note
