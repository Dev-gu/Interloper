![Interloper: a film character, half in her own film and half in a 3D loft](pictures/cover.jpg)

# Interloper

**Cut people out of ordinary video and stand them in your own 3D scene. In Blender, without a green screen.**

Film somebody in a living room. Interloper cuts them out, works out how far away every part of them is, and puts them into whatever scene you have open. They are lit by your lamps, throw a shadow on your floor, go behind your objects, and the 3D camera moves as the real one did.

### [⬇ Download the add-on](https://github.com/Dev-gu/Interloper/releases/latest)

| What goes in | What you get |
|---|---|
| A clip from the phone app **CamTrack AR** | the camera's movement comes with it |
| Any video from a **tripod** | height and tilt of the camera are measured from the floor in the picture, or you say them |
| Any video **you tracked yourself** in Blender | your camera is used exactly as it is |

## See it

**From video to scene.** The girl is cut out of a finished film, mountains and all. No green screen, and nothing was painted by hand.

![Four steps: the video, the cutout, the measured distance, and the girl in a 3D loft behind a cardboard box](pictures/steps.jpg)

**Your lights light her.** It is the same cutout twice. Only the lamps in the scene were changed.

![The same shot in afternoon sun and in neon light](pictures/light.jpg)

**Everything is in one tab** in Blender's 3D view.

![Blender with the Interloper tab open](pictures/panel.jpg)

<sub>The girl is a 3D character from the open film [*Spring*](https://commons.wikimedia.org/wiki/File:Spring_-_Blender_Open_Movie.webm) by Blender Studio, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); she was cut out of it and put into another scene. Models and materials of the loft: [Poly Haven](https://polyhaven.com), CC0. These pictures may be used under CC BY 4.0 too.</sub>

## What it does

- **Cuts out everybody, or just a hand.** Six AI models check each other, so one model's mistake does not end up in your film. Everything runs on your own graphics card, and no picture leaves your computer.
- **Gives them a shape.** Every point of a person lies as far away as it was measured, so your light falls on them as on a body and not as on a cardboard figure.
- **Real shadows.** An unseen body follows their arms, hands, legs and feet, and throws the shadow. Feet touch the floor.
- **The same blur and colours.** It measures how long the camera's shutter was open and blurs your scene alike. What was filmed keeps its colours under AgX, Filmic or any other look.
- **Repairs.** Click away a poster that was taken for a person. Paint over a hole, and the real edge is found and followed through the pictures around.
- **Fits the shot into your scene.** Put it on the floor with one button, and let it check whether the camera goes through a wall.
- **Several clips** one after the other, with sound, rendered to one video.

It makes no scene for you: bring your own. If you want endless Backrooms round the people, that is its sister, [Liminal](https://github.com/Dev-gu/Liminal).

## What you need

- Windows 10 or 11, 64 bit
- Blender 5.0 or newer (made and tested with 5.3)
- an NVIDIA graphics card, best with 12 GB of memory, for cutting people out
- 9 GB of free disk for the AI files, and room for the pictures of your clips

## Start

1. Download `interloper.zip` from the [latest release](https://github.com/Dev-gu/Interloper/releases/latest) and drag it into Blender.
2. In the 3D view press **N**, open the tab **Interloper**, and press **Get AI files** once (8.7 GB). If you have Liminal, its files are used and only what is missing is added to them.
3. Put the 3D cursor on the floor of your scene where the camera shall stand.
4. Press **Import and cut people out** and pick your video.
5. Press **Render video**.

The [guide](GUIDE.md) explains every button. The [papers](papers/README.md) explain how it works, with the mathematics and an honest list of what goes wrong.

## Not for commercial use, because of the models

The code is free under the **GPL 3 or later**. But two of the models it fetches, MatAnyone 2 and SAM2Matting, may only be used **non-commercially**. So may what you cut out with them. Names, links and terms are in [THIRD_PARTY](THIRD_PARTY.md).

Only cut out people who are fine with it.

## For developers

```
addon/interloper/      the add-on; ai/ runs outside of Blender
tests/                 each file says in its first line how to run it
papers/                how it works
pack.sh                makes interloper.zip
```
