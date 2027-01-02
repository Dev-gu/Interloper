"""Reads what the CamTrack AR app saves: a video, and a file that says where the phone was and how it was held for every picture.

The format was made for HitFilm; how to read it was learned from the importer FXhome published (GPL 3)."""
import math
import os
import xml.etree.ElementTree as ET
import zipfile

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

from .common import bags

UNIT = 2.8352 / 1000  # the file counts in points of a screen
TURN = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # y up to z up
VIDEO = (".mp4", ".mov", ".m4v")


def find(path, into):
    """The track and the video in a folder, a zip, or beside the file that was picked. The track is None for a video that has none."""
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                n = os.path.basename(i.filename)
                if n.lower().endswith(VIDEO + (".hfcs",)) and not n.startswith("."):  # only these, and never outside the folder
                    os.makedirs(into, exist_ok=True)
                    there = os.path.join(into, n)
                    if os.path.exists(there) and os.path.getsize(there) == i.file_size:  # unpacked before
                        continue
                    with z.open(i) as a, open(there, "wb") as b:
                        while chunk := a.read(1 << 20):
                            b.write(chunk)
        path = into
    if not os.path.exists(path):
        raise ValueError("There is no such file, or no video in it: " + os.path.basename(path))
    if path.lower().endswith(VIDEO):  # only a track that was written for this very video
        d = os.path.dirname(path)
        for f in sorted(os.listdir(d)):
            if f.lower().endswith(".hfcs") and os.path.normcase(meant(os.path.join(d, f))) == os.path.normcase(os.path.basename(path)):
                return os.path.join(d, f), path
        return None, path
    track, some = path if path.lower().endswith(".hfcs") else None, None
    for root, _, files in os.walk(path if os.path.isdir(path) else os.path.dirname(path)):
        for f in sorted(files):
            if track is None and f.lower().endswith(".hfcs"):
                track = os.path.join(root, f)
            if some is None and f.lower().endswith(VIDEO):
                some = os.path.join(root, f)
        if track:
            break
    if not track:
        if some:
            return None, some
        raise ValueError("No video there. Pick the zip or the folder CamTrack AR exports, or a video")
    near = [f for f in sorted(os.listdir(os.path.dirname(track))) if f.lower().endswith(VIDEO)]
    if not near:
        raise ValueError("The video is missing beside " + os.path.basename(track))
    return track, os.path.join(os.path.dirname(track), next((n for n in near if n == meant(track)), near[0]))


def meant(track):
    """The name of the video a track was written for."""
    try:
        return os.path.basename((ET.parse(track).getroot().findtext(".//MediaAsset/Filename") or "").replace("\\", "/"))
    except ET.ParseError:
        return ""


def keys(prop, read):
    out = [(float(k.get("Time")) / 1000, read(k.find("Value"))) for k in prop.findall("Animation/Key") if k.find("Value") is not None]
    return out or [(0., read(prop.find("Static") if prop.find("Static") is not None else prop.find("Default")))]


def xyz(e):
    return [float(e[0].get(a)) for a in "XYZ"]


class Way:
    """How a camera moved: place, turn and zoom for every picture of a video."""
    glass = None  # how the lens is shifted and bends the picture, see straight

    def __init__(self, fps, pos, rot, zoom, frames, w, floor=0.):
        self.fps, self.pos, self.rot, self.zoom, self.frames, self.w, self.floor, self.length = fps, pos, rot, zoom, frames, w, floor, frames / fps

    def at(self, t):
        """Where the camera is t seconds in: place, turn, and how far it is zoomed (in picture widths)."""
        n = len(self.pos)
        x = min(max(t * self.fps, 0), n - 1)
        i = min(int(x), max(0, n - 2))
        f = x - i
        j = min(i + 1, n - 1)
        z = lambda k: self.zoom[min(k, len(self.zoom) - 1)]
        return self.pos[i].lerp(self.pos[j], f), self.rot[min(i, len(self.rot) - 1)].slerp(self.rot[min(j, len(self.rot) - 1)], f), (z(i) * (1 - f) + z(j) * f) / self.w


class Track(Way):
    def __init__(self, path):
        r = ET.parse(path).getroot()
        a = r.find(".//AudioVideoSettings")
        self.w, self.h = int(a.findtext("Width")), int(a.findtext("Height"))
        self.fps, self.frames = float(a.findtext("FrameRate")), int(a.findtext("FrameCount"))
        p = r.find(".//CameraLayer//PropertyManager")
        pos, rot, zoom = keys(p.find("position"), xyz), keys(p.find("orientation"), xyz), keys(p.find("zoom"), lambda e: float(e[0].text))
        self.t = np.array([k[0] for k in pos])
        # the times in the file are whole milliseconds; the pictures follow each other evenly
        if len(pos) > 2:
            self.t = np.arange(len(pos)) / self.fps
        self.pos = [TURN.to_3x3() @ (Vector(k[1]) * UNIT) for k in pos]
        q = []
        for _, e in rot:
            m = TURN @ Euler([-math.radians(v) for v in e], "ZYX").to_matrix().to_4x4()
            n = m.to_quaternion()
            if q and q[-1].dot(n) < 0:
                n.negate()
            q.append(n)
        self.rot, self.zoom = q, [k[1] for k in zoom]
        self.anchors = [TURN.to_3x3() @ (Vector(xyz(e)) * UNIT) for e in r.findall(".//PointLayer//PropertyManager/position/Default")]
        self.floor = float(np.median([a.z for a in self.anchors])) if self.anchors else 0.
        self.length = self.frames / self.fps


def still(fps, frames, size, high, down, roll, lens):
    """A camera that stood still."""
    return Way(fps, [Vector((0, 0, high))], [tilted(down, roll)], [zoomed(lens, *size) * size[0]], frames, size[0])


def zoomed(lens, w, h):
    """Picture widths of a lens as phones and photo cameras give it. Their pictures have the shape 4 to 3, and a video uses the whole long side."""
    return lens / (43.27 * .8) * max(w, h) / w


def tilted(down, roll):
    return Euler((math.pi / 2 - down, 0, 0)).to_quaternion() @ Quaternion((0, 0, 1), roll)


def stand(cam, start, frames, high, down, roll, zoom):
    """A camera that stood still gets another place over the floor, tilt and lens."""
    n = max(2, frames)
    curves(cam, "location", np.tile((0., 0., high), (n, 1)), start)
    curves(cam, "rotation_quaternion", np.tile(tuple(tilted(down, roll)), (n, 1)), start)
    curves(cam.data, "lens", np.full((n, 1), 36 * zoom), start)
    if "lifted" in cam:
        del cam["lifted"]


def copied(scene, cam, frames, floor, start, clip=None):
    """The way of a camera that is in the scene already, one picture of the scene for each of the video, which begins at picture start. Also where the handle of the shot has to be, so that the copy runs exactly over the first.
    clip: what it was tracked with, which knows how the lens bends the picture."""
    r, now, P, R, Z = scene.render, scene.frame_current, [], [], []
    w, h = r.resolution_x * r.pixel_aspect_x, r.resolution_y * r.pixel_aspect_y
    if cam.data.type != "PERSP":
        raise ValueError("The camera of the scene has to be a perspective one")
    try:
        for k in range(frames):
            scene.frame_set(start + k)
            e = cam.evaluated_get(bpy.context.evaluated_depsgraph_get())
            p, q, _ = e.matrix_world.decompose()
            if R and R[-1].dot(q) < 0:
                q.negate()
            d = e.data
            upright = d.sensor_fit == "VERTICAL"
            side = h if upright or d.sensor_fit == "AUTO" and h > w else w  # the side the sensor is fitted to
            P.append(p)
            R.append(q)
            Z.append(d.lens / (d.sensor_height if upright else d.sensor_width) * side)
            if k == 0:
                shift = [d.shift_x * side / w, d.shift_y * side / w]
    finally:
        scene.frame_set(now)
    t = Way(r.fps / r.fps_base, P, R, Z, frames, w, floor)
    t.glass = shift + (bend(clip) if clip else [0., 0., 0.])
    return t, Matrix.Translation((P[0].x, P[0].y, floor))


# ---- footage that was tracked with something else: which clip it is, and how its lens bends the picture ----
def behind(scene, cam):
    """The clip that belongs to a camera, whichever tool tracked it: behind the camera, in its solver, or the scene's own."""
    clips = [(scene.active_clip if b.use_camera_clip else b.clip) for b in cam.data.background_images if b.source == "MOVIE_CLIP"]
    files = [same(bpy.path.abspath(b.image.filepath)) for b in cam.data.background_images if b.source == "IMAGE" and b.image]
    clips += [c for c in bpy.data.movieclips if same(bpy.path.abspath(c.filepath)) in files]
    clips += [scene.active_clip if c.use_active_clip else c.clip for c in cam.constraints if c.type == "CAMERA_SOLVER"]
    clips += [scene.active_clip] + (list(bpy.data.movieclips) if len(bpy.data.movieclips) == 1 else [])
    return next((c for c in clips if c), None)


def same(path):
    return os.path.normcase(os.path.abspath(path))


def first(clip):
    """The picture of the timeline that shows the first one of the file."""
    return clip.frame_start - clip.frame_offset


def bend(clip):
    """What the lens does to straight lines, as a, b, c: a spot r picture widths from the middle belongs 1 + a r^2 + b r^4 + c r^6 times as far out. Blender has four ways to write a lens down, this one works for all."""
    c, (w, h) = clip.tracking.camera, clip.size
    if not w or not h:
        return [0., 0., 0.]
    f, most, kind = c.focal_length_pixels / w, .55 * math.hypot(1, h / w), c.distortion_model
    if kind == "NUKE":  # from the filmed picture to the straight one
        k = c.nuke_k1, c.nuke_k2
        seen = np.linspace(0, most, 400)[1:]
        r = (seen / (.5 * max(w, h) / w)) ** 2
        true = seen / np.maximum(1 + k[0] * r + k[1] * r * r, .05)
    else:  # from the straight one to the filmed one
        true = np.linspace(0, 3 * most, 3000)[1:]
        r = (true / f) ** 2
        if kind == "DIVISION":
            k = c.division_k1, c.division_k2
            seen = true / np.maximum(1 + r * (k[0] + r * k[1]), .05)
        else:
            k = (c.brown_k1, c.brown_k2, c.brown_k3, c.brown_k4) if kind == "BROWN" else (c.k1, c.k2, c.k3, 0)
            seen = true * (1 + r * (k[0] + r * (k[1] + r * (k[2] + r * k[3]))))
        end = np.argmax(np.diff(seen) <= 0) if (np.diff(seen) <= 0).any() else len(seen)  # beyond it the formula folds the picture back
        end = min(int(end), int(np.searchsorted(np.maximum.accumulate(seen), most)) + 1)
        true, seen = true[:end], seen[:end]
    if len(seen) < 8 or not any(k):
        return [0., 0., 0.]
    return [float(v) for v in np.linalg.lstsq(np.stack([seen ** 3, seen ** 5, seen ** 7], 1), true - seen, rcond=None)[0]]


def straight(lens, x, y):
    """From a spot in the filmed picture (picture widths from its middle, up is up) to where it would be without the bend, measured from where the lens points. lens: shift to the side and up, a, b, c."""
    x, y = x + lens[0], y + lens[1]
    r = x * x + y * y
    m = 1 + r * (lens[2] + r * (lens[3] + r * lens[4]))
    return x * m, y * m


def bent(lens, x, y):
    """The way back."""
    u, v = x, y
    for _ in range(25):
        r = u * u + v * v
        m = 1 + r * (lens[2] + r * (lens[3] + r * lens[4]))
        u, v = x / m, y / m
    return u - lens[0], v - lens[1]


# ---- jumps: the phone loses its place and finds it again, and what it wrote down leaps from one picture to the next. Nobody moves like that ----
SHOVE, LEAST = 100., .03  # metres a second squared within one picture, and how far off it ends up. Real movement stays below 65 in every recording so far, the leaps are above 150


def jumps(track):
    """Where the phone's own idea of its place leaps: [(first picture after it began, first one after it, how far too much, how much of that is there in every picture between)], pictures of the recording counted from 0.
    A leap starts from one picture to the next, far harder than a hand can push, and a moment later everything goes on as fast as before. A real fast movement gathers speed, and stopping or
    starting changes the speed for good: both are left alone. So is a place where the phone stood still in the track first and caught up afterwards, for that way was really walked."""
    P = np.array([tuple(p) for p in track.pos], float).reshape(-1, 3)
    n, fps = len(P), track.fps
    if n < 24:
        return []
    S, out, i = np.diff(P, axis=0), [], 6  # the step from each picture to the next
    most = max(3, round(.17 * fps))
    while i < len(S) - 6:
        was = np.median(S[i - 3:i], 0)
        hard = np.linalg.norm(S[i] - S[i - 1])
        if hard * fps * fps < SHOVE:
            i += 1
            continue
        end = None
        for j in range(i + 1, min(i + most, len(S) - 6) + 1):
            then = np.median(S[j:j + 3], 0)
            if np.linalg.norm(S[j] - then) < max(.0015, .06 * hard):
                end = j
                break
        if end is None or np.linalg.norm(then - was) > .25 * hard or (np.linalg.norm(S[i - 3:i], axis=1) < 1e-6).all():
            i += 1 if end is None else max(1, end - i)
            continue
        k = (np.arange(i, end) - i + 1) / (end - i + 1)
        gone = np.cumsum(S[i:end] - was - (then - was) * k[:, None], 0)  # beyond what was walked meanwhile
        off = gone[-1]
        if np.linalg.norm(off) >= LEAST:
            out.append((i + 1, end, off, np.clip(gone @ off / (off @ off), 0, 1)))
        i = end
    return out


def slips(track, found):
    """How far off the track is in every picture of the recording because of its leaps.
    To the side everything after a leap is off by all of it: every step anybody took stays exactly as long as it was. Up and down the phone knows best how high it is, since it sees the floor:
    there the leap is spread over a few seconds, so nobody ends up under the floor or above it."""
    n = len(track.pos)
    O = np.zeros((n, 3))
    for a, b, off, much in found:
        part = np.zeros(n)
        part[a:b + 1] = much
        part[b:] = 1
        O[:, :2] += part[:, None] * off[:2]
        half = max(1.5, abs(off[2]) / .04) * track.fps
        x, y = max(0, a - half), min(n - 1, b + half)
        t = np.clip((np.arange(n) - x) / max(1, y - x), 0, 1)
        O[:, 2] += (part - t * t * (3 - 2 * t)) * off[2]
    return O


def slip_at(track, O, fps, n):
    """The same for the n pictures of the film."""
    x = np.clip(np.arange(n) / fps * track.fps, 0, len(O) - 1)
    return np.stack([np.interp(x, np.arange(len(O)), O[:, i]) for i in range(3)], 1)


def push(ob, V, start):
    """Moves an object by V, one row for each picture from start on."""
    fc = {c.array_index: c for b in bags(ob.animation_data.action) for c in b.fcurves if c.data_path == "location"} if ob.animation_data and ob.animation_data.action else {}
    if not fc:
        curves(ob, "location", V + np.array(ob.location), start)
        return
    for i, c in fc.items():
        co = np.empty(len(c.keyframe_points) * 2, np.float32)
        for a in ("co", "handle_left", "handle_right"):
            c.keyframe_points.foreach_get(a, co)
            if a == "co":
                more = np.interp(co[::2], np.arange(start, start + len(V)), V[:, i])
            co[1::2] += more
            c.keyframe_points.foreach_set(a, co)
        c.update()


def many(track, scene):
    """How many pictures of the scene a recording lasts."""
    return max(2, int(track.length * scene.render.fps / scene.render.fps_base + 1e-3))


def make_camera(track, scene, name="Clip"):
    """A camera that moves the way the phone did, under an empty that can be put anywhere."""
    fps = scene.render.fps / scene.render.fps_base
    n = many(track, scene)
    base = bpy.data.objects.new(name + " place", None)
    base.empty_display_type, base.empty_display_size = "ARROWS", .6
    cam = bpy.data.cameras.new(name + " camera")
    cam.display_size = .4
    ob = bpy.data.objects.new(name + " camera", cam)
    for o in (base, ob):
        scene.collection.objects.link(o)
    ob.parent = base
    ob.rotation_mode = "QUATERNION"
    cam.sensor_width, cam.sensor_fit, cam.clip_start, cam.clip_end = 36, "HORIZONTAL", .02, 500
    P, R, Z = [], [], []
    o = track.at(0)[0]
    for k in range(n):
        p, r, z = track.at(k / fps)
        P.append((p.x - o.x, p.y - o.y, p.z - track.floor))
        R.append(tuple(r))
        Z.append((36 * z,))
    curves(ob, "location", np.array(P))
    curves(ob, "rotation_quaternion", np.array(R))
    curves(cam, "lens", np.array(Z))
    glass = getattr(track, "glass", None)
    if glass and any(abs(v) > 1e-6 for v in glass):
        cam.shift_x, cam.shift_y = glass[:2]
        ob["glass"] = glass
    scene.camera = ob
    return base, ob


def curves(idb, path, V, start=1):
    for i in range(V.shape[1]):
        idb.keyframe_insert(path, index=i if V.shape[1] > 1 else -1, frame=start)
    for bag in bags(idb.animation_data.action):
        for fc in bag.fcurves:
            if fc.data_path != path:
                continue
            fc.keyframe_points.clear()
            fc.keyframe_points.add(len(V))
            co = np.empty(len(V) * 2, np.float32)
            co[::2], co[1::2] = np.arange(start, start + len(V)), V[:, fc.array_index if V.shape[1] > 1 else 0]
            fc.keyframe_points.foreach_set("co", co)
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"
            fc.update()


def filmed(base):
    q = list(base.get("interloper_cast") or [])
    return [(Vector(q[i:i + 3]), Vector(q[i + 3:i + 6])) for i in range(0, len(q), 6)]


def pose(ob, k):
    """Where the camera is at picture k and how it is turned, in the space of the shot."""
    fc = {(c.data_path, c.array_index): c for b in bags(ob.animation_data.action) for c in b.fcurves}
    return Vector([fc["location", i].evaluate(k) for i in range(3)]), Quaternion([fc["rotation_quaternion", i].evaluate(k) for i in range(4)])


# ---- keyframes on the handle a shot hangs on: small corrections by hand, where the measured movement and the scene do not meet ----
TURNS = {"QUATERNION": ("rotation_quaternion", 4), "AXIS_ANGLE": ("rotation_axis_angle", 4)}


def steps(base):
    """The curves that move the handle itself: {(what, which axis): curve}."""
    ad = base.animation_data if base else None
    if not ad or not ad.action:
        return {}
    return {(c.data_path, c.array_index): c for b in bags(ad.action) for c in b.fcurves
            if c.data_path in ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale") and len(c.keyframe_points)}


def times(base):
    """The pictures at which the handle has keyframes."""
    return sorted({round(k.co.x, 3) for c in steps(base).values() for k in c.keyframe_points})


def written(base, k):
    """Where the keyframes put the handle at picture k."""
    fc = steps(base)
    read = lambda path, n: [fc[path, i].evaluate(k) if (path, i) in fc else getattr(base, path)[i] for i in range(n)]
    path, n = TURNS.get(base.rotation_mode, ("rotation_euler", 3))
    v = read(path, n)
    turn = Quaternion(v).normalized() if n == 4 and path == "rotation_quaternion" else Quaternion(v[1:], v[0]) if n == 4 else Euler(v, base.rotation_mode)
    M = Matrix.LocRotScale(Vector(read("location", 3)), turn, Vector(read("scale", 3)))
    return base.parent.matrix_world @ base.matrix_parent_inverse @ M if base.parent else M


def placed(base, k):
    """Where the handle of a shot is at picture k."""
    return written(base, k) if steps(base) else base.matrix_world.copy()


def rest(base):
    """Where the shot stands apart from the corrections made with keyframes. """
    t = times(base)
    if not t:
        return base.matrix_world.copy()
    now, q = placed(base, t[0]), list(base.get("interloper_rest") or [])
    if len(q) == 16:
        was = Matrix([q[i:i + 4] for i in range(0, 16, 4)])
        if (was.translation - now.translation).length < 1 and was.to_quaternion().rotation_difference(now.to_quaternion()).angle < .5:
            return was
    return now


def note_rest(base):
    M = rest(base)
    base["interloper_rest"] = [x for r in M for x in r]
    return M


def put(base, M):
    """Puts a shot somewhere else. Its keyframes go along, so every correction stays what it is, seen from the shot."""
    if not steps(base):
        base.matrix_world = M
    else:
        D = M @ rest(base).inverted()
        if max(abs(a - b) for r, q in zip(D, Matrix()) for a, b in zip(r, q)) > 1e-5:
            carry(base, D)
        base.matrix_world = placed(base, bpy.context.scene.frame_current)
    base["interloper_rest"] = [x for r in M for x in r]


def carry(base, D):
    """Moves and turns everything the keyframes of the handle say by D."""
    ts, fc = times(base), steps(base)
    P = base.parent.matrix_world @ base.matrix_parent_inverse if base.parent else Matrix()
    want, path = {t: P.inverted() @ D @ placed(base, t) for t in ts}, TURNS.get(base.rotation_mode, ("rotation_euler", 3))
    still = P.inverted() @ D @ base.matrix_world
    how = {round(k.co.x, 3): k.interpolation for c in fc.values() for k in c.keyframe_points}
    for name, n in (("location", 3), path):
        if not any(p == name for p, _ in fc):  # not animated: it only stands somewhere else
            if name == "location":
                base.location = still.translation
            else:
                turned(base, still)
            continue
        said, was = {}, None
        for t in ts:
            if name == "location":
                said[t] = want[t].translation
            else:
                was = said[t] = angles_of(base, want[t], was)
        for i in range(n):
            if (name, i) not in fc:
                base.keyframe_insert(name, index=i, frame=ts[0])
        fc = steps(base)
        for i in range(n):
            c = fc[name, i]
            c.keyframe_points.clear()
            for t in ts:
                k = c.keyframe_points.insert(t, said[t][i])
                k.interpolation, k.handle_left_type, k.handle_right_type = how[t], "AUTO_CLAMPED", "AUTO_CLAMPED"
            c.update()


def angles_of(base, M, was=None):
    """How the handle has to be turned, written the way it writes it down, without a whole turn against the keyframe before."""
    q = M.to_quaternion()
    if base.rotation_mode == "QUATERNION":
        if was is not None and q.dot(Quaternion(was)) < 0:
            q.negate()
        return list(q)
    if base.rotation_mode == "AXIS_ANGLE":
        a, r = q.to_axis_angle()
        return [r, *a]
    near = Euler(was, base.rotation_mode) if was is not None else base.rotation_euler
    return list(q.to_euler(base.rotation_mode, near))


def turned(base, M):
    name, _ = TURNS.get(base.rotation_mode, ("rotation_euler", 3))
    setattr(base, name, angles_of(base, M))


def heading(q):
    """Which way somebody goes who holds the camera like this. Straight down, it is where the top of the picture points."""
    v, up = q @ Vector((0, 0, -1)), q @ Vector((0, 1, 0))
    v = Vector((v.x, v.y)) if abs(v.z) < .85 else Vector((up.x, up.y)) * (1 if v.z < 0 else -1)
    return math.atan2(v.y, v.x)


def after(prev, last, base, ob, first):
    """Where the next clip goes on: its first picture is taken where the last one was, looking the same way. prev, last: camera and its last picture."""
    q, r = prev
    P = placed(q, last)
    at, turn = pose(r, last)
    way = P.to_quaternion() @ turn
    at = P @ at
    here, now = pose(ob, first)
    yaw = heading(way) - heading(now)
    R = Matrix.Rotation(yaw, 4, "Z")
    s = R @ here
    return Matrix.Translation((at.x - s.x, at.y - s.y, P.translation.z)) @ R

