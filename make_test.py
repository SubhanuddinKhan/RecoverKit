"""Make test files with known answers.  Run:  python make_test.py"""
import struct, hashlib, os
import numpy as np, cv2
from skimage import data as sk
import gap_carver

os.makedirs("test_data", exist_ok=True); os.chdir("test_data")
CL = 4096
def jpg(im): return cv2.imencode(".jpg", cv2.resize(im, (640, 480)), [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
a = jpg(cv2.cvtColor(sk.astronaut(), cv2.COLOR_RGB2BGR))
b = jpg(cv2.cvtColor(sk.coffee(), cv2.COLOR_RGB2BGR))

# FAT32 image with two deleted photos (folder entries stay, FAT chains are cleared)
boot = bytearray(512)
struct.pack_into("<HBHB", boot, 11, 512, 8, 32, 2)
struct.pack_into("<IHHI", boot, 36, 8, 0, 0, 2)
boot[82:90] = b"FAT32   "; boot[510:512] = b"\x55\xaa"
img = bytearray(1024 * CL); img[:512] = boot
data_at, fat_at = (32 + 16) * 512, 32 * 512
struct.pack_into("<III", img, fat_at, 0x0FFFFFF8, 0x0FFFFFFF, 0x0FFFFFFF)
cluster = 3
for i, (name, d) in enumerate([(b"PHOTO1  JPG", a), (b"PHOTO2  JPG", b)]):
    entry = bytearray(32); entry[:11] = b"\xe5" + name[1:]; entry[11] = 0x20
    struct.pack_into("<H", entry, 26, cluster); struct.pack_into("<I", entry, 28, len(d))
    img[data_at + 32*i: data_at + 32*i + 32] = entry
    at = data_at + (cluster - 2) * CL; img[at:at+len(d)] = d
    cluster += -(-len(d) // CL)
open("fat32_test.img", "wb").write(img)

# fragmented files: gap and out-of-order
open("gap.img", "wb").write(gap_carver.make_image(a, "in-order", 4, "text", 1))
open("reversed.img", "wb").write(gap_carver.make_image(b, "out-of-order", 4, "random", 2))

# photo and a copy-move forgery of it
im = cv2.cvtColor(sk.astronaut(), cv2.COLOR_RGB2BGR)
cv2.imwrite("original.jpg", im)
im[330:470, 360:500] = im[60:200, 160:300]
cv2.imwrite("forged.jpg", im)

with open("answers.txt", "w") as f:
    for n, d in (("PHOTO1 / gap.img", a), ("PHOTO2 / reversed.img", b)):
        f.write(f"{n}: {hashlib.sha256(d).hexdigest()}\n")
print("test files are in the test_data folder")
