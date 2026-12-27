"""Project-side source verification for Blender production. No network or scoring."""
from collections import Counter
import json
import math
from pathlib import Path
import struct

import tripo_jobs as jobs
from tripo_jobs import need, digest, fingerprint, token_hash

SCHEMA = "cos-sources-1"
RESULT = "cos-sources-result-1"
ROUTES = ("reused", "TripoSG", "Tripo Studio", "structure", "manual", "alternative")
STRUCTURES = ("interface", "measured", "rig", "procedural", "simulation")
SEARCH = ("project_search", "primary_search", "backup_search")
PLACEHOLDERS = {"", "-", "?", "todo", "tbd", "pending", "unknown", "待补", "待填", "未查", "未检索"}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        need(k not in obj, "Duplicate JSON key")
        obj[k] = v
    return obj


def load(path):
    return json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=unique)


def text(row, key):
    v = row.get(key)
    need(isinstance(v, str) and v.casefold().strip() not in PLACEHOLDERS, "Complete " + key)
    return v


def inspect_glb(path):
    """Read metadata before starting Blender. Accept embedded meshopt fallback buffers."""
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as f:
        need(path.suffix.lower() == ".glb" and size >= 32 and
             f.read(12) == struct.pack("<4sII", b"glTF", 2, size), "Invalid GLB v2 length/header")
        length, typ = struct.unpack("<I4s", f.read(8))
        need(typ == b"JSON" and 0 < length <= min(size - 28, 64 * 1024**2)
             and length % 4 == 0, "Invalid GLB metadata")
        data = json.loads(f.read(length).decode("utf-8"), object_pairs_hook=unique)
        n, typ = struct.unpack("<I4s", f.read(8))
        need(typ == b"BIN\0" and n > 0 and n % 4 == 0 and f.tell() + n == size,
             "Incomplete embedded binary")
    need(data["asset"]["version"] == "2.0" and data.get("meshes") and data.get("nodes")
         and not data.get("animations") and not data.get("skins"), "Static mesh required")
    buffers = data["buffers"]
    need(0 <= n - buffers[0]["byteLength"] <= 3 and all(
        b.get("extensions", {}).get("EXT_meshopt_compression", {}).get("fallback") is True
        for b in buffers[1:]), "GLB buffer mismatch")

    def embedded(v):
        if isinstance(v, dict):
            need("uri" not in v, "Pack buffers and images inside the GLB before receiving")
            for child in v.values():
                embedded(child)
        elif isinstance(v, list):
            for child in v:
                embedded(child)
    embedded(data)
    images = data.get("images", [])
    need(all("bufferView" in im for im in images), "Missing embedded image")
    return {"meshes": len(data["meshes"]), "images": len(images),
            "materials": len(data.get("materials", []))}


def valid_blend(path):
    with path.open("rb") as src:
        magic = src.read(7)
    need(path.suffix.lower() == ".blend" and
         (magic == b"BLENDER" or magic.startswith((b"\x28\xb5\x2f\xfd", b"\x1f\x8b"))),
         "Expected a Blender file")


def confirm_model(row, file, sha):
    glb = file("model")
    meta = inspect_glb(glb)
    h = sha(glb)
    need(h == text(row, "mesh_sha256"), "Generated mesh changed")
    if row["route"] == "TripoSG":
        ref = file("input")
        rec = load(file("receipt"))
        need(rec.get("schema") == "tripo-local-1" and rec["provider"] == "TripoSG"
             and rec["mesh_sha256"] == h and rec["source_sha256"] == sha(ref),
             "TripoSG input or mesh does not match its generation receipt")
    else:
        ledger = jobs.read(file("ledger", pin=False))
        steps = ledger["jobs"][row["id"]]
        src, out = steps["generate"], steps["export"]
        need(src["state"] == out["state"] == "succeeded" and src["channel"] == row["channel"]
             and out["mesh_sha256"] == h, "Studio operation chain does not match")
        existing = src.get("existing") is True
        if existing:
            need(sha(file("lookup_proof")) == src["lookup_sha256"], "Existing model evidence changed")
        else:
            need(src["input_sha256"] == sha(file("input")), "Studio input changed")
        if row["channel"] == "mcp":
            need((existing or src["task"] == text(row, "task_id")) and
                 (src["result"], out["task"], out["result"]) ==
                 tuple(text(row, k) for k in ("model_id", "export_task_id", "export_id")),
                 "Keep separate MCP generation, model, export task and export IDs")
        else:
            need(src["result"] == text(row, "workspace_id")
                 and (existing or sha(file("creation_proof")) == src["evidence_sha256"])
                 and sha(file("export_proof")) == out["evidence_sha256"], "Missing Studio web proof")
        need(sha(file("approval")) == ledger["approval_sha256"], "Approval changed")
        if src.get("variant_approval_sha256"):
            need(sha(file("variant_approval")) == src["variant_approval_sha256"], "Variant approval changed")
    master = file("master")
    valid_blend(master)
    proof = load(file("readback"))
    need(proof.get("schema") == "cos-tripo-readback-1" and proof["reopened"] is True
         and proof["blend_sha256"] == sha(master) and proof["mesh_sha256"] == h
         and proof["faces"] > 0 and proof["objects"] > 0
         and math.isfinite(proof["height_m"]) and proof["height_m"] > 0
         and proof["images"] >= meta["images"]
         and (not meta["images"] or (proof["materials"] and proof["uv_meshes"])),
         "Use tripo_flow.py receive and retain its original master and readback")
    return h


def verify(scene, objects=None, frame=None):
    """Hash only the sources used. Nothing from a Studio job is sent to the reviewer."""
    scene = Path(scene).resolve(strict=True)
    valid_blend(scene)
    path = scene.with_suffix(".sources.json")
    need(path.is_file(), "Missing " + path.name + ". Run tripo_flow.py draft, review each route, then check.")
    manifest = digest(path)
    data = load(path)
    need(data.get("schema") == SCHEMA, "Upgrade the source draft with tripo_flow.py draft --seed")
    need(data.get("scene_sha256") == digest(scene), "Scene changed. Refresh the source draft and recheck.")
    if frame is not None:
        need(data.get("frame") == frame, "Draft is for a different frame. Refresh it with --frame.")
    items = data.get("items")
    need(isinstance(items, list) and items, "Empty asset inventory")
    seen, owners, cache, hashes, mapped = set(), {}, {}, {}, {}
    counts = Counter()

    def sha(p):
        if p not in cache:
            cache[p] = digest(p)
        return cache[p]

    for row in items:
        ident = jobs.label(text(row, "id"))
        try:
            need(ident not in seen, "Duplicate asset ID")
            seen.add(ident)
            names = row.get("objects")
            need(isinstance(names, list) and names, "Map the Blender object names")
            for name in names:
                need(isinstance(name, str) and name.strip() and name not in owners,
                     "Empty or duplicate Blender object assignment")
                owners[name] = ident
            for key in (*SEARCH, "rights", "integration"):
                text(row, key)
            if "blend" in row:
                need((scene.parent / text(row, "blend")).samefile(scene), "Wrong working scene")
            route = text(row, "route")
            need(route in ROUTES, "Missing prop requires TripoSG or Tripo Studio")
            counts[route] += 1
            hashes[ident] = {}

            def file(k, pin=True):
                p = (scene.parent / text(row, k)).resolve(strict=True)
                need(p.is_file() and p.stat().st_size and not p.samefile(scene),
                     "Keep a separate nonempty original for " + k)
                if pin:
                    hashes[ident][k] = sha(p)
                return p

            if route == "reused":
                need(sha(file("library_source")) == text(row, "source_sha256"), "Library source changed")
            elif route == "structure":
                need(text(row, "kind") in STRUCTURES, "Use only for technical construction or effects")
                text(row, "basis")
            else:
                for key in ("online_search", "missing_reason"):
                    text(row, key)
                if route in ("manual", "alternative"):
                    text(row, "exception_authorization")
                    file("failure_record")
                    file("authorization_record")
                    need(hashes[ident]["failure_record"] != hashes[ident]["authorization_record"],
                         "Keep distinct failure and exception evidence")
                else:
                    mapped[ident] = confirm_model(row, file, sha)
                    if route == "Tripo Studio":
                        hashes[ident]["operation"] = fingerprint(jobs.read(file("ledger", False))["jobs"][ident])
            need(row.get("review") == "pass", "Geometry/integration review is pending")
        except (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError) as exc:
            raise ValueError(ident + " / " + str(exc)) from exc

    if objects is not None:
        actual = {o["name"] for o in objects}
        need(actual == set(owners), "Unmapped or obsolete Blender objects " +
             str(sorted(actual.symmetric_difference(owners))[:6]))
        for obj in objects:
            mark = obj.get("master_sha256")
            if mark:
                ident = owners[obj["name"]]
                need("library_source" in hashes[ident] or mark == mapped.get(ident),
                     "Wrong generated master or route on " + obj["name"])
    need(manifest == digest(path), "Source sheet changed during verification")
    return dict(schema=RESULT, scene_sha256=data["scene_sha256"], manifest_sha256=manifest,
                evidence_sha256=fingerprint(hashes), assets=len(items), originals=len(owners),
                routes=dict(sorted(counts.items())))


def summary(report):
    if report is None:
        return None
    counts = report["routes"]
    need(report.get("schema") == RESULT and isinstance(counts, dict) and counts
         and set(counts) <= set(ROUTES) and all(type(v) is int and v > 0 for v in counts.values())
         and type(report["assets"]) is int and sum(counts.values()) == report["assets"]
         and type(report["originals"]) is int and report["originals"] >= report["assets"],
         "Invalid asset totals")
    for key in ("scene_sha256", "manifest_sha256", "evidence_sha256"):
        token_hash(report[key])
    return {"assets": report["assets"], "originals": report["originals"], "routes": counts}


def verify_capture(inv, scene=None, archive=False):
    rep = inv.get("sources")
    if rep is None:  # pre-1.3 archives never assert provenance
        return
    summary(rep)
    need(rep["scene_sha256"] == inv["source_sha256"] and
         rep["originals"] == len({o["name"] for o in inv["objects"]}), "Source inventory mismatch")
    if scene is not None and not archive:
        need(verify(scene, inv["objects"], inv.get("frame")) == rep, "Source evidence changed. Recapture the regions.")
