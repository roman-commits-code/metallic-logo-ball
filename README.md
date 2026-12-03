# Metallic Logo Ball

A 3D interpretation of the supplied orange-circle logo, created in Blender. The orange disc becomes a polished metallic sphere, and the dark SVG emblem becomes a raised, closed metallic mesh that follows the sphere's surface.

![Still preview](Logo_Metallic_Ball_preview.png)

## Deliverables

- **`Logo_Metallic_Ball.mp4`** — rendered 5-second rotation, 1080 × 1080 pixels, 30 fps, H.264 (150 frames, no audio).
- **`Logo_Metallic_Ball.blend`** — self-contained Blender scene with the sphere, raised emblem, procedural materials, camera, studio lighting, and animation.
- **`Logo_Metallic_Ball_preview.png`** — higher-sample still preview.
- **`Group 1410122916.svg`** — original supplied logo.
- **`make_logo_ball.py`** — reproducible Blender scene generator.

The original SVG and generator script are also embedded as text blocks inside the `.blend` file; the scene requires no external textures.

## Animation

Frames **1–150** form one seamless 360-degree rotation at 30 fps. Frame 151 is the 360-degree endpoint and is intentionally excluded to avoid a duplicated endpoint. The logo faces the camera on frame 1. The `Logo_ball_rotation` empty rotates the orange sphere and emblem together.

## Open and render

Created and verified in **Blender 5.3.0**, using Cycles with CPU rendering, 24 samples, and denoising. Open `Logo_Metallic_Ball.blend` and choose **Render → Render Animation** to render the same video. The output path is relative to the Blender file: `//Logo_Metallic_Ball.mp4`.

To regenerate the scene, with the SVG alongside the generator:

```bash
blender -b --python make_logo_ball.py -- --preview
```

To render the delivered scene directly:

```bash
blender -b Logo_Metallic_Ball.blend -a
```

Rendering is relatively slow on CPU; GPU Cycles can be selected locally if supported.
