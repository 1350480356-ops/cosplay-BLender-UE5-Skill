# SPDX-FileCopyrightText: 2026 COS Backplate Lab contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# Provided without warranty. See LICENSES/GPL-3.0-or-later.txt.

"""Run only in the background subprocess created by tripo_flow.py."""
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tripo_sources import digest, inspect_glb, need


def configure():
    cache = os.environ.get("COS_BLENDER_CACHE")
    if cache:
        prefs = bpy.context.preferences.filepaths
        for field, part in (("temporary_directory", "Temp"), ("render_cache_directory", "Cache"),
                            ("texture_cache_directory", "Textures")):
            if hasattr(prefs, field):
                setattr(prefs, field, str(Path(cache) / part))


def scan(scene, frame):
    from detail_capture import NON_RENDERABLE
    if frame is not None:
        scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    names = {o.name_full for o in scene.objects if o.type not in NON_RENDERABLE}
    marks = {o.name_full: o["cos_master_sha256"] for o in scene.objects
             if o.type not in NON_RENDERABLE and o.get("cos_master_sha256")}
    for row in graph.object_instances:
        if row.is_instance and row.object.type not in NON_RENDERABLE:
            obj = row.object.original
            names.add(obj.name_full)
            if obj.get("cos_master_sha256"):
                marks[obj.name_full] = obj["cos_master_sha256"]
    need(names, "No renderable subjects")
    return {"objects": sorted(names), "marks": marks, "frame": scene.frame_current}


def bounds(objects):
    # Exact transformed vertices avoid floating a tilted prop on a rotated bounding box.
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for obj in objects:
        pts = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
        obj.data.vertices.foreach_get("co", pts)
        transform = np.asarray(obj.matrix_world, dtype=np.float64)
        xyz = pts.reshape(-1, 3) @ transform[:3, :3].T + transform[:3, 3]
        lo = np.minimum(lo, xyz.min(axis=0))
        hi = np.maximum(hi, xyz.max(axis=0))
    need(np.isfinite([lo, hi]).all() and hi[2] > lo[2], "Empty or invalid coordinates")
    return lo, hi


def meshes():
    bpy.context.view_layer.update()
    parts = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    need(parts and all(len(o.data.polygons) for o in parts), "Expected polygonal static meshes")
    return parts


def receive(cfg):
    source, target = Path(cfg["model"]), Path(cfg["target"])
    meta = inspect_glb(source)
    need(digest(source) == cfg["sha256"] and not target.exists(), "Input or output changed")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    configure()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1
    scene.render.filepath = "//renders/"
    result = bpy.ops.import_scene.gltf(filepath=str(source), merge_vertices=False, import_pack_images=True)
    need("FINISHED" in result, "glTF import failed")
    originals = list(scene.objects)
    need(all(o.type in ("MESH", "EMPTY") for o in originals), "Remove cameras, lights and rigs")
    lo, hi = bounds(meshes())
    scale = cfg["height_m"] / float(hi[2] - lo[2])
    group = bpy.data.collections.new(cfg["asset"])
    scene.collection.children.link(group)
    pivot = bpy.data.objects.new("Ground", None)
    group.objects.link(pivot)
    pivot.empty_display_size = cfg["height_m"] / 10
    pivot["cos_master_sha256"] = cfg["sha256"]
    carrier = bpy.data.objects.new("Normalized", None)
    group.objects.link(carrier)
    carrier.parent = pivot
    carrier.scale = (scale,) * 3
    offset = (lo + hi) / 2
    offset[2] = lo[2]
    carrier.location = (-offset * scale).tolist()
    carrier.empty_display_size = float(hi[2] - lo[2]) / 25
    for obj in originals:
        group.objects.link(obj)
        for owner in list(obj.users_collection):
            if owner != group:
                owner.objects.unlink(obj)
        if obj.parent is None:
            obj.parent = carrier
        obj["cos_master_sha256"] = cfg["sha256"]
    group.asset_mark()
    group.asset_data.description = "Static prop · {:.4g} m · integration review pending".format(cfg["height_m"])
    for word in cfg["tags"]:
        group.asset_data.tags.new(word)
    before = sum(len(obj.data.polygons) for obj in meshes())
    bpy.ops.file.pack_all()
    need(not target.exists() and "FINISHED" in bpy.ops.wm.save_as_mainfile(
        filepath=str(target), compress=False, check_existing=True), "Could not save new master")
    need("FINISHED" in bpy.ops.wm.open_mainfile(filepath=str(target), load_ui=False,
                                                 use_scripts=False), "Master could not be reopened")
    configure()
    parts = meshes()
    lo, hi = bounds(parts)
    tol = max(1e-6, cfg["height_m"] * 0.0001)
    need(abs(lo[2]) < tol and abs(hi[2] - cfg["height_m"]) < tol and
         np.max(np.abs((hi + lo)[:2])) < tol * 2, "Ground or height mismatch")
    faces = sum(len(obj.data.polygons) for obj in parts)
    need(before == faces and all(o.get("cos_master_sha256") == cfg["sha256"] for o in parts),
         "Missing mesh data or source mark")
    mats = {s.material for obj in parts for s in obj.material_slots if s.material}
    maps = {n.image for mat in mats if mat.node_tree for n in mat.node_tree.nodes
            if n.type == "TEX_IMAGE" and n.image}
    need(all(im.packed_file and min(im.size) > 0 for im in maps), "Broken or unpacked texture")
    need(len(maps) >= max(meta["images"], cfg["min_maps"]), "Missing required embedded textures")
    uv = sum(bool(obj.data.uv_layers) for obj in parts)
    need(not maps or uv > 0, "Texture without UVs")
    need(any(c.asset_data and all(o.name in c.objects for o in parts)
             for c in bpy.data.collections), "Collection was not saved as an asset")
    return dict(schema="cos-tripo-readback-1", reopened=True, mesh_sha256=cfg["sha256"],
                blend_sha256=digest(target), objects=len(parts), faces=faces, materials=len(mats),
                images=len(maps), map_sizes=sorted([list(m.size) for m in maps]), uv_meshes=uv,
                height_m=float(hi[2] - lo[2]), ground_m=float(lo[2]),
                mesh_names=sorted(o.name_full for o in parts), blender=bpy.app.version_string,
                review="pending")


def main():
    need(bpy.app.background and not bpy.data.filepath and "--" in sys.argv, "Use tripo_flow.py only")
    entry = Path(sys.argv[sys.argv.index("--") + 1])
    config = json.loads(entry.read_text("utf-8"))
    configure()
    if config["mode"] == "scan":
        need("FINISHED" in bpy.ops.wm.open_mainfile(filepath=config["scene"], load_ui=False,
                                                     use_scripts=False), "Cannot open working scene")
        configure()
        data = scan(bpy.context.scene, config.get("frame"))
    else:
        need(config["mode"] == "receive", "Unknown operation")
        data = receive(config)
    with entry.with_name("result.json").open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
