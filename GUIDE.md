# Guide

Everything is in the 3D view: press **N** and open the tab **Interloper**. Rest the mouse on a button and it says what it does.

- [Filming](#filming) · [Bringing a clip in](#bringing-a-clip-in) · [Putting it in your scene](#putting-it-in-your-scene) · [People](#people) · [Repairs](#repairs) · [Several clips](#several-clips) · [Rendering](#rendering) · [If something goes wrong](#if-something-goes-wrong)

## Filming

- Walk calmly. Very fast turns smear the picture, and what is smeared is hard to cut out.
- Even, soft light makes it easiest to light somebody anew. Hard sun on a face stays on that face.
- If the feet are in the picture now and then, the add-on knows exactly how far away somebody stands.
- A plain background behind hair gives the cleanest hair.

## Bringing a clip in

**Import and cut people out** does everything: pick a file and wait. **Only import a clip** brings the camera alone, and you press *Cut people out* when the shot stands where you want it. You can also drag a file into the 3D view.

The 3D cursor says where the camera stands. Put it on your floor first: hold Shift and click with the right mouse button.

What the camera did while filming comes from one of these:

| Your video | What to do |
|---|---|
| **CamTrack AR** (phone app) | Pick the ZIP it exports. Camera, lens and movement are in it |
| **Tripod** or a phone leaned on something | Open *Import settings*. Under *Videos without tracking* choose *The camera stood still* and say which lens it had. Where the floor can be seen, height and tilt are measured from the clip |
| **You tracked it** in Blender or elsewhere | Make that camera the scene's camera and press *Use the tracked camera*. The clip behind it is found by itself, with the picture it starts at and the bend of its lens. Set *Floor height* in *Import settings* first, if your floor is not at 0. If the clip is not in the scene you are asked for it, and its first picture goes to the first one of the scene |

Other settings, before you import:

- **Video size** and **Pictures a second**: smaller and fewer render faster. *Like my scene* in both leaves your scene as it is, also its length and motion blur. With a tracked camera that is always so.
- **Take out tracking jumps**: where the phone lost its place for a moment, the jerk is taken out.
- **Camera only, no people**: takes just the movement of the camera.

The clip's files go into a folder beside it, called like the clip with *Interloper* behind it.

Every clip also lies in your file as an ordinary Blender movie clip, behind its camera and at its place on the timeline, with its display off. Blender and other add-ons find it there. It is left out when the scene runs at another speed than the clip.

## Putting it in your scene

In the panel **Place in the scene**:

- **How the camera stood** (only for video from a tripod): height, tilt and lens. Change them and the camera follows at once, which is easiest to see with *Show your clip* on. *Measure from the clip* looks for the floor and fills them in; it needs the AI files and some floor in the picture. Height can be off by about a tenth. After a change press *Cut people out* again.
- **Move** and **Turn** work with the mouse, **Start at 3D cursor** puts the start where you clicked. Camera, people and shadows move as one.
- **Put on the floor** moves the shot up or down until it stands on what is below the camera.
- **Does the walk fit?** follows the camera and says where it goes through something, where there is no floor, and where something stands in front of people. It changes nothing.
- **Show your clip** (panel *Clip*) lays what you filmed over your scene. With the slider you see both at once.
- **Set keyframe here**: if the shot fits at the start and not at the end, set one keyframe where it fits, go to where it does not, move the shot, and set another one.
- **Add selected** makes your own things part of the shot, so that they move along.

## People

- **Cutout detail**: *Good* suits most clips. *Best* needs more memory.
- **Sharpen** and **Even out light** need another press on *Cut people out*.
- Everybody cut out on their own has a box:
  - **Lit by scene**: 0 is exactly as filmed, 1 is lit only by your lamps. 0.8 at first.
  - **Brightness** in stops.
  - **Distance**: in the picture they cover the same spot, but they stand before or behind something else, and their shadow moves.
  - **Keep in front of the walls**: if somebody reaches into something, this brings them out in the pictures you choose.
  - The eye hides them.

Shadows need no setting. They are best in Cycles.

## Repairs

**Something was cut out that is not a person.** Press *Click a wrong piece away*, then click it in the 3D view. It goes away in the whole clip, and *Put back* brings it back.

**Something is missing, or a bit of wall came along.** Press *Fix the cutout by hand*. A window opens with your clip, and everything that is not cut out is tinted.

1. *Next doubt* jumps to places worth a look.
2. Paint loosely over what is missing. The right mouse button, or *Take out*, removes.
3. *Put it into the cutout*. The real edge is found and followed through the pictures before and after.
4. Not good? *Take the last one back*.

If you press *Cut people out* again later, *Do my old fixes again* paints the same into the new cutout.

## Several clips

**Add the next clip** puts another one after the last as a hard cut. It starts where the last one ended, looking the same way, and can be moved on its own. Click a clip in the list to work on it. Pick several files at once to add them all, in the order of their names.

## Rendering

**Render video** uses the settings of your scene: engine, samples, look, compositor. It writes one PNG for each picture and then a video with the sound of your clips, into the folder `video` inside the folder of the first clip. Your own output settings are put back afterwards.

**Go on** renders only what is missing or changed, for example after a repair.

Good values for Cycles: 64 samples or more, denoise on, and a new noise seed for each picture (the clock beside *Seed*).

You can also render with Blender's own *Render Animation*.

## If something goes wrong

| What you see | What to do |
|---|---|
| The floor seems to slope, or people look too big | The lens or the angle of the still camera is a bit off. Turn on *Show your clip*, and change *How the camera stood* in the panel *Place in the scene* |
| Dark hair or clothes look pale, as if behind fog | A lamp shone into the lens, and its haze lies over the picture. On heads it is taken away by itself. If some is left, turn *Even out light* down to 0.5 or less and press *Cut people out* again. Best film with no lamp in front of the phone |
| Black hair looks grey | The lamp of the filming place shines on it. This is taken off by itself when the face was found too, and not where two lights of different colour fall on it or a lamp shines into the lens. Press *Cut people out* again for a clip that was cut before version 1.2.0 |
| People float or sink into the floor | *Put on the floor*. With a tracked camera: check *Floor height* and import again |
| People look cut off by a wall | *Does the walk fit?* says where. Move the shot, or *Keep in front of the walls* |
| The graphics card runs out of memory while cutting out | Close other programs that use it and set *Cutout detail* to *Fast* |
| The cutout was stopped | Press *Cut people out* again. It goes on after the last finished step of following people |
| Blender was closed while it cut out | That work ends with Blender. Open the file again and press *Cut people out* |
| *Get AI files* stops | Press it again. What is there already is kept |
| A clip is upside down or on its side | Turn it in your phone or a video program first and export it anew |
