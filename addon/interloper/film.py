"""From a clip to somebody standing in a 3D scene: bring it in, cut them out, put them where they belong, render, put the video together."""
import json
import math
import os
import re
import textwrap
import time

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import AddonPreferences, FileHandler, Operator, OperatorFileListElement, Panel, PropertyGroup
from mathutils import Matrix, Vector

from . import camtrack, person
from .common import Op, Side, bags
from .work import HERE, JOB, JOB_LAST, LEASH, ai_folder, ai_ready, begin, end_work, note, wait, watch  # noqa: F401 - the other parts look here for them

AWAY = -300.
OWN = ("clip", "folder", "video", "camera", "place", "person", "start", "length", "uid", "shutter")
EXTRA = ("zoom", "outdated", "pace")
GLOB = "*.zip;*.hfcs;*.mp4;*.mov;*.m4v"


class Shot(PropertyGroup):
    """One clip of a stack, while another one is being worked on."""
    clip: StringProperty()
    folder: StringProperty()
    video: StringProperty()
    camera: PointerProperty(type=bpy.types.Object)
    place: PointerProperty(type=bpy.types.Object)
    person: PointerProperty(type=bpy.types.Object)
    start: IntProperty(default=1)
    length: IntProperty()
    uid: IntProperty()
    shutter: FloatProperty()


class Film(PropertyGroup):
    shots: CollectionProperty(type=Shot)
    shot: IntProperty(update=lambda s, c: picked(s, c))
    now: IntProperty()
    start: IntProperty(default=1)
    length: IntProperty()
    uid: IntProperty()
    shutter: FloatProperty()
    origin: IntProperty(default=1)  # the picture of the timeline the first clip begins at
    mine: BoolProperty()  # the scene was there first: its length, speed, size and blur are left alone
    clip: StringProperty(name="Clip", subtype="FILE_PATH")
    folder: StringProperty(name="Folder", subtype="DIR_PATH", description="Where the cutout and the video go")
    video: StringProperty()
    camera: PointerProperty(type=bpy.types.Object)
    place: PointerProperty(type=bpy.types.Object)
    person: PointerProperty(type=bpy.types.Object)
    only: BoolProperty(name="Camera only, no people", default=False, update=lambda s, c: shown(s.id_data), description="Takes only the camera movement from the clip. Nobody is cut out or shown. The sound of the clip stays")
    plain: EnumProperty(name="Videos without tracking", items=[("STILL", "The camera stood still", "A tripod, or the phone leaned on something. Say below how high it was and how far it looked down"),
                                                              ("SCENE", "Use the scene's camera", "You tracked the shot yourself, with Blender's tracker or another program. The camera of the scene is taken over exactly, with the bend of its lens if the clip it was tracked with is in the scene. Your frame range, frame rate, size and motion blur stay as they are")],
                        default="STILL", description="For videos that do not come from CamTrack AR")
    high: FloatProperty(name="Camera height", default=1.5, min=.02, soft_max=4, unit="LENGTH", update=lambda s, c: restand(s), description="How high over the floor the camera stood")
    down: FloatProperty(name="Looks down", default=0, min=math.radians(-89), max=math.radians(89), subtype="ANGLE", update=lambda s, c: restand(s), description="How far down the camera looked. Negative: up")
    roll: FloatProperty(name="Tipped", default=0, min=math.radians(-90), max=math.radians(90), subtype="ANGLE", update=lambda s, c: restand(s), description="How far the camera was tipped to the side")
    measure: BoolProperty(name="Measure it from the clip", default=True, description="Before people are cut out the add-on looks for the floor in the clip and sets height and tilt by it. If no floor is seen, what you say here counts")
    lens: FloatProperty(name="Lens", default=26, min=8, soft_max=200, subtype="NONE", update=lambda s, c: restand(s), description="In millimetres, the way phones and photo cameras give it (35 mm equivalent). The main camera of most phones has 23 to 27")
    ground: FloatProperty(name="Floor height", default=0, unit="LENGTH", description="How high the floor that people stand on lies in your scene")
    steady: BoolProperty(name="Take out tracking jumps", default=True, description="For clips you import from now on: where the phone lost its place for a moment and its track leaps from one picture to the next, the leap is taken out. Fast movement of your own stays as it is")
    show_clip: BoolProperty(name="Show your clip", default=False, update=lambda s, c: clipview.flip(s.id_data, c), description="Looking through the camera of the clip, switches between the scene and what you filmed, at the same picture. Only here in the editor: a render never shows it. Everything can still be moved")
    clip_mix: FloatProperty(name="Scene to clip", default=1, min=0, max=1, subtype="FACTOR", update=lambda s, c: clipview.mix(s.id_data), description="0 shows only the scene, 1 only your clip, in between both on top of each other")
    rate: EnumProperty(name="Pictures a second", items=[("CLIP", "Like the clip", "Every picture of the recording. Sets the scene to that speed"), ("SCENE", "Like my scene", "Your scene keeps its speed"), ("30", "30", "Half as many to render if the phone recorded 60"), ("24", "24", "Like cinema")], default="CLIP", description="Used when a clip is imported")
    tall: EnumProperty(name="Video size", items=[("CLIP", "Like the clip", "The size of the recording. Sets the scene to that size"), ("SCENE", "Like my scene", "Your scene keeps its size"), ("1080", "1080 lines", "Same shape, 1080 lines"), ("720", "720 lines", "Same shape, 720 lines")], default="CLIP", description="Used when a clip is imported")
    sharp: EnumProperty(name="Cutout detail", items=[("720", "Fast", "720 lines"), ("960", "Good", "960 lines"), ("1440", "Best", "Up to 1440 lines, needs more memory")], default="960")
    even: FloatProperty(name="Even out light", default=1, min=0, max=1, subtype="FACTOR", description="Takes changes of brightness and color of the light in the clip off the person, so that only your scene lights them. Press Cut people out to apply")
    crisp: FloatProperty(name="Sharpen", default=.5, min=0, max=1, subtype="FACTOR", description="Brings fine detail of the person back. Press Cut people out to apply")
    own: FloatProperty(name="Sound of the clip", default=1, min=0, soft_max=3, update=lambda s, c: loud(s.id_data), description="How loud the sound of the recording is in the video")


def reel(f):
    """All clips of the film in order. The one being worked on is f itself, the others lie in f.shots."""
    if len(f.shots):
        return [f if i == f.now else q for i, q in enumerate(f.shots)]
    return [f] if f.place else []


def stow(f, scene=None):
    """What is set for the clip being worked on goes back into its place in the row."""
    if not len(f.shots) and f.place:  # from an older version, which knew one clip only
        f.shots.add()
        f.now = 0
        f.start, f.length = 1, f.length or (scene or bpy.context.scene).frame_end
    if f.now < len(f.shots):
        copy(f, f.shots[f.now])
        f.shots[f.now].name = os.path.splitext(os.path.basename(f.clip.rstrip("\\/")))[0] or "Clip"


def copy(a, b):
    for k in OWN:
        setattr(b, k, getattr(a, k))
    for k in EXTRA:
        if k in a:
            b[k] = a[k] if isinstance(a[k], (int, float)) else list(a[k])
        elif k in b:
            del b[k]


def pick(f, i):
    """Works on another clip of the row from here on."""
    stow(f)
    if 0 <= i < len(f.shots):
        copy(f.shots[i], f)
        f.now = i
        if f.shot != i:
            f.shot = i
        told_still(f)


def picked(f, context):
    if f.shot != f.now and f.shot < len(f.shots):
        pick(f, f.shot)
        if context.screen and not JOB_LAST.get("still"):
            through(context.scene, True)
            context.scene.frame_set(f.start)


BUSY = []


def told_still(f):
    """The fields for a camera that stood still show those of this clip."""
    q = list(f.camera.get("still") or []) if f.camera else []
    if len(q) == 4:
        BUSY.append(1)
        try:
            f.high, f.down, f.roll, f.lens = q
        finally:
            BUSY.pop()


def restand(f):
    """Somebody changed one of these fields: the camera of the clip follows."""
    if BUSY or not f.camera or not f.camera.get("still"):
        return
    v = bpy.data.movieclips.load(f.video) if os.path.isfile(f.video) else None
    w, h = v.size if v else (16, 9)
    if v:
        bpy.data.movieclips.remove(v)
    zoom = camtrack.zoomed(f.lens, w, h)
    camtrack.stand(f.camera, f.start, f.length, f.high, f.down, f.roll, zoom)
    f.camera["still"] = [f.high, f.down, f.roll, f.lens]
    f["zoom"] = zoom
    stow(f)


def cut_at(scene, k):
    """The clip that runs at picture k."""
    row = reel(scene.interloper_film)
    return next((q for q in reversed(row) if q.camera and q.start <= k), row[0] if row else None)


def match(scene, rate, size):
    """Same shape, size and speed as the recording, so both can be laid over each other later."""
    f, r = scene.interloper_film, scene.render
    w, h = size
    if f.tall not in ("CLIP", "SCENE") and int(f.tall) < h:
        w, h = round(w * int(f.tall) / h / 2) * 2, int(f.tall)
    if f.tall != "SCENE":
        r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
        r.pixel_aspect_x = r.pixel_aspect_y = 1
    if f.rate != "SCENE":
        rate = rate if f.rate == "CLIP" or float(f.rate) > rate else float(f.rate)
        r.fps = max(1, round(rate))
        r.fps_base = r.fps / rate if abs(r.fps - rate) > .01 else 1
    if not f.mine:
        r.use_motion_blur = True


def about(video):
    """Pictures a second, how many there are, and their size."""
    c = bpy.data.movieclips.load(video)
    out = c.fps, c.frame_duration, tuple(c.size)
    bpy.data.movieclips.remove(c)
    if not out[2][0] or not out[2][1] or not out[0]:
        raise RuntimeError("Blender cannot read this video")
    return out


def stage(scene):
    """Lays all clips one behind the other on the timeline, each a hard cut: the camera changes, and whoever belongs to another clip is out of the way."""
    f = scene.interloper_film
    stow(f)
    row, at = [q for q in reel(f) if q.camera], f.origin
    for m in [m for m in scene.timeline_markers if m.name.startswith("Interloper clip")]:
        scene.timeline_markers.remove(m)
    if not row:
        sound(scene)
        clipview.leave(scene)
        return
    for q in row:
        shift(q, at)
        at += q.length
    if not f.mine:
        scene.frame_start, scene.frame_end = f.origin, at - 1
    elif len(row) > 1:  # whatever is added has to be seen, too
        scene.frame_end = max(scene.frame_end, at - 1)
    for n, q in enumerate(row):
        a, b = q.start, q.start + q.length - 1
        keys(q.camera, "delta_location", 2, [(a - 1, AWAY), (a - .5, 0.), (b + .5, AWAY)] if len(row) > 1 else [])
        for o in cast(q):
            if o.get("interloper_body") and o.animation_data and o.animation_data.action:
                for c in (c for g in bags(o.animation_data.action) for c in g.fcurves if c.data_path == "delta_location" and c.array_index == 2):
                    for k in reversed([k for k in c.keyframe_points if not a <= k.co.x <= b]):
                        c.keyframe_points.remove(k)
                    for t in (a - 1, b + 1):
                        c.keyframe_points.insert(t, -60.).interpolation = "CONSTANT"
                    c.update()
        if len(row) > 1:
            scene.timeline_markers.new("Interloper clip %d" % (n + 1), frame=a).camera = q.camera
    blur_ = [q.shutter or scene.render.motion_blur_shutter for q in row]
    keys(scene, "render.motion_blur_shutter", -1, [(q.start - .5, b) for q, b in zip(row, blur_)] if len(set(blur_)) > 1 else [])
    if len(set(blur_)) == 1:
        scene.render.motion_blur_shutter = blur_[0]
    through(scene, True)
    stow(f)
    sound(scene)
    clipview.leave(scene)
    if f.show_clip:
        clipview.lay(scene)


def strips(scene, make=False):
    ed = scene.sequence_editor or (scene.sequence_editor_create() if make else None)
    return (ed.strips if hasattr(ed, "strips") else ed.sequences) if ed else ()


def sound(scene):
    """The sound of every clip, where its pictures are on the timeline."""
    f = scene.interloper_film
    for q in [q for q in strips(scene) if q.name.startswith("Interloper sound")]:
        strips(scene).remove(q)
    for n, q in enumerate(reel(f)):
        video = bpy.path.abspath(q.video)
        if not q.camera or not os.path.isfile(video):
            continue
        st = strips(scene, True)
        top = max((x.channel for x in st if not x.name.startswith("Interloper sound")), default=0)
        try:
            k = st.new_sound("Interloper sound %d" % (n + 1), video, top + 1, q.start)
        except RuntimeError:  # filmed without sound
            continue
        end = "right_handle" if hasattr(k, "right_handle") else "frame_final_end"
        if getattr(k, end) <= q.start or not k.sound or not k.sound.samplerate:  # a video without sound still gets a strip
            st.remove(k)
            continue
        setattr(k, end, min(getattr(k, end), q.start + q.length))
        k.volume = f.own


def loud(scene):
    for q in strips(scene):
        if q.name.startswith("Interloper sound"):
            q.volume = scene.interloper_film.own


def keys(idb, path, index, points):
    """Writes steps down as keyframes, in place of what was there."""
    ad = idb.animation_data
    if ad and ad.action:
        for g in bags(ad.action):
            for c in [c for c in g.fcurves if c.data_path == path and (index < 0 or c.array_index == index)]:
                g.fcurves.remove(c)
    if not points:
        if path == "delta_location":
            idb.delta_location[index] = 0
        return
    idb.keyframe_insert(path, index=index, frame=1)
    c = next(c for g in bags(idb.animation_data.action) for c in g.fcurves if c.data_path == path and (index < 0 or c.array_index == index))
    c.keyframe_points.clear()
    for t, v in points:
        c.keyframe_points.insert(t, v).interpolation = "CONSTANT"
    c.update()


def shift(q, start):
    """The clip begins at this picture of the film."""
    if q.start != start:
        obs = {q.camera, q.place, *(q.place.children_recursive if q.place else ()), *cast(q)}
        person.later([o for o in obs if o], start - q.start)
        q.start = start


def shown(scene):
    """Nobody is in the film when only the camera counts, or when somebody was hidden by hand."""
    f = scene.interloper_film
    for q in reel(f):
        who, rest = person.everyone(q.place)
        for o in who:
            o.hide_render = o.hide_viewport = f.only or bool(o.get("left_out"))
        for b in rest:
            b.hide_render = b.hide_viewport = b["interloper_body"].hide_render


def bring(scene, path, stack=False, tracked=None):
    """tracked: the camera of the scene filmed it. stack: goes on after the clips that are there. Otherwise a new film begins with this one. Comes back with how many pictures of camera movement there are."""
    f = scene.interloper_film
    stow(f)
    path = bpy.path.abspath(path)
    name = os.path.splitext(os.path.basename(path.rstrip("\\/")))[0]
    folder = os.path.join(os.path.dirname(path.rstrip("\\/")), name + " Interloper")
    track, video = camtrack.find(path, os.path.join(folder, "clip"))
    rate, many, size = about(video)
    here, exact, first = None, False, scene.frame_start
    tracked = f.plain == "SCENE" and not track if tracked is None else tracked
    if track and not tracked:
        t = camtrack.Track(track)
    elif tracked:
        if not scene.camera:
            raise RuntimeError("The scene has no camera. Track the shot first, or choose The camera stood still")
        if scene.camera in [q.camera for q in reel(f)]:
            raise RuntimeError("The camera of the scene belongs to another clip. Make the camera you tracked the scene's camera first (View, Cameras, Set Active Object as Camera)")
        clip = camtrack.behind(scene, scene.camera)
        if clip and camtrack.same(bpy.path.abspath(clip.filepath)) != camtrack.same(video):
            clip = None
        first = camtrack.first(clip) if clip else first
        t, here = camtrack.copied(scene, scene.camera, many, f.ground, first, clip)
        track, exact = None, True
    else:
        t = camtrack.still(rate, many, size, f.high, f.down, f.roll, f.lens)
    if stack and len(f.shots):
        pass
    else:
        for q in reel(f):
            drop(q)
        f.shots.clear()
        f.origin, f.mine = first, exact or f.tall == f.rate == "SCENE"
    f.shots.add().uid = max((q.uid for q in f.shots), default=0) + 1
    f.now = f.shot = len(f.shots) - 1
    copy(f.shots[f.now], f)
    f.clip, f.folder, f.video, f.start = path, folder, video, 1
    if len(f.shots) == 1 and not exact:
        match(scene, rate, size)
    f.shutter = 0 if f.mine else blur(scene, rate)
    if exact:  # one picture of the clip for each of the scene, whatever speed the scene says
        f["pace"] = rate
    f.place, f.camera = camtrack.make_camera(t, scene, "Clip" if len(f.shots) == 1 else "Clip %d" % len(f.shots))
    f.length = camtrack.many(t, scene)
    f["zoom"] = t.at(0)[2]
    f.camera["exact"] = exact
    if not track and not exact:
        f.camera["still"] = [f.high, f.down, f.roll, f.lens]
    if track:
        leaps(f, t)
        if f.steady:
            mend(f, True, t)
    if here:
        f.place.matrix_world = here
    elif len(f.shots) == 1:
        f.place.location = scene.cursor.location
    bpy.context.view_layer.update()
    camtrack.note_rest(f.place)
    stage(scene)
    if len(f.shots) > 1 and not here:
        goes_on(scene)
    return many


def goes_on(scene):
    """The clip being worked on starts where the one before it ended, looking the same way."""
    f = scene.interloper_film
    stow(f)
    if f.now == 0:
        raise ValueError("The first clip has none before it")
    q = f.shots[f.now - 1]
    bpy.context.view_layer.update()
    camtrack.put(f.place, camtrack.after((q.place, q.camera), q.start + q.length - 1, f.place, f.camera, f.start))
    bpy.context.view_layer.update()
    stow(f)


def leaps(f, t):
    """Looks for places where the phone's track jumps, and writes them down with the clip: picture of the clip it begins at, the one it is over at, how many metres."""
    r = f.id_data.render
    k = r.fps / r.fps_base / t.fps
    f.camera["jumps"] = [x for a, b, off, _ in camtrack.jumps(t) for x in (math.floor((a - 1) * k) + 1, math.ceil(b * k) + 1, round(math.sqrt(sum(float(v) ** 2 for v in off)), 4))]


def jumps(f):
    q = list(f.camera.get("jumps") or []) if f.camera else []
    return [(int(q[i]), int(q[i + 1]), q[i + 2]) for i in range(0, len(q), 3)]


def mend(f, on, t=None):
    """Takes the jumps out of the way of the phone, or puts them back. Whoever was cut out before goes along: the picture hangs on the camera, the bodies for the shadows get the same push over the floor."""
    c = f.camera
    if bool(c.get("mended")) == on or not jumps(f):
        return
    if t is None:
        t = camtrack.Track(camtrack.find(f.clip if os.path.exists(f.clip) else f.video, os.path.join(f.folder, "clip"))[0])
    r = f.id_data.render
    V = camtrack.slip_at(t, camtrack.slips(t, camtrack.jumps(t)), r.fps / r.fps_base, max(1, f.length)) * (-1 if on else 1)
    camtrack.push(c, V, f.start)
    for b in person.everyone(f.place)[1]:
        if b.parent == f.place:  # their feet stand on the floor already
            camtrack.push(b, V * (1, 1, 0), f.start)
    c["mended"] = on


def blur(scene, own):
    """The scene smears as long as the pictures of the person do: one picture of the phone, or all that fall into a slower one. own: pictures a second of the clip."""
    rate = scene.render.fps / scene.render.fps_base
    return .9 if own / rate >= 2.3 else min(1., .9 * rate / own)


def through(scene, always=False):
    """The clip is seen through its own camera. A click on another camera in the list of objects makes that one the scene's, also
    a hidden one like the camera every new Blender file starts with. A camera somebody added and can see is left alone."""
    f, now = scene.interloper_film, scene.camera
    q = cut_at(scene, scene.frame_current) if len(f.shots) > 1 else f
    c = q.camera if q else None
    if c and c.name in scene.objects and c != now and (always or now is None or now.hide_viewport or now.hide_render):
        scene.camera = c


def look(context):
    """Every 3D view shows the shot, and its camera is selected."""
    s = context.scene
    f = s.interloper_film
    if len(f.shots) > 1 and not f.start <= s.frame_current < f.start + f.length:
        s.frame_set(f.start)
    through(s, True)
    c = s.camera
    c.hide_viewport = False
    c.hide_set(False)
    for o in context.selected_objects:
        o.select_set(False)
    c.select_set(True)
    context.view_layer.objects.active = c
    if not s.frame_start <= s.frame_current <= s.frame_end:
        s.frame_set(s.frame_start)
    for w in context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                a.spaces.active.region_3d.view_perspective = "CAMERA"
                a.tag_redraw()


def cast(f):
    """Everybody who was cut out, and what the picture cuts off of them, which only throws shadows."""
    who, rest = person.everyone(f.place)
    return who + rest


def drop(f):
    own = cast(f)
    for o in list(f.place.children) if f.place else ():
        if o != f.camera and o not in own:
            leave(o)
    lens = f.camera.data if f.camera else None
    for o in (*own, f.camera, f.place):
        if o:
            bpy.data.objects.remove(o)
    if lens and not lens.users:  # it would hold on to the clip
        bpy.data.cameras.remove(lens)


def join_group(f, scene, obs):
    """Hangs things on the handle that carries the shot, exactly where they are now. Returns how many."""
    tops = []
    for o in obs:
        while o.parent and o != f.place:
            o = o.parent
        if o != f.place and o not in tops:
            tops.append(o)
    if not f.place:
        raise ValueError("Import a clip first")
    for o in tops:
        o.parent, o.parent_type, o.matrix_parent_inverse = f.place, "OBJECT", f.place.matrix_world.inverted()
    bpy.context.view_layer.update()
    return len(tops)


def leave(o):
    m = o.parent.matrix_world @ o.matrix_parent_inverse
    o.parent = None
    o.matrix_basis = m @ o.matrix_basis


def land(context):
    """Puts the shot down on whatever lies under the camera's first picture. Returns how far it moved."""
    s = context.scene
    f = s.interloper_film
    with gone(s):
        dg, T = context.evaluated_depsgraph_get(), camtrack.placed(f.place, f.start)
        eye = T @ camtrack.pose(f.camera, f.start)[0]
        hit = s.ray_cast(dg, eye, Vector((0, 0, -1)))
    if not hit[0]:
        raise ValueError("There is nothing under the camera. Move the shot over your floor first")
    d, M = hit[1].z - T.translation.z, camtrack.rest(f.place)
    M.translation.z += d
    camtrack.put(f.place, M)
    context.view_layer.update()
    stow(f)
    return d, hit[4].name


class gone:
    """Nobody of the film is in the way while rays look for the scene itself."""

    def __init__(self, scene):
        self.obs = [o for q in reel(scene.interloper_film) for o in cast(q)]

    def __enter__(self):
        self.was = [(o, o.hide_viewport) for o in self.obs]
        for o in self.obs:
            o.hide_viewport = True
        bpy.context.view_layer.update()

    def __exit__(self, *_):
        for o, h in self.was:
            o.hide_viewport = h
        bpy.context.view_layer.update()


def check(context):
    """Does the walk fit into the scene? Lines that say where it does not, for the clip being worked on."""
    s = context.scene
    f, out = s.interloper_film, []
    bad, floor = {}, []
    with gone(s):
        dg, last = context.evaluated_depsgraph_get(), None
        for k in range(f.start, f.start + f.length):
            T = camtrack.placed(f.place, k)
            p = T @ camtrack.pose(f.camera, k)[0]
            if last is not None and (p - last).length > 1e-5:
                h = s.ray_cast(dg, last, (p - last).normalized(), distance=(p - last).length)
                if h[0]:
                    bad.setdefault(h[4].name, []).append(k)
            last = p
            if (k - f.start) % 6 == 0:
                h = s.ray_cast(dg, p, Vector((0, 0, -1)))
                floor.append(h[1].z - T.translation.z if h[0] else None)
        for name, ks in bad.items():
            out.append("The camera goes through %s in picture %d%s" % (name, ks[0], " and %d more" % (len(ks) - 1) if len(ks) > 1 else ""))
        if any(x is None for x in floor):
            out.append("There is no floor under the camera in %d %% of the clip" % round(100 * sum(x is None for x in floor) / len(floor)))
        there = sorted(x for x in floor if x is not None)
        if there and abs(there[len(there) // 2]) > .02:
            out.append("Your floor lies %.0f cm %s than the shot's. Press Put on the floor" % (abs(there[len(there) // 2]) * 100, "higher" if there[len(there) // 2] > 0 else "lower"))
        T, hidden = camtrack.placed(f.place, f.start), 0
        who = camtrack.filmed(f.place)
        for eye, at in who:
            a, b = T @ eye, T @ at
            b.z = T.translation.z + 1
            d = b - a
            hidden += d.length > .3 and s.ray_cast(dg, a, d.normalized(), distance=d.length)[0]
        if hidden:
            out.append("Something stands in front of people or they stand in a wall, in %d of %d places looked at" % (hidden, len(who)))
    return out


def same_blur(scene, f, folder):
    """The scene smears exactly as long as the phone's own shutter was open, which was measured in the clip."""
    i = note(os.path.join(folder, "clip.json"))
    own, open_ = i.get("source"), i.get("shutter")
    if own and open_ and not scene.interloper_film.mine:
        r = scene.render
        n = own / (r.fps / r.fps_base)
        f.shutter = min(1, (2 * int(n * .45) + open_) / n)  # and all pictures of a faster clip that fall into one of the video


def level(scene, after=None):
    """Looks for the floor in a clip from a camera that stood still, and sets how high it was and how it was tilted."""
    f = scene.interloper_film
    if not ai_ready():
        raise RuntimeError("The AI files are not there yet. Press Get AI files first.")
    stow(f)
    out, name, uid = os.path.join(f.folder, "camera"), scene.name, f.uid

    def done():
        g = bpy.data.scenes[name].interloper_film
        seen, me = g.now, next((i for i, q in enumerate(reel(g)) if q.uid == uid), None)
        r = note(os.path.join(out, "level.json"))
        if me is not None and r.get("sure"):
            pick(g, me)
            BUSY.append(1)
            try:
                g.high, g.down, g.roll = r["high"], r["down"], r["roll"]
            finally:
                BUSY.pop()
            restand(g)
            stow(g)
            pick(g, seen)
            JOB_LAST["text"] = "The camera stood %.2f m high and looked %.0f degrees %s" % (r["high"], abs(math.degrees(r["down"])), "down" if r["down"] >= 0 else "up")
        elif me is not None:
            JOB_LAST["text"] = "No floor is seen in the clip. Say by hand how the camera stood"
        if after:
            after()
    begin("level", [os.path.join(HERE, "ai", "level.py"), ai_folder(), f.video, out, "%.5f" % f.get("zoom", .75)], out, done)


def cut(scene, after=None):
    f = scene.interloper_film
    if not ai_ready():
        raise RuntimeError("The AI files are not there yet. Press Get AI files first.")
    stow(f)
    out, name, uid = os.path.join(f.folder, "cutout"), scene.name, f.uid

    def done():
        s = bpy.data.scenes[name]
        g = s.interloper_film
        seen, me = g.now, next((i for i, q in enumerate(reel(g)) if q.uid == uid), None)
        if me is None:
            return  # taken out of the film in the meantime
        pick(g, me)
        for o in cast(g):
            bpy.data.objects.remove(o)
        at = g.start
        shift(g, 1)
        g.person = (person.add(out, s, g.camera, "Person" if me == 0 else "Clip %d person" % (me + 1)) or [None])[0]
        shift(g, at)
        same_blur(s, g, out)
        stage(s)
        shown(s)
        outdated(s, g, out)
        if s.render.engine == "CYCLES":  # people are see-through at their edges, and light has to get through all of them
            s.cycles.transparent_max_bounces = max(32, s.cycles.transparent_max_bounces)
        pick(g, seen)
        s.frame_set(s.frame_current)
        if not g.person:
            JOB_LAST["text"] = "Nobody was found in this clip"
        if after:
            after()
    fps = f.get("pace") or scene.render.fps / scene.render.fps_base
    os.makedirs(out, exist_ok=True)
    person.way(f.camera, f.start, max(1, f.length), os.path.join(out, "camera.json"))
    begin("cutout", [os.path.join(HERE, "ai", "cutout.py"), ai_folder(), f.video, out, str(fps), f.sharp, "%.5f" % f.get("zoom", .75), "%.3f" % f.even, "%.3f" % f.crisp], out, done, (os.path.join(HERE, "ai", "cutout.py"), os.path.join(HERE, "ai", "pose.py"), f.video), older=bool(after))


def cut_all(scene, which):
    """One clip after the other."""
    name = scene.name

    def each(i=0):
        s = bpy.data.scenes[name]
        if i < len(which):
            f = s.interloper_film
            pick(f, which[i])
            go = lambda: (pick(f, which[i]), cut(s, lambda: each(i + 1)))
            if f.measure and f.camera.get("still"):
                level(s, go)
            else:
                go()
    each()


def taken(f):
    """What was clicked away in this clip, the newest last."""
    d = os.path.join(bpy.path.abspath(f.folder), "cutout", "taken out")
    if not f.folder or not os.path.isdir(d):
        return []
    when = lambda p: os.path.getmtime(p) if os.path.exists(p) else 0
    made = when(os.path.join(os.path.dirname(d), "job.json"))  # what was taken out of an older cutout does not fit the new one
    got = [note(p) for p in (os.path.join(d, k, "what.json") for k in sorted(os.listdir(d)) if k.isdigit()) if when(p) >= made]
    return [w for w in got if w.get("id")]


def parts(w):
    """The stretches of the clip in which something was taken out: first and last picture of each."""
    out = []
    for k in sorted({k for ks in w["at"].values() for k in ks}):
        if out and k - out[-1][1] <= 4:
            out[-1][1] = k
        else:
            out.append([k, k])
    return out


def take_out(scene, q, job):
    """Takes one thing out of the finished cutout of clip q, or brings it back. The cutting out itself is not done again."""
    out, name, uid = os.path.join(bpy.path.abspath(q.folder), "cutout"), scene.name, q.uid
    aside = os.path.join(out, "taken out")
    os.makedirs(aside, exist_ok=True)
    with open(os.path.join(aside, "now.json"), "w", encoding="utf8") as t:
        json.dump(job, t)
    old = next((w for w in taken(q) if w["id"] == job["id"]), None)
    if old and "from" in job:
        old["people"] = [[r for r in l if job["from"] <= r[0] <= job["to"]] for l in old["people"]]

    def done():
        s = bpy.data.scenes[name]
        g = s.interloper_film
        me = next((i for i, c in enumerate(reel(g)) if c.uid == uid), None)
        if me is None:
            return
        n = note(os.path.join(aside, "progress.json")).get("pictures", 0)
        seen = g.now
        pick(g, me)
        what = old or next(w for w in taken(g) if w["id"] == job["id"])
        person.absent(out, what, cast(g), g.start, job["do"] == "back")
        person.renew(out, cast(g))
        again = outdated(s, g, out)
        pick(g, seen)
        s.frame_set(s.frame_current)
        JOB_LAST["text"] = ("Taken out of %d pictures. Not right? Put it back below" if job["do"] == "take" else "Back in %d pictures") % n
        if again:
            JOB_LAST["text"] += ". Go on renders %d again" % again
    begin("remove", [os.path.join(HERE, "ai", "remove.py"), ai_folder(), out, os.path.join(aside, "now.json")], aside, done)


def calm(scene, q):
    """Less flicker along the edges of the finished cutout of clip q. Nothing is cut out again, and what is changed lies in a folder beside it."""
    out, name, uid = os.path.join(bpy.path.abspath(q.folder), "cutout"), scene.name, q.uid
    work = os.path.join(out, "calming")
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "now.json"), "w", encoding="utf8") as t:
        json.dump({}, t)

    def done():
        s = bpy.data.scenes[name]
        g = s.interloper_film
        me = next((i for i, c in enumerate(reel(g)) if c.uid == uid), None)
        if me is None:
            return
        n, seen = note(os.path.join(work, "progress.json")).get("changed", 0), g.now
        pick(g, me)
        person.renew(out, cast(g))
        again = outdated(s, g, out, True)
        pick(g, seen)
        s.frame_set(s.frame_current)
        JOB_LAST["text"] = "Edges calmed in %d pictures" % n + (". Go on renders %d again" % again if again else "")
    begin("settle", [os.path.join(HERE, "ai", "settle.py"), ai_folder(), out, os.path.join(work, "now.json")], work, done)


def outdated(scene, f, out, little=False):
    """Pictures of the video that show the cutout as it was before are put aside, so Go on renders those and no others again."""
    p = os.path.join(out, "clip.json")
    stamp = str(os.path.getmtime(p)) if os.path.exists(p) else ""
    if f.get("outdated") == stamp:
        return 0  # this cutout was looked at already, the pictures are from after it
    f["outdated"], d, n = stamp, pictures(scene), 0
    since = os.path.getmtime(p) if stamp else 0
    for k in note(p).get("again") or ():
        q = os.path.join(d, "%04d.png" % (f.start + k - 1))
        if k > f.length or not os.path.exists(q) or os.path.getmtime(q) > since:
            continue
        os.makedirs(d + " before", exist_ok=True)
        os.replace(q, os.path.join(d + " before", os.path.basename(q)))
        n += 1
    if n:
        JOB_LAST["text"] = "%d pictures of the video changed. Go on renders only those" % n
    return n


# ---- rendering: with the scene's own settings, one file for each picture, and a video out of them
WAS = []


def out_folder(scene):
    row = reel(scene.interloper_film)
    return os.path.join(bpy.path.abspath((row[0].folder if row else "") or "//") or bpy.app.tempdir, "video")


def pictures(scene):
    return os.path.join(out_folder(scene), "pictures")


def put(o, **k):
    for n, v in k.items():
        if hasattr(o, n):
            WAS.append((o, n, getattr(o, n)))
            setattr(o, n, v)


def unhook(*_):
    """The settings of the scene are as they were before."""
    h = bpy.app.handlers
    for l, f in ((h.render_complete, finished), (h.render_cancel, stopped)):
        if f in l:
            l.remove(f)
    while WAS:
        o, n, v = WAS.pop()
        try:
            setattr(o, n, v)
        except (ReferenceError, TypeError, AttributeError):
            pass


def ready_frames(scene, fresh):
    d, r = pictures(scene), scene.render
    os.makedirs(d, exist_ok=True)
    if fresh:
        for n in os.listdir(d):
            if re.fullmatch(r"\d{4,}\.png", n):
                os.remove(os.path.join(d, n))
    put(r, use_overwrite=False, use_placeholder=False, use_sequencer=False, filepath=os.path.join(d, ""), use_file_extension=True)
    i = r.image_settings
    put(i, media_type="IMAGE")
    put(i, file_format="PNG")
    put(i, color_mode="RGBA" if r.film_transparent else "RGB")
    put(i, color_depth="8")


def numbered(scene, d):
    return [n for n in ("%04d.png" % k for k in range(scene.frame_start, scene.frame_end + 1)) if os.path.exists(os.path.join(d, n))]


def join(scene):
    """Pictures and sound become one video file, with Blender's own encoder."""
    d = pictures(scene)
    names = numbered(scene, d)
    want = scene.frame_end - scene.frame_start + 1
    if len(names) < want:
        raise RuntimeError("%d of %d pictures are there. Press Go on" % (len(names), want))
    s = bpy.data.scenes.new("Interloper video")
    try:
        st, r = strips(s, True), s.render
        r.resolution_x, r.resolution_y = (max(2, int(v * scene.render.resolution_percentage / 100) // 2 * 2) for v in (scene.render.resolution_x, scene.render.resolution_y))  # the encoder only takes even numbers
        r.resolution_percentage = 100
        r.fps, r.fps_base = scene.render.fps, scene.render.fps_base
        s.frame_start, s.frame_end = 1, want
        s.view_settings.view_transform = "Standard"
        i = st.new_image("pictures", os.path.join(d, names[0]), 1, 1)
        for n in names[1:]:
            i.elements.append(n)
        for q in strips(scene):
            if q.type != "SOUND" or q.mute or not q.sound:
                continue
            a, b = ("left_handle", "right_handle") if hasattr(q, "right_handle") else ("frame_final_start", "frame_final_end")
            k = st.new_sound(q.name, bpy.path.abspath(q.sound.filepath), 2 + q.channel, int(q.frame_start) - scene.frame_start + 1)
            x, y = max(1, getattr(q, a) - scene.frame_start + 1), min(want + 1, getattr(q, b) - scene.frame_start + 1)
            if y <= x:
                st.remove(k)
                continue
            setattr(k, b, min(y, getattr(k, b)))
            setattr(k, a, max(x, getattr(k, a)))
            k.volume = q.volume
        if hasattr(r.image_settings, "media_type"):
            r.image_settings.media_type = "VIDEO"
        r.image_settings.file_format = "FFMPEG"
        f = r.ffmpeg
        f.format, f.codec, f.constant_rate_factor, f.audio_codec, f.audio_bitrate = "MPEG4", "H264", "PERC_LOSSLESS", "AAC", 256
        out = os.path.join(out_folder(scene), "interloper %s.mp4" % time.strftime("%Y-%m-%d %H.%M"))
        r.filepath, r.use_file_extension, r.use_sequencer = out, False, True
        bpy.ops.render.render(animation=True, scene=s.name)
    finally:
        bpy.data.scenes.remove(s)
    if not os.path.exists(out):
        raise RuntimeError("Blender could not write the video")
    scene["interloper_result"] = out
    JOB_LAST["text"] = "Video ready: " + out
    return out


def finished(scene, *_):
    name = scene.name

    def later():
        unhook()
        try:
            join(bpy.data.scenes[name])
        except (RuntimeError, OSError, KeyError) as e:
            JOB_LAST["text"] = str(e)
    bpy.app.timers.register(later, first_interval=1.)


def stopped(scene, *_):
    name = scene.name

    def later():
        unhook()
        s = bpy.data.scenes.get(name)
        if s:
            JOB_LAST["text"] = "Stopped at %d of %d. Press Go on" % (len(numbered(s, pictures(s))), s.frame_end - s.frame_start + 1)
    bpy.app.timers.register(later, first_interval=.5)


def shoot(context, fresh=True):
    s = context.scene
    through(s)
    person.gains(s)
    unhook()
    ready_frames(s, fresh)
    if bpy.app.background:
        try:
            bpy.ops.render.render(animation=True)
        finally:
            unhook()
        return join(s)
    bpy.app.handlers.render_complete.append(finished)
    bpy.app.handlers.render_cancel.append(stopped)
    JOB_LAST["text"] = "Rendering, see the render window"
    try:
        bpy.ops.render.render("INVOKE_DEFAULT", animation=True)
    except RuntimeError:
        unhook()
        raise


# ---- buttons
class INTERLOPER_AP_settings(AddonPreferences):
    bl_idname = __package__
    folder: StringProperty(name="AI files", subtype="DIR_PATH", description="Where the AI files are kept, about 8.7 GB. Empty: the folder InterloperAI in your user folder, or LiminalAI if the Liminal add-on has fetched them already")

    def draw(self, context):
        self.layout.prop(self, "folder")
        self.layout.label(text="Used now: " + ai_folder(), icon="CHECKMARK" if ai_ready() else "INFO")


class INTERLOPER_OT_ai(Op, Operator):
    """Fetches the free AI that cuts people out (about 8.7 GB from pytorch.org, PyPI, GitHub and Hugging Face). MatAnyone 2 and SAM2Matting are for non-commercial use only"""
    bl_idname, bl_label = "interloper.fetch_ai", "Get AI files (8.7 GB)"

    @classmethod
    def poll(cls, context):
        return idle(cls)

    def go(self, context):
        if not bpy.app.online_access:
            raise RuntimeError("Blender is set to stay offline. Allow online access in Preferences, System.")
        begin("fetch", [os.path.join(HERE, "ai", "fetch.py"), ai_folder()], ai_folder(), None)


class Pick(Op):
    def chosen(self):
        """All files that were picked or dropped, in the order they were filmed: the app puts date and time into the names."""
        many = sorted(q.name for q in self.files if q.name)
        return [os.path.join(self.directory, n) for n in many] if many and self.directory else [self.filepath]

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}


def idle(cls):
    if JOB:
        cls.poll_message_set("Still at work: " + JOB["text"])
    return not JOB


class INTERLOPER_OT_clip(Pick, Operator):
    """Starts a new film with a video. From the CamTrack AR app take the zip it exports: camera, lens and movement come with it. For any other video choose below what its camera did. Pick several to put them one after the other"""
    bl_idname, bl_label = "interloper.clip", "Import clip"
    filepath: StringProperty(subtype="FILE_PATH")
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default=GLOB, options={"HIDDEN"})
    cut: BoolProperty(default=False, options={"SKIP_SAVE", "HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls)

    @classmethod
    def description(cls, context, p):
        return "Pick a clip and wait: it comes in with its camera, and everybody in it is cut out and stands in your scene. Pick several to put them one after the other" if p.cut else cls.__doc__

    def go(self, context):
        s, n = context.scene, 0
        if self.cut and not ai_ready():
            raise RuntimeError("The AI files are not there yet. Press Get AI files first.")
        for i, p in enumerate(self.chosen()):
            n += bring(s, p, i > 0)
        look(context)
        self.report(*told(s, n))
        if self.cut and not s.interloper_film.only:
            cut_all(s, list(range(len(s.interloper_film.shots))))


def told(scene, n):
    """What to say after an import: where a scene that keeps its own settings does not go with the clip."""
    f, r = scene.interloper_film, scene.render
    if not f.mine:
        return {"INFO"}, "%d pictures%s" % (n, "" if "SCENE" in (f.tall, f.rate) else ". Size, speed and length of the scene are set to go with the clip")
    a, b = f.start, f.start + f.length - 1
    w, h = about(f.video)[2]
    if abs(w / h / (r.resolution_x * r.pixel_aspect_x / (r.resolution_y * r.pixel_aspect_y)) - 1) > .01:
        return {"WARNING"}, "%d pictures. Your scene has another shape than the clip: %d x %d, the clip %d x %d" % (n, r.resolution_x, r.resolution_y, w, h)
    if scene.frame_start > a or scene.frame_end < b:
        return {"INFO"}, "The clip runs from picture %d to %d, your scene from %d to %d. Your settings were left alone" % (a, b, scene.frame_start, scene.frame_end)
    return {"INFO"}, "%d pictures, from picture %d on. Your scene settings were left alone" % (n, a)


class INTERLOPER_OT_tracked(Pick, Operator):
    """You tracked a shot already, with Blender or any other tracker: takes over the scene's camera exactly as it moves, and the clip behind it. Frame range, frame rate, size and motion blur of your scene stay as they are. If the clip is not in the scene you are asked for it"""
    bl_idname, bl_label = "interloper.tracked", "Use the tracked camera"
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.mp4;*.mov;*.m4v", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls) and foreign(context.scene)

    def invoke(self, context, event):
        return self.execute(context) if camtrack.behind(context.scene, context.scene.camera) else super().invoke(context, event)

    def go(self, context):
        s = context.scene
        path = self.filepath
        if not path:
            c = camtrack.behind(s, s.camera)
            path = bpy.path.abspath(c.filepath) if c else ""
            if c and c.source != "MOVIE":
                raise ValueError("The clip behind the camera is a row of pictures. Make a video of it first, with the same number of pictures")
        if not os.path.isfile(path):
            raise ValueError("The video behind the camera is not there any more: " + path if path else "Pick the video this camera belongs to")
        n = bring(s, path, tracked=True)
        look(context)
        self.report(*told(s, n))


def foreign(scene):
    """Is the scene's camera one that somebody else made?"""
    return scene.camera is not None and scene.camera.type == "CAMERA" and scene.camera not in [q.camera for q in reel(scene.interloper_film)]


class INTERLOPER_OT_next(Pick, Operator):
    """Adds another clip after the last one, as a hard cut. It starts where the last one ended, looking the same way, and can be moved anywhere afterwards. Pick several to add them all in a row"""
    bl_idname, bl_label = "interloper.next", "Add the next clip"
    filepath: StringProperty(subtype="FILE_PATH")
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})
    filter_glob: StringProperty(default=GLOB, options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return idle(cls) and context.scene.interloper_film.camera is not None

    def go(self, context):
        for p in self.chosen():
            bring(context.scene, p, True)
        look(context)


class INTERLOPER_OT_row(Op, Operator):
    """Changes the order of the clips"""
    bl_idname, bl_label = "interloper.row", "Clip order"
    how: EnumProperty(items=[("UP", "Earlier", "This clip comes earlier in the film"), ("DOWN", "Later", "This clip comes later in the film"),
                             ("REMOVE", "Take out", "Takes this clip out of the film, with its people. The files stay"),
                             ("JOIN", "Start where the last clip ended", "Puts the start of this clip where the one before it ended, looking the same way")], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return idle(cls) and len(context.scene.interloper_film.shots) > 0

    @classmethod
    def description(cls, context, p):
        return next(i.description for i in p.bl_rna.properties["how"].enum_items if i.identifier == p.how)

    def go(self, context):
        s = context.scene
        f = s.interloper_film
        stow(f)
        i, n = f.now, len(f.shots)
        if self.how == "JOIN":
            goes_on(s)
            return
        if self.how == "REMOVE":
            drop(f)
            f.shots.remove(i)
            f.now = f.shot = max(0, min(i, n - 2))
            if len(f.shots):
                copy(f.shots[f.now], f)
            else:
                for k in ("clip", "folder", "video"):
                    setattr(f, k, "")
                f.camera = f.place = f.person = None
                f.length = 0
        else:
            j = i + (1 if self.how == "DOWN" else -1)
            if not 0 <= j < n:
                return
            f.shots.move(i, j)
            f.now = f.shot = j
        stage(s)


class INTERLOPER_OT_drop(Operator):
    """A clip was dropped into the 3D view"""
    bl_idname, bl_label, bl_options = "interloper.drop", "Clip for Interloper", {"INTERNAL"}
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE"})
    files: CollectionProperty(type=OperatorFileListElement, options={"SKIP_SAVE"})

    def invoke(self, context, event):
        path, folder, names = self.filepath, self.directory, sorted(q.name for q in self.files if q.name)
        more = context.scene.interloper_film.camera is not None

        def give(o):
            o.filepath, o.directory = path, folder
            for n in names:
                o.files.add().name = n
            return o

        def draw(menu, _):
            c = menu.layout.column()
            if JOB:
                c.label(text="Another clip is still being worked on: " + JOB["text"], icon="INFO")
            c.operator_context = "EXEC_DEFAULT"  # the file is known, nothing to pick
            give(c.operator("interloper.clip", text="Import and cut people out", icon="OUTLINER_OB_ARMATURE")).cut = True
            if more:
                give(c.operator("interloper.next", text="Add after the last clip", icon="ADD"))
            give(c.operator("interloper.clip", text="Only import, as a new film" if more else "Only import the clip", icon="CAMERA_DATA"))
        context.window_manager.popup_menu(draw, title="%d clips" % len(names) if len(names) > 1 else os.path.basename(path or (names or [""])[0]), icon="FILE_MOVIE")
        return {"FINISHED"}

    def execute(self, context):
        return bpy.ops.interloper.clip(filepath=self.filepath)


class INTERLOPER_FH_clip(FileHandler):
    bl_idname, bl_label = "INTERLOPER_FH_clip", "Clip for Interloper"
    bl_import_operator, bl_file_extensions = "interloper.drop", ".zip;.hfcs;.mp4;.mov;.m4v"

    @classmethod
    def poll_drop(cls, context):
        return context.area is not None and context.area.type == "VIEW_3D"


class HasClip(Op):
    @classmethod
    def poll(cls, context):
        return context.scene.interloper_film.camera is not None and not JOB


class INTERLOPER_OT_move(Op, Operator):
    """Moves the whole shot as one: the person, the shadow, the camera and whatever you added"""
    bl_idname, bl_label = "interloper.move", "Move"
    how: EnumProperty(items=[("MOVE", "Move", "Slide the whole shot over the floor with the mouse. Click to put it down, right click to cancel"),
                             ("TURN", "Turn", "Turn the whole shot round the point where it starts. Click to keep it, right click to cancel"),
                             ("CURSOR", "Start at 3D cursor", "Put the start of the shot where the 3D cursor is"),
                             ("SELECT", "Select", "Select the handle the whole shot hangs on")], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return context.scene.interloper_film.place is not None and context.mode == "OBJECT"

    @classmethod
    def description(cls, context, p):
        return next(i.description for i in p.bl_rna.properties["how"].enum_items if i.identifier == p.how)

    def go(self, context):
        b = context.scene.interloper_film.place
        for o in context.selected_objects:
            o.select_set(False)
        b.hide_viewport = False
        b.hide_set(False)
        b.select_set(True)
        context.view_layer.objects.active = b
        if self.how == "CURSOR":
            M = camtrack.rest(b)
            M.translation = context.scene.cursor.location
            camtrack.put(b, M)
        if self.how not in ("MOVE", "TURN") or not context.area or context.area.type != "VIEW_3D":
            return
        with context.temp_override(region=next(r for r in context.area.regions if r.type == "WINDOW")):
            if self.how == "MOVE":
                bpy.ops.transform.translate("INVOKE_DEFAULT", orient_type="GLOBAL", constraint_axis=(True, True, False))
            else:
                bpy.ops.transform.rotate("INVOKE_DEFAULT", orient_axis="Z", orient_type="GLOBAL", constraint_axis=(False, False, True), center_override=b.matrix_world.translation)


def loose(scene, b):
    """Was the handle moved by hand at this picture without a keyframe for it? The next picture would throw that away."""
    if not camtrack.steps(b):
        return False
    A, B = camtrack.placed(b, scene.frame_current), b.matrix_basis if not b.parent else b.matrix_world
    return (A.translation - B.translation).length > 5e-4 or A.to_quaternion().rotation_difference(B.to_quaternion()).angle % math.tau > 5e-4


class INTERLOPER_OT_pin(Op, Operator):
    """Keyframes for the whole shot: small corrections over time, so that what you filmed and your scene line up"""
    bl_idname, bl_label = "interloper.pin", "Set keyframe"
    how: EnumProperty(items=[("SET", "Set keyframe", "Keeps where the whole shot is now, at this picture. Between two keyframes it glides from one to the other"),
                             ("PREV", "Keyframe before", "Go to the keyframe before this picture"), ("NEXT", "Next keyframe", "Go to the next keyframe"),
                             ("REMOVE", "Delete keyframe", "Takes the keyframe at this picture away"),
                             ("ALL", "Move all keyframes along", "What you just moved by hand counts for the whole clip: every keyframe moves the same way"),
                             ("CLEAR", "Delete all keyframes", "The shot stands where it stood before it had keyframes")], options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return context.scene.interloper_film.place is not None

    @classmethod
    def description(cls, context, p):
        return next(i.description for i in p.bl_rna.properties["how"].enum_items if i.identifier == p.how)

    def go(self, context):
        s = context.scene
        f = s.interloper_film
        b, k = f.place, s.frame_current
        ts, turn = camtrack.times(b), camtrack.TURNS.get(b.rotation_mode, ("rotation_euler", 3))[0]
        if self.how in ("PREV", "NEXT"):
            there = [t for t in ts if (t < k if self.how == "PREV" else t > k)]
            if there:
                s.frame_set(round(there[-1] if self.how == "PREV" else there[0]))
            return
        if self.how == "SET":
            if not ts and "interloper_rest" not in b:
                camtrack.note_rest(b)
            for path in ("location", turn):
                b.keyframe_insert(path, frame=k)
            return
        if not ts:
            raise ValueError("This shot has no keyframes")
        if self.how == "ALL":
            now, was = b.matrix_world.copy(), camtrack.placed(b, k)
            camtrack.put(b, now @ was.inverted() @ camtrack.rest(b))
        elif self.how == "REMOVE" and len(ts) > 1:
            if not any(abs(t - k) < .5 for t in ts):
                raise ValueError("There is no keyframe at this picture")
            for c in camtrack.steps(b).values():
                for p in reversed([p for p in c.keyframe_points if abs(p.co.x - k) < .5]):
                    c.keyframe_points.remove(p)
                c.update()
            s.frame_set(k)
        else:
            if self.how == "REMOVE" and abs(ts[0] - k) >= .5:
                raise ValueError("There is no keyframe at this picture")
            M = camtrack.rest(b)
            for g in bags(b.animation_data.action):
                for c in [c for c in g.fcurves if c.data_path in ("location", turn, "scale")]:
                    g.fcurves.remove(c)
            b.matrix_world = M


class INTERLOPER_OT_land(HasClip, Operator):
    """Moves the shot up or down until its floor is the floor of your scene under the camera"""
    bl_idname, bl_label = "interloper.land", "Put on the floor"

    def go(self, context):
        d, name = land(context)
        self.report({"INFO"}, "Stands on %s, moved %.1f cm" % (name, d * 100))


class INTERLOPER_OT_check(HasClip, Operator):
    """Follows the camera through your scene and says where it goes through something, where the floor does not fit and where people would stand in a wall"""
    bl_idname, bl_label = "interloper.check", "Does the walk fit?"

    def go(self, context):
        said = check(context)
        context.scene["interloper_check"] = "\n".join(said or ["The walk fits into your scene"])
        for t in said or ["The walk fits into your scene"]:
            self.report({"WARNING"} if said else {"INFO"}, t)


class INTERLOPER_OT_steady(Op, Operator):
    """Takes the places out where the phone's track jumps from one picture to the next, or puts them back. The camera, the people and their shadows go along. Your own keyframes stay as they are"""
    bl_idname, bl_label = "interloper.steady", "Take out tracking jumps"

    @classmethod
    def poll(cls, context):
        f = context.scene.interloper_film
        return f.camera is not None and f.place is not None and not JOB and bool(jumps(f))

    def go(self, context):
        s = context.scene
        f = s.interloper_film
        n = len(jumps(f))
        mend(f, not f.camera.get("mended"))
        s.frame_set(s.frame_current)
        self.report({"INFO"}, "%d jump%s %s" % (n, "" if n == 1 else "s", "taken out" if f.camera["mended"] else "put back"))


class INTERLOPER_OT_group(Op, Operator):
    """Makes the selected objects part of the shot, so that they move and turn with it: a character, a shadow catcher, a camera"""
    bl_idname, bl_label = "interloper.group", "Add selected"
    out: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects) and context.mode == "OBJECT"

    @classmethod
    def description(cls, context, p):
        return "Takes the selected objects out of the shot. They stay where they are" if p.out else cls.__doc__

    def go(self, context):
        f = context.scene.interloper_film
        if self.out:
            obs = [o for o in context.selected_objects if f.place and o.parent == f.place and o != f.camera and o not in cast(f)]
            for o in obs:
                leave(o)
            n = len(obs)
        else:
            n = join_group(f, context.scene, context.selected_objects)
        if not n:
            raise ValueError("Select something that %s first" % ("was added to the shot" if self.out else "does not belong to the shot yet"))
        self.report({"INFO"}, "%d %s" % (n, "taken out" if self.out else "added, they move as one now"))


class INTERLOPER_OT_hide_person(Op, Operator):
    """Leaves this person out of the picture, with their shadow, or brings them back"""
    bl_idname, bl_label = "interloper.hide_person", "Show or hide this person"
    name: StringProperty()

    def go(self, context):
        o = bpy.data.objects[self.name]
        o["left_out"] = not o.get("left_out")
        shown(context.scene)


def free(cls, context):
    if bpy.app.is_job_running("RENDER"):
        cls.poll_message_set("Wait until the render is done, or stop it")
        return False
    return not JOB and any(q.camera and person.everyone(q.place)[0] for q in reel(context.scene.interloper_film))


class INTERLOPER_OT_take(Operator):
    """Click a thing that was taken for a person, such as a photo on the wall. It goes away in the whole clip, with its shadow. You stay, and nothing is cut out again"""
    bl_idname, bl_label = "interloper.take", "Click a wrong piece away"
    bl_options = {"REGISTER"}
    poll = classmethod(free)

    def invoke(self, context, event):
        if context.area is None or context.area.type != "VIEW_3D":
            self.report({"ERROR"}, "Press this in the 3D view")
            return {"CANCELLED"}
        context.window.cursor_modal_set("EYEDROPPER")
        context.workspace.status_text_set("Click the piece that shall go. Right click or Esc: never mind")
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type in {"MIDDLEMOUSE", "WHEELUPMOUSE", "WHEELDOWNMOUSE"}:
            return {"PASS_THROUGH"}
        if event.type in {"RIGHTMOUSE", "ESC"} or event.type == "LEFTMOUSE" and event.value == "PRESS":
            context.window.cursor_modal_restore()
            context.workspace.status_text_set(None)
            if event.type != "LEFTMOUSE":
                return {"CANCELLED"}
            from bpy_extras import view3d_utils as u
            reg, see = next((q for q in context.area.regions if q.type == "WINDOW"), context.region), context.space_data.region_3d
            x, y = event.mouse_x - reg.x, event.mouse_y - reg.y
            for r in (0, 5, 12, 22):  # thin things are hard to hit exactly
                for i in range(8 if r else 1):
                    xy = x + r * math.cos(i * math.pi / 4), y + r * math.sin(i * math.pi / 4)
                    if self.away(context, u.region_2d_to_origin_3d(reg, see, xy), u.region_2d_to_vector_3d(reg, see, xy)):
                        return {"FINISHED"}
            self.report({"ERROR"}, "Nothing cut out there. Go to a picture that shows it, then click right on it")
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}

    def away(self, context, at, way):
        s, best = context.scene, None
        for q in reel(s.interloper_film):
            if not q.camera or not q.start <= s.frame_current < q.start + max(1, q.length):
                continue
            for o in person.everyone(q.place)[0]:
                p = None if o.hide_viewport else person.hit(o, at, way)
                if p and (best is None or p[0] < best[0]):
                    best = *p, q, o
        if not best:
            return False
        _, x, y, q, o = best
        feet = {}
        for b in person.everyone(q.place)[0]:
            c = next((c for g in bags(b.animation_data.action) for c in g.fcurves if c.data_path == '["feet"]'), None) if b.animation_data and b.animation_data.action else None
            if c:
                feet[str(person.layer_of(b))] = [round(c.evaluate(q.start + k), 4) for k in range(max(1, q.length))]
        try:
            take_out(s, q, {"do": "take", "id": str(int(time.time() * 1000)), "layer": person.layer_of(o), "k": s.frame_current - q.start + 1, "x": x, "y": y, "zoom": q.camera.data.lens / 36, "feet": feet})
        except (RuntimeError, OSError) as e:
            self.report({"ERROR"}, str(e))
        return True


class INTERLOPER_OT_calm(Op, Operator):
    """Goes once more over the edges of a finished cutout: less flicker, no holes in a cheek beside a hand. Needs no AI and no graphics card, and nothing is cut out again. New cutouts get this by themselves"""
    bl_idname, bl_label = "interloper.calm", "Calm the edges"

    @classmethod
    def poll(cls, context):
        if bpy.app.is_job_running("RENDER"):
            cls.poll_message_set("Wait until the render is finished")
            return False
        q = context.scene.interloper_film
        if not idle(cls) or not q.person:
            return False
        if settled(q):
            cls.poll_message_set("The edges of this clip are calmed already")
            return False
        return True

    def go(self, context):
        calm(context.scene, context.scene.interloper_film)


SETTLED = {}


def settled(q):
    """Asked at every drawing of the panel, so the file is only read when it is a new one."""
    p = os.path.join(bpy.path.abspath(q.folder), "cutout", "clip.json")
    try:
        at = os.path.getmtime(p)
    except OSError:
        return False
    if SETTLED.get(p, (None,))[0] != at:
        SETTLED[p] = at, bool(note(p).get("settled"))
    return SETTLED[p][1]


class INTERLOPER_OT_put_back(Operator):
    """Brings this piece back into the cutout"""
    bl_idname, bl_label = "interloper.put_back", "Put back"
    bl_options = {"REGISTER"}
    poll = classmethod(free)
    clip: StringProperty()
    id: StringProperty()
    first: IntProperty(default=1)
    last: IntProperty(default=1 << 30)

    def execute(self, context):
        q = next((q for q in reel(context.scene.interloper_film) if str(q.uid) == self.clip), None)
        try:
            if q:
                take_out(context.scene, q, {"do": "back", "id": self.id, "from": self.first, "to": self.last})
        except (RuntimeError, OSError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class INTERLOPER_OT_cut(HasClip, Operator):
    """Cuts whoever is in the clip out, without a green screen, even if it is only a hand, and puts them into your scene as a 3D shape"""
    bl_idname, bl_label = "interloper.cut", "Cut people out"

    def go(self, context):
        cut(context.scene)


class INTERLOPER_OT_level(HasClip, Operator):
    """Looks for the floor in the clip and sets how high the camera stood and how it was tilted. Takes under a minute. Cut people out again afterwards"""
    bl_idname, bl_label = "interloper.level", "Measure from the clip"

    def go(self, context):
        if not context.scene.interloper_film.camera.get("still"):
            raise RuntimeError("This clip has a camera that was tracked")
        level(context.scene)


class INTERLOPER_OT_halt(Op, Operator):
    """Stops the work that is running in the background and lets go of its files"""
    bl_idname, bl_label = "interloper.halt", "Stop this work"

    @classmethod
    def poll(cls, context):
        return bool(JOB)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def go(self, context):
        end_work("Stopped")


class INTERLOPER_OT_look(Op, Operator):
    """Shows the shot through the camera of the clip, and selects that camera"""
    bl_idname, bl_label = "interloper.look", "Look through the clip's camera"

    @classmethod
    def poll(cls, context):
        return context.scene.interloper_film.camera is not None

    def go(self, context):
        look(context)


class INTERLOPER_OT_render(Op, Operator):
    """Renders the film with the settings of your scene, one picture after the other, and puts it together with the sound as a video"""
    bl_idname, bl_label = "interloper.render", "Render video"
    go_on: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, p):
        return "Renders only the pictures that are missing or that changed, then makes the video" if p.go_on else cls.__doc__

    @classmethod
    def poll(cls, context):
        if bpy.app.is_job_running("RENDER"):
            return False
        return context.scene.interloper_film.camera is not None and idle(cls)

    def go(self, context):
        shoot(context, not self.go_on)


class INTERLOPER_OT_in_front(Op, Operator):
    """Where somebody reaches into a wall of your scene, the wall covers them. This brings them out in front of it in the pictures you choose. They stay as big as they were filmed"""
    bl_idname, bl_label = "interloper.in_front", "Keep in front of the walls"
    name: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    first: IntProperty(name="From picture", min=0)
    last: IntProperty(name="To picture", min=0)

    def invoke(self, context, event):
        s = context.scene
        self.first, self.last = (s.frame_preview_start, s.frame_preview_end) if s.use_preview_range else (s.frame_current, min(s.frame_end, s.frame_current + 30))
        return context.window_manager.invoke_props_dialog(self)

    def go(self, context):
        s, ob = context.scene, bpy.data.objects.get(self.name)
        if not ob or not ob.get("interloper_person"):
            raise RuntimeError("This person is not in the scene any more")
        if bpy.app.is_job_running("RENDER"):
            raise RuntimeError("Wait until the render is finished")
        n, near = person.in_front(s, ob, *sorted((self.first, self.last)))
        self.report({"INFO"}, "Brought in front of the wall in %d pictures, %.0f %% nearer at most" % (n, 100 - near * 100) if n else "Nobody reaches into a wall in these pictures")


class INTERLOPER_OT_show_clip(Op, Operator):
    """Works on this clip from here on, and shows its first picture"""
    bl_idname, bl_label = "interloper.show_clip", "Work on this clip"
    index: IntProperty()

    def go(self, context):
        f = context.scene.interloper_film
        pick(f, self.index)
        context.scene.frame_set(f.start)
        look(context)


# ---- the panels
class INTERLOPER_PT_film(Side, Panel):
    bl_label = "Clip"

    def draw(self, context):
        c, s = self.head(), context.scene
        f = s.interloper_film
        if not ai_ready():
            c.operator("interloper.fetch_ai", icon="IMPORT")
        r = c.row()
        r.scale_y = 1.6
        r.operator("interloper.clip", text="Import and cut people out", icon="OUTLINER_OB_ARMATURE").cut = True
        c.operator("interloper.clip", text="Only import a clip", icon="CAMERA_DATA")
        if foreign(s) and camtrack.behind(s, s.camera):
            c.operator("interloper.tracked", icon="CON_CAMERASOLVER")
        if not JOB and not f.clip:
            c.label(text="Or drag a clip in here", icon="IMPORT")
        if JOB:
            r = c.row(align=True)
            r.progress(factor=JOB.get("share", 0), text=JOB["text"])
            r.operator("interloper.halt", text="", icon="X")
        elif JOB_LAST["text"]:
            c.label(text=JOB_LAST["text"], icon="INFO")
        if f.camera:
            c.operator("interloper.look", icon="VIEW_CAMERA")
            clipview.draw(c, f)
            k = c.box().column()
            for i, q in enumerate(f.shots):
                r = k.row(align=True)
                r.operator("interloper.show_clip", text="%d  %s" % (i + 1, q.name), icon="RADIOBUT_ON" if i == f.now else "RADIOBUT_OFF").index = i
                r.label(text="%.1f s" % (q.length * s.render.fps_base / max(1, s.render.fps)))
            r = k.row(align=True)
            r.operator("interloper.next", icon="ADD")
            r.operator("interloper.row", text="", icon="X").how = "REMOVE"
            if len(f.shots) > 1:
                for how, icon in (("UP", "TRIA_UP"), ("DOWN", "TRIA_DOWN")):
                    r.operator("interloper.row", text="", icon=icon).how = how
                if f.now:
                    k.operator("interloper.row", text="Start where the last clip ended", icon="SNAP_ON").how = "JOIN"


class INTERLOPER_PT_bring(Side, Panel):
    bl_label = "Import settings"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, f = self.head(), context.scene.interloper_film
        c.prop(f, "tall")
        c.prop(f, "rate")
        c.prop(f, "steady")
        c.prop(f, "only")
        k = c.box().column()
        k.label(text="Videos without tracking")
        k.prop(f, "plain", text="")
        for p in ("measure", "high", "down", "roll", "lens") if f.plain == "STILL" else ("ground",):
            k.prop(f, p)
        if f.plain == "SCENE":
            k.operator("interloper.tracked", icon="CON_CAMERASOLVER")


class INTERLOPER_PT_people(Side, Panel):
    bl_label = "People"

    def draw(self, context):
        c, f = self.head(), context.scene.interloper_film
        if f.only or not f.camera:
            c.label(text="Camera only is switched on" if f.only else "Import a clip first")
            return
        for k in ("sharp", "crisp", "even"):
            c.prop(f, k)
        c.operator("interloper.cut", icon="OUTLINER_OB_ARMATURE")
        who = person.everyone(f.place)[0]
        if not who:
            return
        for op, icon in (("interloper.take", "EYEDROPPER"), ("interloper.fix", "BRUSH_DATA")):
            r = c.row()
            r.scale_y = 1.4
            r.operator(op, icon=icon)
        fixer.menu(c, f)
        if not settled(f):
            c.operator("interloper.calm", icon="MOD_SMOOTH")
        for w in taken(f):
            for a, b in parts(w):  # each on its own, so that one that should not have gone can come back alone
                r = c.row(align=True)
                r.label(text="Taken out: %d to %d" % (f.start + a - 1, f.start + b - 1), icon="TRASH")
                r = r.operator("interloper.put_back", icon="LOOP_BACK")
                r.clip, r.id, r.first, r.last = str(f.uid), w["id"], a, b
        for o in who:
            if o.get("empty"):
                continue
            k = c.box().column(align=True)
            r = k.row(align=True)
            r.prop(o, "name", text="", icon="OUTLINER_OB_ARMATURE")
            r.operator("interloper.hide_person", text="", icon="HIDE_ON" if o.hide_render else "HIDE_OFF").name = o.name
            k.prop(o, '["room_light"]', text="Lit by scene", slider=True)
            k.prop(o, '["brightness"]', text="Brightness")
            k.prop(o, '["distance"]', text="Distance")
            k.operator("interloper.in_front", icon="MOD_SOLIDIFY").name = o.name


class INTERLOPER_PT_place(Side, Panel):
    bl_label = "Place in the scene"

    def draw(self, context):
        c, s = self.head(), context.scene
        f = s.interloper_film
        b = f.place
        if not b:
            c.label(text="Import a clip first")
            return
        if len(f.shots) > 1:
            c.label(text="Clip %d: %s" % (f.now + 1, f.shots[f.now].name), icon="FILE_MOVIE")
        if f.camera and f.camera.get("still"):
            k = c.box().column(align=True)
            k.label(text="How the camera stood", icon="CAMERA_DATA")
            for p in ("high", "down", "roll", "lens"):
                k.prop(f, p)
            k.operator("interloper.level", icon="VIEWZOOM")
        r = c.row(align=True)
        r.scale_y = 1.4
        r.operator("interloper.move", text="Move", icon="ORIENTATION_GLOBAL").how = "MOVE"
        r.operator("interloper.move", text="Turn", icon="FILE_REFRESH").how = "TURN"
        c.operator("interloper.move", text="Start at 3D cursor", icon="PIVOT_CURSOR").how = "CURSOR"
        c.operator("interloper.land", icon="TRIA_DOWN_BAR")
        c.operator("interloper.check", icon="VIEWZOOM")
        k = c.column(align=True)
        for t in (s.get("interloper_check") or "").split("\n")[:6]:
            for n, line in enumerate(textwrap.wrap(t, max(20, int(context.region.width / context.preferences.system.ui_scale / 7.5)))):
                k.label(text=line, icon="BLANK1" if n else "INFO")
        c.prop(b, "location", text="Start")
        c.prop(b, "rotation_euler", index=2, text="Direction")
        k = c.box().column(align=True)
        ts, now = camtrack.times(b), s.frame_current
        k.label(text="Line it up over time" if not ts else "%d keyframe%s on this clip" % (len(ts), "" if len(ts) == 1 else "s"), icon="KEYFRAME_HLT" if any(abs(t - now) < .5 for t in ts) else "KEYFRAME")
        there, on = jumps(f), bool(f.camera and f.camera.get("mended"))
        if there:
            k.operator("interloper.steady", text="Tracking jumps are out: %d" % len(there) if on else "Take out %d tracking jump%s" % (len(there), "" if len(there) == 1 else "s"), icon="CHECKMARK" if on else "TRACKING", depress=on)
            for a, e, d in there[:6]:
                k.label(text="%d to %d: %.0f cm" % (f.start + a - 1, f.start + e - 1, d * 100), icon="BLANK1")
        off = loose(s, b)
        if off:
            k.label(text="Not kept yet: set a keyframe", icon="ERROR")
        r = k.row(align=True)
        r.scale_y = 1.3
        r.operator("interloper.pin", text="", icon="PREV_KEYFRAME").how = "PREV"
        r.operator("interloper.pin", text="Set keyframe here", icon="KEY_HLT").how = "SET"
        r.operator("interloper.pin", text="", icon="NEXT_KEYFRAME").how = "NEXT"
        if ts:
            if off:
                k.operator("interloper.pin", text="Move all keyframes along", icon="CON_FOLLOWPATH").how = "ALL"
            r = k.row(align=True)
            r.operator("interloper.pin", text="Delete this one", icon="KEY_DEHLT").how = "REMOVE"
            r.operator("interloper.pin", text="Delete all", icon="X").how = "CLEAR"
        r = c.row(align=True)
        r.operator("interloper.group", text="Add selected", icon="ADD")
        r.operator("interloper.group", text="Take out", icon="REMOVE").out = True


class INTERLOPER_PT_video(Side, Panel):
    bl_label = "Video"

    def draw(self, context):
        c, s = self.head(), context.scene
        f = s.interloper_film
        c.prop(f, "own")
        if f.camera:
            n, all_ = len(numbered(s, pictures(s))), s.frame_end - s.frame_start + 1
            if n:
                c.label(text="Finished pictures: %d of %d" % (n, all_), icon="CHECKMARK" if n >= all_ else "TIME")
        r = c.row(align=True)
        r.operator("interloper.render", icon="RENDER_ANIMATION")
        r.operator("interloper.render", text="Go on", icon="PLAY").go_on = True
        if s.render.engine not in ("CYCLES",):
            c.label(text="Shadows of people are best in Cycles", icon="INFO")


CLASSES = (Shot, Film, INTERLOPER_AP_settings, INTERLOPER_OT_ai, INTERLOPER_OT_clip, INTERLOPER_OT_tracked, INTERLOPER_OT_next, INTERLOPER_OT_row, INTERLOPER_OT_show_clip, INTERLOPER_OT_in_front, INTERLOPER_OT_drop, INTERLOPER_FH_clip, INTERLOPER_OT_land, INTERLOPER_OT_check,
           INTERLOPER_OT_move, INTERLOPER_OT_pin, INTERLOPER_OT_steady, INTERLOPER_OT_group, INTERLOPER_OT_hide_person, INTERLOPER_OT_take, INTERLOPER_OT_calm, INTERLOPER_OT_put_back, INTERLOPER_OT_cut, INTERLOPER_OT_level, INTERLOPER_OT_halt, INTERLOPER_OT_look, INTERLOPER_OT_render,
           INTERLOPER_PT_film, INTERLOPER_PT_bring, INTERLOPER_PT_people, INTERLOPER_PT_place, INTERLOPER_PT_video)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.interloper_film = PointerProperty(type=Film)


def unregister():
    unhook()
    end_work()  # Blender comes here when it closes, too
    del bpy.types.Scene.interloper_film
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


from . import clipview, fixer  # noqa: E402 - they need this module itself
