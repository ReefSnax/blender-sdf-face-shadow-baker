"""
Bake Genshin-style binary face shadow masks (in UV space) for SDF generation.
Blender 4.5 LTS / Cycles.

Usage:
  1. Open a COPY of your .blend. The script swaps materials and restores them,
     but run it on a copy anyway.
  2. Hide anything that shouldn't cast shadows onto the face (hair, ears,
     eyelashes, body) using the RENDER visibility toggle (camera icon).
     Genshin SDFs only contain nose/brow/cheek self-shadowing.
  3. Select the face mesh (it needs a UV map), set the config below,
     run from the Scripting tab.
  4. Output: numbered PNGs in //sdf_masks (next to the .blend).
     Feed them, in order, to akasaki1211/sdf_shadow_threshold_map to get
     the final SDF texture for Poiyomi.

Frame 0 = light from dead ahead (should be ~all white).
Last frame = light from behind (should be ~all black).
"""

import bpy
import os
import math
import numpy as np

# ----------------------------- config ---------------------------------------

OUTPUT_DIR     = bpy.path.abspath("//sdf_masks")
RESOLUTION     = 2048     # bake oversized; the SDF gets downscaled at the end
FRAME_COUNT    = 9        # masks at 0..180 deg inclusive (9 -> every 22.5 deg)
THRESHOLD_FRAC = 0.05     # shadow cutoff, as a fraction of the brightest
                          # front-lit pixel. Raise if masks look noisy,
                          # lower if the shadow line creeps too far forward.
SAMPLES        = 64
DESPECKLE      = 2        # 3x3 majority-filter passes on each mask.
                          # Removes salt-and-pepper noise and hairline
                          # shadow slivers. 0 to disable.
BAKE_MARGIN    = 8        # px of island bleed
MODEL_FACES    = '-Y'     # which world axis the face looks down:
                          # '-Y' (Blender/most imports), '+Y', '+X', '-X'
SWEEP_SIGN     = 1        # 1 or -1: which side the light sweeps around.
                          # Faces are near-symmetric and Poiyomi mirrors the
                          # SDF for the other side, so either works.
SHADOW_EXCLUDE_MATERIALS = ['lash', 'brow', 'eye', 'teeth', 'mouth', 'ear']
                          # Material slots whose name contains any of these
                          # (case-insensitive) are made fully transparent
                          # during the bake: they cast no shadows and their
                          # UV islands bake black. Only works if the mesh
                          # has separate material slots -- see note below.

# -----------------------------------------------------------------------------

BASE_YAW = {'-Y': 0.0, '+Y': 180.0, '+X': 90.0, '-X': 270.0}[MODEL_FACES]


def despeckle(mask2d, passes):
    """3x3 majority vote: a pixel takes whichever value >=5 of its 9
    neighbors have. Kills isolated specks and 1px slivers, keeps the
    terminator edge position intact."""
    for _ in range(passes):
        acc = np.zeros_like(mask2d)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                acc += np.roll(np.roll(mask2d, dy, axis=0), dx, axis=1)
        mask2d = (acc >= 5).astype(np.float32)
    return mask2d


def main():
    obj = bpy.context.active_object
    if obj is None or obj.type != 'MESH':
        raise RuntimeError("Select the face mesh first.")
    if not obj.data.uv_layers:
        raise RuntimeError("Face mesh has no UV map.")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    # Purge stale masks. Leftovers from a run with a different FRAME_COUNT
    # get different filenames, interleave into the sequence out of angle
    # order, and wreck the SDF interpolation.
    for f in os.listdir(OUTPUT_DIR):
        if f.lower().endswith('.png'):
            os.remove(os.path.join(OUTPUT_DIR, f))

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = SAMPLES

    # Kill ambient light. The world background counts as DIRECT light in
    # Cycles bakes and floods every mask white. Same for any scene lights.
    prev_world = scene.world
    scene.world = None
    other_lights = [o for o in scene.objects
                    if o.type == 'LIGHT' and not o.hide_render]
    for o in other_lights:
        o.hide_render = True

    # --- bake target image ---
    img = bpy.data.images.new(
        "SDF_BakeTarget", RESOLUTION, RESOLUTION,
        alpha=False, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'

    # --- bake material: plain white diffuse + image target node ---
    mat = bpy.data.materials.new("SDF_BakeMat")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfDiffuse')
    bsdf.inputs['Color'].default_value = (1, 1, 1, 1)
    mat.node_tree.links.new(bsdf.outputs[0], out.inputs['Surface'])
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = img
    nodes.active = tex

    # --- no-shadow material for excluded slots (lashes, brows, etc.) ---
    # Pure Transparent BSDF passes shadow rays untouched, so these faces
    # stop casting onto the skin. They still need the image node so the
    # bake operator accepts them; their islands just bake black.
    clear = bpy.data.materials.new("SDF_NoShadowMat")
    clear.use_nodes = True
    cn = clear.node_tree.nodes
    cn.clear()
    cout = cn.new('ShaderNodeOutputMaterial')
    cbsdf = cn.new('ShaderNodeBsdfTransparent')
    clear.node_tree.links.new(cbsdf.outputs[0], cout.inputs['Surface'])
    ctex = cn.new('ShaderNodeTexImage')
    ctex.image = img
    cn.active = ctex

    def is_excluded(m):
        name = (m.name if m else '').lower()
        return any(k.lower() in name for k in SHADOW_EXCLUDE_MATERIALS)

    # --- swap materials, remember originals ---
    added_slot = False
    if not obj.material_slots:
        obj.data.materials.append(mat)
        added_slot = True
        originals = []
    else:
        originals = [s.material for s in obj.material_slots]
        for s in obj.material_slots:
            s.material = clear if is_excluded(s.material) else mat
        excluded = [m.name for m in originals if is_excluded(m)]
        print("Shadow-excluded slots:", excluded if excluded else "none")

    # --- sun ---
    sun_data = bpy.data.lights.new("SDF_Sun", 'SUN')
    sun_data.energy = 1.0
    sun_data.angle = 0.0  # razor-sharp terminator
    sun = bpy.data.objects.new("SDF_Sun", sun_data)
    scene.collection.objects.link(sun)

    # selection state for the bake operator
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    npx = RESOLUTION * RESOLUTION * 4
    buf = np.empty(npx, dtype=np.float32)
    ref_max = None

    try:
        angles = np.linspace(0.0, 180.0, FRAME_COUNT)
        for i, ang in enumerate(angles):
            yaw = BASE_YAW + SWEEP_SIGN * ang
            sun.rotation_euler = (math.radians(90), 0, math.radians(yaw))

            bpy.ops.object.bake(
                type='DIFFUSE', pass_filter={'DIRECT'},
                margin=BAKE_MARGIN, use_clear=True)

            img.pixels.foreach_get(buf)
            px = buf.reshape(-1, 4)

            if ref_max is None:  # calibrate threshold on the front-lit frame
                ref_max = float(px[:, 0].max())
                if ref_max <= 0:
                    raise RuntimeError(
                        "Front-lit bake is black. Check MODEL_FACES, and that "
                        "nothing hidden-in-viewport is still render-enabled "
                        "and blocking the light.")

            mask = (px[:, 0] > THRESHOLD_FRAC * ref_max).astype(np.float32)
            if DESPECKLE > 0:
                mask = despeckle(
                    mask.reshape(RESOLUTION, RESOLUTION), DESPECKLE).ravel()
            px[:, 0] = px[:, 1] = px[:, 2] = mask
            px[:, 3] = 1.0
            img.pixels.foreach_set(px.ravel())

            path = os.path.join(OUTPUT_DIR, f"mask_{i:02d}_{int(ang):03d}deg.png")
            img.filepath_raw = path
            img.file_format = 'PNG'
            img.save()
            print(f"[{i + 1}/{FRAME_COUNT}] {yaw:.1f} deg yaw -> {path}")

    finally:
        # restore materials
        if added_slot:
            obj.data.materials.clear()
        else:
            for s, m in zip(obj.material_slots, originals):
                s.material = m
        # remove helpers
        bpy.data.objects.remove(sun)
        bpy.data.lights.remove(sun_data)
        bpy.data.materials.remove(mat)
        bpy.data.materials.remove(clear)
        bpy.data.images.remove(img)
        scene.world = prev_world
        for o in other_lights:
            o.hide_render = False
        scene.render.engine = prev_engine

    print(f"Done. {FRAME_COUNT} masks in {OUTPUT_DIR}")


main()
