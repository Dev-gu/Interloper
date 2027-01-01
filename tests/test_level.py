"""How a camera stood, from a made-up room: python tests/test_level.py (needs numpy)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon", "interloper", "ai"))
import level  # noqa: E402

bad, rng, W, H = 0, np.random.default_rng(2), 128, 72


def ok(t, what, more=""):
    global bad
    bad += not t
    print("ok " if t else "BAD", what, more)


def room(high, down, roll, zoom, noise=.01):
    """A floor and a wall 4 m ahead, as a depth network would see them: distances, and what is floor."""
    a, r = np.radians(down), np.radians(roll)
    n = np.array((-np.sin(r) * np.cos(a), np.cos(r) * np.cos(a), np.sin(a)))  # which way is down
    ahead = np.array((0, 0, 1.)) - n * n[2]
    ahead /= np.linalg.norm(ahead)
    x, y = np.meshgrid((np.arange(W) + .5) / W - .5, ((np.arange(H) + .5) / H - .5) * H / W)
    ray = np.stack([x / zoom, y / zoom, np.ones_like(x)], -1)
    f, w = ray @ n, ray @ ahead
    d = np.minimum(np.where(f > .01, high / np.maximum(f, .01), 99), np.where(w > .01, 4 / np.maximum(w, .01), 99))
    floor = (f > .01) & (high / np.maximum(f, .01) < 4 / np.maximum(w, .01))
    return d * (1 + rng.normal(0, noise, d.shape)) * level.TAUGHT / zoom, floor.astype(float)


for h, a, r, z in ((1.5, 20, 0, .75), (1.1, 5, 4, .75), (.3, 0, -3, .9), (1.7, 45, 8, .6), (2.2, 30, -12, 1.2)):
    d, g = room(h, a, r, z)
    q = level.together([level.fit(d, g, z, H / W, rng)])
    ok(abs(q["high"] - h) < .04 * h and abs(np.degrees(q["down"]) - a) < 1 and abs(np.degrees(q["roll"]) - r) < 1, "%.1f m, %d down, tipped %d" % (h, a, r), (q["high"], np.degrees(q["down"]).round(1), np.degrees(q["roll"]).round(1)))
d, g = room(1.5, 20, 0, .75)
t = d.copy()
t[40:60, 50:80] *= .6
q = level.together([level.fit(t, np.where(t < d, .9, g), .75, H / W, rng)])
ok(abs(q["high"] - 1.5) < .08, "a table taken for floor does no harm", q["high"])
ok(level.fit(d, g * 0, .75, H / W, rng) is None and level.together([None, None]) is None, "no floor, no answer")
ok(level.together([level.fit(d, g, .75, H / W, rng)] * 3 + [None])["sure"] > .9, "sure when the pictures agree")
print("TEST done,", bad, "bad")
