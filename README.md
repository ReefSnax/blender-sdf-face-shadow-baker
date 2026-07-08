# SDF Face Shadow Baker

A Blender script that bakes the input masks for an anime-style SDF face shadow map, no hand painting required. Point it at a face mesh and it renders a sequence of binary shadow masks in UV space. Feed those masks to [akasaki1211/sdf_shadow_threshold_map](https://github.com/akasaki1211/sdf_shadow_threshold_map) and you get the final gradient texture. The output drives face shading in any shader with SDF support: Poiyomi (Light Data → Light Map → SDF), lilToon, UTS-style setups, or the usual Genshin-style custom shaders.

Tested with Blender 4.5.2 LTS. Needs Cycles and nothing else; numpy ships inside Blender.

## What an SDF face map is

Genshin Impact, Honkai, and most games chasing that look don't compute face shadows from geometry at runtime. The face gets a single grayscale texture where each pixel stores the light angle at which that pixel falls into shadow, normalized so that a value of 0.5 means 90 degrees. At runtime the shader compares each pixel's stored value against the current light yaw and gets a clean, art-directed terminator with none of the shading noise a real N·L computation produces on low-poly anime faces.

Hoyo's official maps are hand-authored. Making one by hand means painting 5 to 10 shadow keyframes per face. This script replaces the painting step: the keyframes come from a Cycles bake instead, which gets you most of the way there from geometry alone. Expect to touch up 2 or 3 masks by hand at most, and only if your topology has quirks.

## Pipeline

1. **`bake_sdf_masks.py`** (Blender): a sharp-edged sun sweeps from 0° (front-lit) to 180° (back-lit) in `FRAME_COUNT` steps. At each step the script bakes direct diffuse lighting to the face's UV layout, thresholds it to pure black/white, runs a despeckle pass, and saves a numbered PNG to `//sdf_masks`.
2. **`gen_sdf.bat`** + `ShadowThresholdMap.exe` (from the [releases page](https://github.com/akasaki1211/sdf_shadow_threshold_map/releases) of akasaki1211's tool): interpolates the mask sequence into the final SDF gradient via signed distance fields.
3. Import the result into your engine. For Unity + Poiyomi: single-channel texture, sRGB off, then Shading → Light Data → Light Map Mode → SDF and set the face forward/right axes.

## Usage

Work on a throwaway copy of your .blend. The script swaps materials and restores them afterward, but you'll also be deleting geometry, so a copy is the safe default.

1. Strip the face down to skin. Delete or hide (render visibility, the camera icon) everything that isn't face skin: hair, eyelashes, eyebrows, eyeballs, teeth, ears if separate. Every visible object casts shadows into the bake, and an SDF full of lash shadows will fight your shader's separate hair/lash handling. If those parts live on separate material slots instead of separate objects, list the slot names in `SHADOW_EXCLUDE_MATERIALS` and the script neutralizes them for you.
2. Select the face mesh. It needs a UV map.
3. Open the script in the Scripting tab, adjust the config block, run.
4. Check the console. `Front-lit bake is black` means your model doesn't face the axis set in `MODEL_FACES`. The masks land in `//sdf_masks`, next to the .blend.
5. Eyeball the masks in order. Frame 0 should be almost entirely white, the last frame almost entirely black, and the shadow line should sweep across the face smoothly in between. Paint out anything you don't want (stray cast shadows, blobs) with a hard black/white brush; they're 1-bit images, so cleanup is fast.
6. Copy the masks into an `input` folder next to `ShadowThresholdMap.exe` and run `gen_sdf.bat`. The final map lands in `output\face_sdf.png`.

## Configuration

| Setting | Default | What it does |
|---|---|---|
| `RESOLUTION` | 2048 | Mask size in px. Bake oversized, downscale the final SDF; a 2048 bake downscaled to 1024 has visibly smoother edges than a native 1024 bake. |
| `FRAME_COUNT` | 9 | Masks from 0° to 180° inclusive. 9 gives 22.5° steps, 17 gives 11.25°. Keep it odd so an exact 90° side-lit keyframe exists. More frames mostly improves the nose shadow transition. |
| `THRESHOLD_FRAC` | 0.05 | Shadow cutoff as a fraction of the brightest front-lit pixel. Raise if masks pick up noise, lower if the shadow line sits too far forward. |
| `SAMPLES` | 64 | Cycles samples per bake. The threshold hides most noise, so this stays low. |
| `DESPECKLE` | 2 | Passes of a 3×3 majority filter per mask. Kills isolated specks and 1px slivers without moving the shadow edge. 0 disables. |
| `MODEL_FACES` | `-Y` | World axis the face looks down. `-Y` for most Blender-native and VRM-imported models. |
| `SWEEP_SIGN` | 1 | Which side the light sweeps around. Faces are near-symmetric and shaders mirror the SDF for the opposite side, so either value works. |
| `SHADOW_EXCLUDE_MATERIALS` | lash, brow, eye, teeth, mouth, ear | Material slots matching these substrings are made fully transparent during the bake, so they stop casting onto the skin. |

## Troubleshooting

**Every mask is nearly all white.** Some light source besides the script's sun is flooding the bake. The script already disables the world background and hides scene lights, so if this still happens, look for emissive materials on render-visible objects.

**Masks look shredded or the terminator is garbage.** Recalculate normals first: select all in edit mode, Shift+N. Flipped normals put lit faces in shadow and vice versa, and the damage looks like noise rather than an obvious inversion. This one fix took a test bake from unusable to clean.

**The final SDF has hard bands or stripe wedges.** Stale masks. The exe eats every file in its input folder in filename order, so leftovers from a previous run with a different `FRAME_COUNT` interleave into the sequence out of angle order. The script purges `//sdf_masks` before each bake; purge the exe's `input` folder the same way before copying.

**Spiky shadow shapes on the cheeks.** Lash or brow cards are still casting. See usage step 1.

**Shadow sweeps the wrong direction in the shader.** Re-run the bat with `-r` added, or flip the direction on the shader side.

## Art-directed edits

A baked map is physically honest, which is not always what you want; Hoyo and ArcSys both keep zones like the under-eye area lit past the angle where geometry says shadow. Two ways to get that: paint the patch white in the mid-sweep masks before running the exe (survives regeneration, since masks are the source of truth), or brighten the region in the final SDF with a soft low-opacity dodge (faster, but a re-bake stomps it). Value maps to angle: pushing a region from 0.5 to 0.7 delays its shadow onset from 90° to about 125°.

## Credits

- [akasaki1211/sdf_shadow_threshold_map](https://github.com/akasaki1211/sdf_shadow_threshold_map) does the SDF interpolation. This repo just makes its input.
- The interpolation algorithm comes from [nagakagachi's writeup](https://nagakagachi.hatenablog.com/entry/2024/03/02/140704) on SDF-based transition blending.

## License

MIT. See [LICENSE](LICENSE).
