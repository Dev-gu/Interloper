# blender -b --factory-startup -P tests/test_feet.py : the body that throws the shadow has whole feet, and bodies from older files get them when the file opens
import os, sys
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon"))
import interloper
from interloper import person
bpy.ops.wm.read_factory_settings(use_empty=True)
interloper.register()
s, bad = bpy.context.scene, 0


def check(what, good, more=""):
    global bad
    bad += not good
    print("TEST", "ok  " if good else "FAIL", what, more, flush=True)


def standing(turn=0., lift=0.):
    """The 74 points of somebody who stands at (0, 2), the right foot lifted."""
    P = np.zeros((74, 3))
    for x, sh, el, wr, hip, kn, an, big, small, heel, hand in ((.1, 5, 7, 62, 9, 11, 13, 15, 16, 17, 42), (-.1, 6, 8, 41, 10, 12, 14, 18, 19, 20, 21)):
        o, up = np.sign(x), lift if x < 0 else 0
        P[[sh, el, wr]] = (o * .19, 0, 1.42), (o * .24, .02, 1.12), (o * .25, -.04, .86)
        P[hand:hand + 20] = [(o * (.25 + .01 * (i // 4)), -.05 - .012 * (i // 4), .70 + .03 * (i % 4)) for i in range(20)]
        P[[hip, kn, an]] = (x, 0, .92), (x, -.02, .49 + up), (x, .02, .09 + up)
        P[[big, small, heel]] = (x - o * .012, -.17, .02 + up), (x + o * .055, -.145, .02 + up), (x, .06, .03 + up)
    P[:5] = (0, -.1, 1.6), (.03, -.08, 1.63), (-.03, -.08, 1.63), (.07, 0, 1.6), (-.07, 0, 1.6)
    P[70:] = P[[9, 10]].mean(0), P[[5, 6]].mean(0), P[[3, 4]].mean(0), P[[5, 6, 9, 10]].mean(0)
    c, n = np.cos(turn), np.sin(turn)
    return P @ np.array([[c, n, 0], [-n, c, 0], [0, 0, 1]]) + (0, 2, 0)


N = 6
P = np.float32([standing(.5 * k, .05 * k) for k in range(N)])
P[3] = 0, 0, -60  # nobody there
place, cam = bpy.data.objects.new("place", None), bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
who = bpy.data.objects.new("somebody", bpy.data.meshes.new("somebody"))
for o in (place, cam, who):
    s.collection.objects.link(o)
cam.parent, who.parent = place, cam
s.frame_end = N


def points(o, k):
    s.frame_set(k + 1)
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    return np.array([v.co for v in e.vertices])


FEET = (15, 16, 17), (18, 19, 20)


def whole(o, k):
    """Share of the way across the front of both feet, from toe to toe, that has the foot over it."""
    s.frame_set(k + 1)
    tree, hit = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get()), []
    for big, small, heel in FEET:
        for at in (.6, .75, .9):
            for t in np.linspace(0, 1, 25):
                q = P[k, heel] + (P[k, big] + (P[k, small] - P[k, big]) * t - P[k, heel]) * at
                hit.append(tree.ray_cast(Vector(q) - Vector((0, 0, .3)), Vector((0, 0, 1)), .6)[0] is not None)
    return float(np.mean(hit))


b = person.limbed(P, s, cam, "New", who)
seen = [k for k in range(N) if k != 3]
r = [round(whole(b, k), 2) for k in seen]
check("each foot is one piece", min(r) > .97, r)
V = points(b, 0)
for (big, small, heel), x in zip(FEET, (.1, -.1)):
    on = V[(V[:, 2] < .05) & (np.sign(V[:, 0]) == np.sign(x))]
    w, l = np.ptp(on[:, 0]), np.ptp(on[:, 1])
    check("as wide and as long as a foot is", .07 < w < .13 and .2 < l < .32, "%.3f x %.3f m" % (w, l))
check("nothing goes into the floor, and it stands on it", 0 <= V[:, 2].min() < .01, round(float(V[:, 2].min()), 4))
tops = []
for big, small, heel in FEET:  # the instep is above the sole on the left and on the right foot
    m = (P[0, big] + P[0, heel]) / 2
    near = V[(np.hypot(*(V[:, :2] - m[:2]).T) < .05)]
    tops.append(float(near[near[:, 2] < .12][:, 2].max()))
check("both feet are the right way up", min(tops) > .04 and abs(tops[0] - tops[1]) < .01, [round(t, 3) for t in tops])
check("whoever is not there lies far below", points(b, 3)[:, 2].max() < -30)

# a file from an older version: two thin halves for each foot
new = person.flesh


def old():
    A, F = new()
    n = [i for i, a in enumerate(A) if not (a[0] in (17, 20) and a[2] in (15, 18))]
    to = {i: j for j, i in enumerate(n)}
    A, F = A[n], [tuple(to[i] for i in f) for f in F if f[0] in to]
    for big, small, heel in FEET:
        for toe in (big, small):
            at = len(A)
            A = np.concatenate([A, [(heel, toe, big, small, t, 0, .02 * np.cos(w), .02 * np.sin(w)) for t in (0, 1) for w in np.arange(8) / 8 * 2 * np.pi]])
            F += [(at + i, at + (i + 1) % 8, at + 8 + (i + 1) % 8, at + 8 + i) for i in range(8)]
    return A, F


person.flesh = old
a = person.limbed(P, s, cam, "Old", who)
person.flesh = new
del a.data["foot"]
a.location, a["mine"] = (0, 0, 0), 5
mat = a.data.materials[0]
check("the old feet had a gap", whole(a, 0) < .9, round(whole(a, 0), 2))
interloper.opened()
check("an older file gets whole feet when it opens", whole(a, 0) > .97, round(whole(a, 0), 2))
off = [float(np.abs(points(a, k) - points(b, k)).max()) if len(points(a, k)) == len(points(b, k)) else 9. for k in range(N)]
check("and is exactly like a new one in every picture", max(off) < 1e-5, max(off))
check("the material and what was set on it stay", list(a.data.materials) == [mat] and a["mine"] == 5)
check("only once", not person.refoot(a))
a.data["foot"] = 1
a.modifiers[0].node_group.nodes.clear()
check("a body somebody rebuilt is left alone", not person.refoot(a))
plain = bpy.data.objects.new("plain", bpy.data.meshes.new("plain"))
plain["interloper_body"] = who
check("the simple standing body is left alone", not person.refoot(plain))
print("TEST done,", bad, "bad")
