# How Interloper works

*Four papers on cutting people out of ordinary video and standing them in a 3D scene, with the mathematics.*

They are written from the code, and each names the files it describes, so everything can be checked. They are technical notes in the style of research papers. Nobody has peer-reviewed them. Where a number was found by trying until it looked right, they say so. Where something does not work well, they say that too.

| | Paper | In one sentence |
|---|---|---|
| 1 | [The camera that filmed](01-camera.md) | From a phone's tracking, a tripod or your own track to a camera in your scene |
| 2 | [Cutting people out without a green screen](02-cutout.md) | Several models that check each other, clean edges, and light taken off |
| 3 | [A body made of light and shadow](03-stand-in-and-shadows.md) | How a flat cutout gets a shape, a distance, a shadow and the right colours |
| 4 | [From one button to a finished film](04-rendering-and-results.md) | Rendering, tests, measured results and known weak spots |

**[References](REFERENCES.md)**: every published paper, model and program it builds on, with links and licences.

They began as papers 4, 5, 6 and 10 of [Liminal](https://github.com/Dev-gu/Liminal/tree/main/papers), which makes its own rooms round the people. Here they are changed to fit any scene, and the parts on plain video, tracked cameras, the look of the scene and the checks are new.

## Signs used everywhere

| Sign | Meaning |
|---|---|
| m, s | metres, seconds. One Blender unit is one metre and up is $`z`$ |
| $`\mathrm{clamp}(x,a,b)`$ | $`x`$, but at least $`a`$ and at most $`b`$ |
| $`\alpha`$ | how much of a pixel belongs to a person, from 0 to 1 |
| $`Z`$ | the zoom: focal length in widths of the picture |
| $`\mathbf p,\ \mathbf n`$ | a point, a surface normal |
| $`G_\sigma`$ | a Gaussian blur with the standard deviation $`\sigma`$ |

If the formulas appear as plain text, the program showing this page does not support them. GitHub does.

## Using this

The papers and the figure were written for this project and are under the GPL, version 3 or later, like the add-on. The models it downloads have their own licences, and three of them do not allow commercial use: see [THIRD_PARTY](../THIRD_PARTY.md).
