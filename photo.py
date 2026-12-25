"""Copy-move check: find one area of a photo that was copied to another place."""
import cv2, numpy as np

def check(path, out="marked.png"):
    im = cv2.imread(path)
    if im is None: raise ValueError("cannot open this picture")
    s = min(1.0, 1600 / max(im.shape[:2]))
    im = cv2.resize(im, None, fx=s, fy=s)
    kp, des = cv2.SIFT_create().detectAndCompute(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), None)
    if des is None or len(kp) < 10: return 0, None
    src, dst = [], []
    for m in cv2.BFMatcher().knnMatch(des, des, k=3):
        if len(m) < 3: continue
        a, b = m[1], m[2]                          # m[0] is the point itself
        p, q = np.array(kp[a.queryIdx].pt), np.array(kp[a.trainIdx].pt)
        if a.distance < 0.6 * b.distance and np.linalg.norm(p - q) > 40:
            src.append(p); dst.append(q)
    if len(src) < 8: return 0, None
    src, dst = np.float32(src), np.float32(dst)
    _, keep = cv2.estimateAffinePartial2D(src, dst, ransacReprojThreshold=4)
    n = int(keep.sum()) if keep is not None else 0
    if n < 8: return 0, None
    for p, q, k in zip(src, dst, keep.ravel()):
        if k:
            p, q = tuple(map(int, p)), tuple(map(int, q))
            cv2.line(im, p, q, (0, 255, 255), 1)
            cv2.circle(im, p, 4, (0, 0, 255), -1); cv2.circle(im, q, 4, (255, 0, 0), -1)
    cv2.imwrite(out, im)
    return n, out
