# 1. The camera that filmed

*From a phone's tracking file, a tripod or your own track to a camera in your scene.*

## Abstract

A person cut out of a video only stands still in a 3D scene if the 3D camera moves exactly as the real one did. Interloper takes that movement from one of three places: the file the phone app CamTrack AR writes while filming, a camera you tracked yourself in Blender or elsewhere, or two or three numbers for a camera that did not move. This paper explains how each becomes a Blender camera, how places where the phone lost itself are repaired, how several clips follow one another, and how the add-on checks that the walk fits into your scene.

**Code:** `addon/interloper/camtrack.py`, and `bring`, `land` and `check` in `film.py`.

## 1. A phone that wrote down where it was

CamTrack AR writes a composite file (`.hfcs`, XML) next to the video. In it are the position, the orientation and the zoom for every picture, and some points on the floor. The add-on does **not** track video itself. The path is as good as the phone's motion sensing, no better. The way the file is laid out was learned from FXhome's open importer.

From the ZIP only files ending in `.mp4`, `.mov`, `.m4v` or `.hfcs` are taken, and only by their bare name. A ZIP with a manipulated path therefore cannot write anywhere else.

### 1.1 Units and axes

Distances in the file are in points. One is

```math
1\ \text{point} = \frac{2.8352}{1000}\ \text{m}.
```

The file has *y* up, Blender has *z* up, so everything is turned by a quarter turn $`T`$. For the camera's rotation, with the three angles of the file negated:

```math
R = T\cdot R_{ZYX}(-\alpha_x,\,-\alpha_y,\,-\alpha_z).
```

It is kept as a quaternion $`q`$. Since $`q`$ and $`-q`$ mean the same rotation, the sign that is nearer to the picture before is chosen ($`q_k\cdot q_{k-1}\ge0`$). Otherwise interpolation would sometimes go the long way round.

### 1.2 Lens

The file's zoom is the focal length in pixels. Over the width of the picture it becomes $`Z = z/W`$, and on Blender's 36 mm wide sensor the lens is $`36\,Z`$ mm. A point $`(X,Y,-D)`$ in front of the camera then lands at

```math
x = \tfrac12 + Z\,\frac{X}{D},\qquad y = \tfrac12 - Z\,\frac{W}{H}\,\frac{Y}{D}
```

in parts of the picture. These two lines are used all through the following papers.

### 1.3 Times

Times in the file are whole milliseconds, which at 60 pictures a second is an error of several percent of a step, seen as a fine shake. Since the pictures follow each other evenly, their times are replaced by $`k/\text{fps}`$. Between them positions are interpolated linearly and rotations along the shortest arc (slerp [Shoemake 1985](#ref-shoemake)).

### 1.4 The floor

The floor's height is the median height of the recorded points. All heights are counted from it. If there are none, the zero of the file is used, which can be wrong. The feet of the people in the clip correct it later ([paper 3](03-stand-in-and-shadows.md), section 4).

### 1.5 Where the phone lost its place

Now and then the phone notices that it was wrong about its place, and its track leaps by some centimetres from one picture to the next. In the scene the camera jerks, and the person with it. Such a leap has to be told from a fast movement of the hand.

With the step $`\mathbf s_i = \mathbf p_{i+1}-\mathbf p_i`$, a leap begins where the speed changes by more than a hand can do within one picture,

```math
\lVert \mathbf s_i-\mathbf s_{i-1}\rVert\,\text{fps}^2 > 100\ \text{m/s}^2,
```

*and* if, at most 0.17 s later, everything goes on as fast as it did before. Real movement stayed below 65 in all recordings looked at, the leaps were above 150. Stopping dead or starting to run also changes the speed suddenly, but for good, and is left alone. So is a track that stood still and caught up afterwards, because that way was really walked.

What the leap is too long, $`\mathbf o`$, is the sum of its steps beyond what was walked meanwhile. Sideways it is taken off everything that comes after, so every other step keeps its length. Up and down the phone knows best how high it is, because it sees the floor. There the leap is spread over a few seconds with a smoothstep, and nobody ends up below the floor.

## 2. A camera that stood still

For a tripod three numbers are enough: the height $`h`$, how far it looked down, and the lens. Phones and photo cameras give the lens as "35 mm equivalent" $`f_{35}`$, which compares the *diagonals* of the picture. Sensors of phones have the shape 4 to 3, and video uses their whole long side, which is 4/5 of the diagonal. So, for a picture $`W`$ wide and $`H`$ high,

```math
Z = \frac{f_{35}}{43.27\cdot\frac45}\cdot\frac{\max(W,H)}{W}.
```

Many phones cut a border off when they steady a video. Their lens then is somewhat longer than the number on the data sheet. If the floor seems to slope or people look too large for their place, try 10 to 20 % more.

### 2.1 Measuring height and tilt

Few people know how far their phone looked down. But the floor in the picture says it (`ai/level.py`). In seven pictures spread over the clip, two of the models that the cutout needs anyway are asked: Depth Anything 3 how far away everything is, and EoMT which pixels are floor, a rug, a road or grass.

The network answers as if every picture had been taken with a lens of 300 pixels ([Lin and others 2025](#ref-da3)). For a picture that it sees $`W'`$ pixels wide, its answer is therefore multiplied by $`Z\,W'/300`$ to get metres. The floor's pixels then become points in space, and the plane $`\mathbf n\cdot\mathbf p = h`$ they lie on is found by trying 2,000 planes through three points each ([Fischler and Bolles 1981](#ref-ransac)) and refining the best one with weights. Planes with much below them lose points, for things lie on a floor and hardly anything under it. With right, down and ahead as axes, the answer is

```math
h,\qquad \text{down} = \arctan\frac{n_z}{\sqrt{n_x^2+n_y^2}},\qquad \text{roll} = \arctan\frac{-n_x}{n_y}.
```

It was compared with what a phone's own tracking says, in 28 pictures from four private clips. In 18 of them it saw too little floor and gave no answer. In the other 10 the tilt was off by 1° in the middle and by 3.5° at most. The roll was off by 2° in the middle, and by 15° in one that looked down steeply. The height was off by 0 to 13 % for a phone held in the hand, and came out 10 to 16 cm too large for one that lay on the floor. With Depth Anything V2, which an earlier state of this add-on used, heights were 4 to 22 % too large. That is good enough to begin with, and the fields can be changed by hand.

## 3. A camera you tracked yourself

With Blender's own tracker, or a camera that came from another program, the shot is solved already, and nothing must move it. For every picture the add-on reads where the scene's camera really is, with its parents and constraints, and how its lens and sensor fit the picture. The copy hangs on a handle on the floor below its first picture. In the tests the copy and the first one agree to less than a five-hundredth of the width of the picture, for wide and upright video, also under a parent that is turned and scaled.

Such a camera is marked as exact. Later steps that measure how high the camera was ([paper 3](03-stand-in-and-shadows.md), section 4) then hold its height fixed and only look for the size of the people. You say at which height the floor lies.

The lens may not be shifted, and lens distortion is not read: undistort the video first if it matters.

## 4. One clip after another

The next clip begins where the last ended, looking the same way. Its rotation about the vertical is the difference of the two headings. A heading is the view direction seen from above; if the camera looks almost straight up or down (its vertical part above 0.85), the top of the picture is used instead, because the view direction seen from above is then hardly defined. After that every clip can be moved on its own. On the timeline each one is a hard cut with its own camera.

## 5. Does the walk fit?

The add-on did not build your scene and cannot know it. Two buttons help to put the shot into it.

- **Put on the floor** sends a ray straight down from the camera's first picture. Whatever it hits is the floor, and the whole shot moves up or down to stand on it.
- **Does the walk fit?** follows the camera picture by picture. A ray along every step tells where it goes through something. Every sixth picture another one looks for the floor below and compares its height with that of the shot. And from up to 24 places per layer where somebody was filmed from, a ray towards them, one metre above the floor, tells whether something of the scene is in front of them.

The people themselves are hidden while this is done. It reports and changes nothing.

Where the measured path and the scene drift apart, keyframes on the handle bend the whole shot over time. Camera, people and shadows hang on it and follow together.

## 6. Limits

- Errors of the phone's tracking, drift above all, are taken over as they are. Only leaps are repaired.
- Rolling shutter is not corrected.
- Lens distortion is not modelled. The person comes from the picture, the scene is drawn without distortion, and at the border the two can differ by a few pixels.
- The cutout takes one zoom for the whole clip. With a lens that zooms while filming, distances get worse the further it moves from its first picture.

## References

- <a id="ref-ransac"></a>M. Fischler, R. Bolles. *Random sample consensus.* Communications of the ACM, 1981. <https://doi.org/10.1145/358669.358692>
- <a id="ref-da3"></a>H. Lin and others. *Depth Anything 3: recovering the visual space from any views.* 2025. <https://arxiv.org/abs/2511.10647>
- <a id="ref-shoemake"></a>K. Shoemake. *Animating rotation with quaternion curves.* SIGGRAPH 1985. <https://doi.org/10.1145/325334.325242>

---
[All papers](README.md) · [Next: 2](02-cutout.md)
