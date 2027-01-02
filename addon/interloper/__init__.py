"""Interloper: cuts people out of ordinary video, without a green screen, and stands them in any 3D scene."""
import bpy
from bpy.app.handlers import persistent

from . import film, fixer

PARTS = (film, fixer)


@persistent
def opened(*_):
    for s in bpy.data.scenes:
        film.stow(s.interloper_film, s)
    for o in bpy.data.objects:  # files from an older version
        if o.type == "MESH" and o.library is None and "interloper_body" in o:
            film.person.refoot(o)
    listen()


def tones(*_):
    for s in bpy.data.scenes:
        film.person.gains(s)


def listen():
    """Another look of the scene: the filmed pictures keep looking as they were filmed."""
    bpy.msgbus.clear_by_owner(PARTS)
    for k in ("view_transform", "look", "gamma"):
        bpy.msgbus.subscribe_rna(key=(bpy.types.ColorManagedViewSettings, k), owner=PARTS, args=(), notify=tones)


@persistent
def rendering(scene, *_):
    film.person.gains(scene, starting=True)


@persistent
def closing(*_):
    """Another file is opened, or a new one: work for the one that closes ends with it."""
    film.unhook()
    if film.JOB.get("bound"):
        film.end_work()


def register():
    for p in PARTS:
        p.register()
    bpy.app.handlers.load_pre.append(closing)
    bpy.app.handlers.load_post.append(opened)
    bpy.app.handlers.render_init.append(rendering)
    listen()


def unregister():
    bpy.msgbus.clear_by_owner(PARTS)
    for l, f in ((bpy.app.handlers.load_pre, closing), (bpy.app.handlers.load_post, opened), (bpy.app.handlers.render_init, rendering)):
        if f in l:
            l.remove(f)
    for p in reversed(PARTS):
        p.unregister()
