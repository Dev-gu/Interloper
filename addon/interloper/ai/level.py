"""How a camera stood that did not move: how high over the floor, how far it looked down, and whether it was tipped to the side.

Runs by itself, with Blender's own Python: level.py <AI folder> <clip> <out folder> <zoom in picture widths>
A depth network says how far away everything is, in metres, and another one which pixels show the floor. The floor is the plane those lie on.
Writes level.json: {"high": metres, "down": radians, "roll": radians, "sure": 0..1}
"""
import json
import os
import sys
import time

import numpy as np

TAUGHT = 886.81 / 1024  # the lens of the made-up rooms (Hypersim) the depth network learned metres from: with another lens everything seems that much nearer or farther
SIZE = 128  # points across, more say nothing new
FLOORS = {87, 90, 97, 98, 100, 102, 105, 122, 123, 125, 126, 132}  # wood, gravel, playing field, rails, road, sand, snow, other floors, pavement, grass, earth, rugs: COCO panoptic


def points(d, zoom, tall):
    """Distances straight ahead become spots before the camera: right, down, ahead."""
    h, w = d.shape
    x, y = np.meshgrid((np.arange(w) + .5) / w - .5, ((np.arange(h) + .5) / h - .5) * tall)
    return np.stack([x / zoom * d, y / zoom * d, d], -1).reshape(-1, 3)


def fit(d, floor, zoom, tall, rng, tries=2000):
    """The floor in one picture: (which way is down, how high the camera is over it, share of the picture that lies on it), or None. floor: how surely each point is floor."""
    P = points(d * zoom / TAUGHT, zoom, tall)
    P = P[np.isfinite(P).all(1) & (P[:, 2] > .2) & (P[:, 2] < 15) & (floor.ravel() > .5)]
    if len(P) < .02 * d.size:
        return None
    Q = P[rng.integers(0, len(P), (tries, 3))]
    n = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0])
    size = np.linalg.norm(n, axis=1)
    n = n[size > 1e-4] / size[size > 1e-4, None]
    a = Q[size > 1e-4, 0]
    n *= np.where(n[:, 1:2] < 0, -1, 1)
    h = (n * a).sum(1)
    ok = (n[:, 1] > .42) & (abs(n[:, 0]) < .35 * np.hypot(n[:, 1], n[:, 2])) & (h > .03) & (h < 4)  # looks down by 65 degrees at most, tipped by 20
    n, h = n[ok], h[ok]
    if not len(n):
        return None
    S = P[rng.permutation(len(P))[:2500]]
    far = S @ n.T - h  # how far below the plane
    near = .012 + .02 * S[:, 2:3]
    score = (abs(far) < near).mean(0) - .5 * (far > 2.5 * near).mean(0)  # things lie on a floor, hardly anything below it
    i = int(np.argmax(score))
    n, h = n[i], h[i]
    for _ in range(8):  # all that lies on it says exactly where it is
        r = P @ n - h
        w = 1 / (1 + (r / (.012 + .012 * P[:, 2])) ** 2) ** 2 / P[:, 2] * (abs(r) < .05 + .04 * P[:, 2])
        c = (P * w[:, None]).sum(0) / w.sum()
        v = np.linalg.eigh(((P - c) * w[:, None]).T @ (P - c))[1][:, 0]
        n = v if v @ n > 0 else -v
        h = n @ c
    on = (abs(P @ n - h) < .012 + .02 * P[:, 2]).sum() / d.size
    return (n, h, on) if on > .015 and h > .03 else None


def together(fits):
    """All pictures of a camera that did not move say the same, so the middle one counts."""
    fits = [f for f in fits if f]
    if not fits:
        return None
    N, H, S = (np.array([f[i] for f in fits]) for i in range(3))
    n = np.median(N, 0)
    n /= np.linalg.norm(n)
    apart = np.median(np.degrees(np.arccos(np.clip(N @ n, -1, 1))))
    return {"high": round(float(np.median(H)), 3), "down": round(float(np.arctan2(n[2], np.hypot(n[0], n[1]))), 4), "roll": round(float(np.arctan2(-n[0], n[1])), 4),
            "sure": round(float(np.clip(np.median(S) / .15, 0, 1) * np.clip(1.5 - apart / 4, 0, 1)), 2)}


def frames(clip, many):
    """Pictures spread over the clip."""
    import cv2
    c = cv2.VideoCapture(clip)
    n = int(c.get(cv2.CAP_PROP_FRAME_COUNT))
    for k in np.unique(np.linspace(0, max(0, n - 1), many + 2).astype(int)[1:-1] if n > many else np.arange(max(1, n))):
        c.set(cv2.CAP_PROP_POS_FRAMES, int(k))
        ok, f = c.read()
        if ok:
            yield int(k), f
    c.release()


def measure(root):
    """The depth network of the cutout, as a function from a picture to metres."""
    import cv2
    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    dev, at = "cuda" if torch.cuda.is_available() else "cpu", os.path.join(root, "models", "depth")
    if dev == "cpu":
        torch.set_num_threads(max(2, (os.cpu_count() or 4) // 3))
    pr, m = AutoImageProcessor.from_pretrained(at), AutoModelForDepthEstimation.from_pretrained(at, torch_dtype=torch.float16 if dev == "cuda" else torch.float32).to(dev).eval()

    def one(f):
        x = pr(images=f[..., ::-1].copy(), return_tensors="pt").to(dev)
        with torch.no_grad():
            d = m(pixel_values=x["pixel_values"].to(m.dtype)).predicted_depth[0].float().cpu().numpy()
        return cv2.resize(d, (SIZE, max(8, round(SIZE * f.shape[0] / f.shape[1]))), interpolation=cv2.INTER_AREA)
    return one


def ground(root):
    """Which points are floor, as a function from a picture to 0..1."""
    import cv2
    import torch
    from transformers import AutoModelForUniversalSegmentation
    dev, size = "cuda" if torch.cuda.is_available() else "cpu", 640
    m = AutoModelForUniversalSegmentation.from_pretrained(os.path.join(root, "models", "people")).to(dev).eval()
    off, by = np.float32((.485, .456, .406)), np.float32((.229, .224, .225))

    def one(f):
        h, w = f.shape[:2]
        z = size / max(h, w)
        a = np.zeros((size, size, 3), np.float32)
        a[:round(h * z), :round(w * z)] = (cv2.resize(f, (round(w * z), round(h * z)), interpolation=cv2.INTER_AREA)[..., ::-1].astype(np.float32) / 255 - off) / by
        with torch.no_grad():
            y = m(pixel_values=torch.from_numpy(a).permute(2, 0, 1)[None].to(dev))
        what, where = y.class_queries_logits.float().softmax(-1)[0, :, :-1], y.masks_queries_logits.float().sigmoid()[0]
        q = where.shape[1:]
        where = where[:, :max(1, round(q[0] * h * z / size)), :max(1, round(q[1] * w * z / size))]
        ids = sorted(FLOORS)
        rest = [i for i in range(what.shape[1]) if i not in FLOORS]
        yes = (what[:, ids].sum(1)[:, None, None] * where).sum(0)
        no = (what[:, rest].sum(1)[:, None, None] * where).sum(0)
        return cv2.resize((yes / (yes + no).clamp(min=.15)).cpu().numpy(), (SIZE, max(8, round(SIZE * h / w))), interpolation=cv2.INTER_AREA)
    return one


def main(root, clip, out, zoom, many=7):
    def say(text, share, **more):
        tmp = os.path.join(out, "progress.tmp")
        with open(tmp, "w", encoding="utf8") as f:
            json.dump({"text": text, "share": share, **more}, f)
        for _ in range(20):
            try:
                os.replace(tmp, os.path.join(out, "progress.json"))
                break
            except PermissionError:  # the add-on is reading it right now
                time.sleep(.05)
    say("Looking for the floor", .05)
    one, two, rng, got = measure(root), ground(root), np.random.default_rng(1), []
    for i, (_, f) in enumerate(frames(clip, many)):
        got.append(fit(one(f), two(f), zoom, f.shape[0] / f.shape[1], rng))
        say("Looking for the floor", .2 + .8 * (i + 1) / many)
    r = together(got)
    if r is None:
        r = {"sure": 0}
    with open(os.path.join(out, "level.json"), "w", encoding="utf8") as f:
        json.dump(r, f)
    say("Ready", 1, done=True)


if __name__ == "__main__":
    sys.path[:0] = [os.path.join(sys.argv[1], "python")]
    main(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]))
