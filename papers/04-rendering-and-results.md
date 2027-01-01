# 4. From one button to a finished film

*Rendering, blur, order of work, tests, and an honest list of what is not known.*

## Abstract

The parts described in the other papers are useful only if they work together without anybody watching over them. This last paper explains the order of work, what the add-on does to your render settings and what it leaves alone, how motion blur is made equal to that of the camera, how a long job survives being stopped, what is tested, and where the whole thing is weak.

**Code:** `addon/interloper/film.py`, `work.py`, `tests/`.

## 1. The order of work

```mermaid
flowchart TD
  Z[Video] --> C[Camera path: paper 1]
  Z --> P[Cutout, limbs, distance: paper 2]
  C --> P
  C --> F[Put the shot into your scene: paper 1]
  B[Your Blender scene] --> F
  F --> S[Relief and shadow body: paper 3]
  P --> S
  S --> K[Render with your settings]
  K --> V[Video]
  Z --> H[Sound of the clip]
  H --> V
```

The networks run outside Blender, in a Python of their own. They report progress through a small file. Blender stays usable, and if the graphics card runs out of memory, only that program ends. The other way round they are tied to Blender: Windows ends them with it, also after a crash, so none keeps working unseen.

## 2. Whose settings

The scene is yours, so the add-on changes as little as it can.

| What | When | Why |
|---|---|---|
| Size, pictures a second, motion blur on | when a new film begins | the same shape and speed as the clip |
| First and last picture, active camera, markers named *Interloper clip* | when clips change | each clip is a hard cut |
| Length of the blur | after the cutting out | as long as the shutter of the real camera, section 3 |
| Transparent bounces: at least 32 | after the cutting out, Cycles | light has to get through many layers with soft edges |

Engine, samples, denoiser, look, exposure, world and compositor are never touched. *Render video* writes PNG files for the time of the render and puts your output settings back afterwards. Two values are worth a look by hand: 64 or more samples with Open Image Denoise [Open Image Denoise](#ref-oidn), and a new noise seed for every picture, since noise that stands still looks like dirt on the lens. Cycles [Cycles](#ref-cycles) is the engine all of this was made for.

## 3. The same blur as the camera

[Paper 2](02-cutout.md) measures the part $`\beta`$ of the time between two pictures during which the camera's shutter was open. If the clip has $`r`$ pictures for each one of the video, those lying within the blur are joined, and the scene needs the shutter

```math
\beta_{\text{scene}} = \min\!\left(1,\ \frac{2\lfloor 0.45\,r\rfloor + \beta}{r}\right).
```

At $`r=1`$ this is just $`\beta`$. At $`r=2.5`$, a clip of 60 for a video of 24, three pictures are joined and it becomes $`(2+\beta)/2.5`$. If the shutter could not be measured, $`0.9/r`$ is used, and 0.9 if the clip is at least 2.3 times as fast.

## 4. Several clips

Clips in a stack follow each other with hard cuts. Each has its own camera, people, blur, sound and exact picture count. The first picture after a cut must not smear from one camera's place to the other's, so blur is worked out within each clip only.

## 5. Stopping and going on

Every finished picture is a file. If rendering stops, *Go on* begins with the first that is missing. After a change to a cutout, a list says which pictures became different, and only they are rendered anew. At the end everything is joined to one H.264 video at Blender's *perceptually lossless* quality, with AAC sound at 256 kbit/s. The single pictures stay.

## 6. What is tested

| Test | What it checks |
|---|---|
| `test_film.py` | a video from a tripod, one with a track, one without sound and one with a tracked camera; that a person lit "as filmed" has the colours of the clip under AgX, Filmic and Standard; their shadow; a whole render with sound; going on; that your settings come back |
| `test_people.py` | relief, back and shadow body: feet on the floor, distances, the floor as a ruler, hiding, a wall in the way |
| `test_pins.py`, `test_jumps.py` | keyframes on the whole shot; leaps of the phone's track are found, fast real movement is not |
| `test_level.py`, `test_cut.py`, `test_settle.py`, `test_patch.py`, `test_hands.py` | the rules of the measuring and the cutout on drawn pictures with known answers |
| `test_clipview.py`, `test_fixer.py`, `test_close.py` | your clip over the scene, painting by hand, and that no helper outlives Blender |

Tests with drawn pictures prove that a rule does what was meant. They do not prove that it is the right rule for real film.

## 7. What was measured

| Quantity | Result | How sure |
|---|---|---|
| Hard cutout pictures that came out clean | 135 of 139 | judged by eye during development, on the set used for tuning |
| Evenly spaced cutout pictures that came out clean | 51 of 59 | judged by eye during development |
| Error of the measured shutter | 0.02 too short, corrected | on shots rendered with a known shutter |
| Colour of a person lit "as filmed" under AgX | within 0.02 of the clip, of 1 | one skin tone, in an automatic test |

The first two come from Liminal, the add-on this one grew out of, with the same cutting code. Nothing else in these papers is backed by numbers from an experiment. There was no user study and no comparison with other programs.

## 8. Tuned values

Hundreds of constants in the code were set by looking at pictures and changing a number until they looked right. The most influential are:

| Value | Meaning | Paper |
|---|---|---|
| 0.8 | how much of the person is lit by the scene | 3 |
| 1.15 | how strongly the person's shape is softened for shading | 3 |
| 0.45 m, 1.5 cm | where the shadow body lets light through, and where never | 3 |
| 38 to 62 % | part of the votes that decides an outline | 2 |
| 100 m/s² | what counts as a leap of the track | 1 |

Whoever wants to improve the add-on should begin with these.

## 9. Known weak spots

1. The cutout is not perfect: fingers, hair before dark patterns, very fast turns (paper 2, section 11).
2. Skin colour correction was set on very few people.
3. The camera path is as good as its source. The add-on repairs leaps but not drift.
4. People are measured with a network made for indoor scenes. Far away or outside, distances are rougher.
5. Bodies follow an average adult.
6. The first cutout needs a download of several gigabytes and an Nvidia graphics card to run at a useful speed.

## References

- <a id="ref-cycles"></a>Blender Foundation. *Cycles render engine.* Manual. <https://docs.blender.org/manual/en/latest/render/cycles/index.html>
- <a id="ref-oidn"></a>Intel. *Open Image Denoise.* Software. <https://www.openimagedenoise.org/>

---
[All papers](README.md) · [Before: 3](03-stand-in-and-shadows.md)
