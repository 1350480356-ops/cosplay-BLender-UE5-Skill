"""Offline prop lookup, isolated Blender intake, source drafts and verification. No cloud calls."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tripo_sources as sources
from tripo_jobs import digest, label, need

FORMATS = {".blend", ".glb", ".fbx", ".gltf", ".obj", ".usd", ".usdz", ".usda", ".usdc",
           ".abc", ".stl", ".ply", ".dae", ".zip", ".7z", ".rar"}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def worker(a, payload):
    exe = a.blender or os.environ.get("BLENDER_BIN") or shutil.which("blender")
    need(exe, "Set --blender to a trusted Blender executable")
    cache = a.cache or os.environ.get("COS_BLENDER_CACHE")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    folder = None
    if cache:
        root = Path(cache).resolve()
        for part in ("Temp", "Cache", "Textures"):
            (root / part).mkdir(parents=True, exist_ok=True)
        folder = root / "Temp"
        env.update({key: str(folder) for key in ("TEMP", "TMP", "TMPDIR", "BLENDER_USER_TEMP")})
        env.update(COS_BLENDER_CACHE=str(root), BLENDER_USER_CACHE=str(root / "Cache"))
    with tempfile.TemporaryDirectory(dir=folder, prefix="cos-intake-") as td:
        cfg = Path(td) / "command.json"
        save(cfg, payload)
        cmd = [str(exe), "--background", "--factory-startup", "--disable-autoexec", "--offline-mode",
               "--python-exit-code", "7", "--python", str(HERE / "tripo_blender.py"), "--", str(cfg)]
        proc = subprocess.run(cmd, env=env, cwd=td, capture_output=True)
        out = cfg.with_name("result.json")
        if proc.returncode or not out.is_file():
            trace = (proc.stdout + proc.stderr).decode("utf-8", "replace")
            raise ValueError("Blender intake failed\n" + trace[-1500:])
        return sources.load(out)


def receive(a):
    model, target = a.model.resolve(strict=True), a.output.resolve()
    need(target.suffix.lower() == ".blend" and not target.exists(), "Choose a new .blend master")
    receipt = target.with_suffix(".readback.json")
    need(not receipt.exists(), "Readback already exists")
    need(math.isfinite(a.height_m) and a.height_m > 0 and a.min_maps >= 0, "Use a measured height in meters")
    meta = sources.inspect_glb(model)
    need(meta["images"] >= a.min_maps, "Source lacks the requested embedded maps")
    h = digest(model)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Stage privately. Exclusive creation keeps a concurrent run from replacing a master.
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".intake-") as tmp:
        staged = Path(tmp) / "master.blend"
        report = worker(a, dict(mode="receive", model=str(model), target=str(staged), sha256=h,
                                asset=label(a.asset), height_m=a.height_m, min_maps=a.min_maps,
                                tags=a.tags))
        need(report["reopened"] and report["blend_sha256"] == digest(staged)
             and h == digest(model) == report["mesh_sha256"], "Intake changed during readback")
        with staged.open("rb") as f, target.open("xb") as out:
            shutil.copyfileobj(f, out)
        need(digest(target) == report["blend_sha256"], "Master copy mismatch")
    save(receipt, report)
    return report


def scan(a):
    a.scene = a.scene.resolve(strict=True)
    sources.valid_blend(a.scene)
    before = digest(a.scene)
    info = worker(a, dict(mode="scan", scene=str(a.scene), frame=a.frame))
    need(before == digest(a.scene), "Scene changed during scan")
    return info, before


def draft(a):
    info, sha = scan(a)
    output = a.output or a.scene.with_suffix(".sources.json")
    need(not a.single_asset_seed or a.seed, "--single-asset-seed needs a legacy --seed file")
    need(output.parent.resolve() == a.scene.parent, "Keep the draft next to the scene")
    names = set(info["objects"])
    items, ids, covered = [], set(), set()
    if a.seed:
        seed = sources.load(a.seed)
        old = seed["items"]
        need(not a.single_asset_seed or (len(old) == 1 and "objects" not in old[0]),
             "Single asset migration only accepts one legacy row without a mapping")
        for old_row in old:
            row = old_row.copy()
            row["id"] = label(row["id"])
            need(row["id"] not in ids, "Duplicate seed ID")
            ids.add(row["id"])
            row["objects"] = [n for n in row.get("objects", []) if n in names]
            if len(old) == 1 and "objects" not in old_row and a.single_asset_seed:
                row["objects"] = sorted(names)
            covered.update(row["objects"])
            if row.get("route") == "reused" and not row.get("source_sha256") and row.get("library_source"):
                row["source_sha256"] = digest(a.seed.parent / row["library_source"])
            row.update(blend=a.scene.name, review="pending")
            items.append(row)
    counter = 0
    for name in sorted(names - covered):
        while True:
            counter += 1
            ident = "prop-%04d" % counter
            if ident not in ids:
                break
        items.append(dict(id=ident, objects=[name], blend=a.scene.name, route="", project_search="",
                          primary_search="", backup_search="", rights="", integration="", review="pending"))
    save(output, dict(schema=sources.SCHEMA, scene_sha256=sha, frame=info["frame"], items=items))
    return dict(path=str(output), originals=len(names), rows=len(items), review="pending")


def check(a):
    info, _ = scan(a)
    return sources.verify(a.scene, [{"name": n, "master_sha256": info["marks"].get(n)}
                                    for n in info["objects"]], frame=info["frame"])


def archive(a):
    model, master = a.model.resolve(strict=True), a.master.resolve(strict=True)
    report = sources.load(master.with_suffix(".readback.json"))
    sources.inspect_glb(model)
    sources.valid_blend(master)
    h, b = digest(model), digest(master)
    need(report.get("schema") == "cos-tripo-readback-1" and report["reopened"] is True
         and (h, b) == (report["mesh_sha256"], report["blend_sha256"]), "Readback mismatch")
    need(a.rights.strip() and a.tags, "Record rights and search tags")
    root = a.library.resolve() / "Tripo" / h
    dest = root / b
    meta = dest / "prop.tripo-asset.json"
    if meta.is_file():
        saved = sources.load(meta)
        need(saved["sha256"] == digest(root / "source.glb") == h and
             saved["blend_sha256"] == digest(dest / "prop.blend") == b, "Stored archive has changed")
        return {"action": "FOUND", "asset": str(meta)}
    dest.mkdir(parents=True, exist_ok=False)
    for src, dst, key in ((model, root / "source.glb", h), (master, dest / "prop.blend", b)):
        if not dst.exists():
            with src.open("rb") as f, dst.open("xb") as out:
                shutil.copyfileobj(f, out)
        need(digest(dst) == key, "Archive hash mismatch")
    save(dest / "prop.readback.json", report)
    save(meta, dict(schema="cos-tripo-asset-1", title=a.title, rights=a.rights, tags=a.tags,
                    sha256=h, blend_sha256=b, blend="prop.blend", review="pending"))
    return {"action": "STORED", "asset": str(meta)}


def find(a):
    """Return candidates, never assume a filename grants rights or proves a usable model."""
    need(1 <= a.limit <= 250 and all(t.strip() for t in a.terms), "Check search terms and limit")
    sources_by_key = {k: list(getattr(a, k)) for k in ("primary", "backup", "catalog", "index")}
    if a.config:
        cfg = sources.load(a.config)
        for k in sources_by_key:
            need(isinstance(cfg.get(k, []), list), "Use a list of paths per source")
            sources_by_key[k].extend(a.config.parent / p for p in cfg.get(k, []))
    terms = [s.casefold().split() for s in a.terms]
    rows, warnings, seen, registry = [], [], set(), {}

    def match(text):
        text = text.casefold()
        return any(all(key in text for key in group) for group in terms)

    def register(file, rec):
        prop = (file.parent / rec["blend"]).resolve()
        need(prop.is_relative_to(file.parent.resolve()) and prop.suffix.lower() == ".blend",
             "Catalog points outside its library")
        jobs_hash = rec.get("blend_sha256")
        sources.token_hash(jobs_hash)
        need(prop not in registry or registry[prop]["blend_sha256"] == jobs_hash, "Conflicting catalog hashes")
        registry[prop] = rec
        return prop

    def tagged(prop):
        return match(" ".join(str(registry[prop].get(k, ""))
                             for k in ("title", "tags", "category", "group", "variant")))

    def hit(kind, path):
        path = path.resolve()
        if path in seen:
            return
        seen.add(path)
        if not path.is_file() or not path.stat().st_size:
            warnings.append("Unresolved candidate " + str(path))
            return
        if any(Path(str(path) + suffix).exists() for suffix in (".aria2", ".part", ".crdownload")):
            warnings.append("Download in progress " + str(path))
            return
        rec = registry.get(path, {})
        row = dict(location="tagged" if rec else kind, path=str(path), title=rec.get("title", path.stem),
                   rights=rec.get("rights", "unverified"), review=rec.get("review", "unverified"))
        if rec.get("id"):
            row["id"] = rec["id"]
        if a.verify:
            before = path.stat()
            row["source_sha256"] = digest(path)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                warnings.append("Candidate is changing " + str(path))
                return
            if rec and rec["blend_sha256"] != row["source_sha256"]:
                warnings.append("Changed library source " + str(path))
                return
        rows.append(row)

    def local_child(p):
        try:
            info = p.lstat()
        except OSError as e:
            warnings.append(str(e))
            return False
        return not (stat.S_ISLNK(info.st_mode) or
                    getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)

    def walk(kind, root):
        if not root.is_dir():
            warnings.append("Unavailable " + str(root))
            return
        start = len(rows)
        for base, dirs, files in os.walk(root, followlinks=False, onerror=lambda e: warnings.append(str(e))):
            folder = Path(base)
            dirs[:] = sorted(x for x in dirs if not x.startswith(".") and
                             local_child(folder / x))
            # Resolve metadata before matching raw names, even if paths overlap across roots.
            for name in files:
                if not name.endswith(".tripo-asset.json") or not local_child(folder / name):
                    continue
                p = folder / name
                rec = sources.load(p)
                if rec.get("schema") == "cos-tripo-asset-1":
                    prop = register(p, rec)
                    if tagged(prop):
                        hit(kind, prop)
            for name in sorted(files):
                if len(rows) - start >= a.limit:
                    warnings.append("Result limit reached in " + str(root))
                    return
                p = folder / name
                if p.suffix.casefold() in FORMATS and not name.startswith(".") and local_child(p):
                    if match(str(p.relative_to(root))):
                        hit(kind, p)

    catalogs = []
    for path in sources_by_key["catalog"]:
        if not path.is_file():
            warnings.append("Unavailable catalog " + str(path))
            continue
        index = sources.load(path)
        need(index["schema"] == "tripo-search-v1", "Unexpected Tripo catalog")
        catalogs.append([register(path, rec) for rec in index["assets"]])
    walk("project", a.project)
    for kind in ("primary", "backup"):
        if not sources_by_key[kind]:
            warnings.append("No " + kind + " configured")
        if kind == "backup":
            for catalog in catalogs:
                start = len(rows)
                for prop in catalog:
                    if tagged(prop):
                        hit(kind, prop)
                    if len(rows) - start >= a.limit:
                        warnings.append("Catalog limit reached")
                        break
        for root in sources_by_key[kind]:
            walk(kind, root)
    for db in sources_by_key["index"]:
        if not db.is_file():
            warnings.append("Missing asset index " + str(db))
            continue
        con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            con.execute("PRAGMA trusted_schema=OFF")
            start = len(rows)
            for row in con.execute("SELECT file,models,tokens,names FROM inventory "
                                   "WHERE status NOT IN ('pending','unreadable','encrypted')"):
                if match(" ".join(str(v) for v in row)):
                    hit("index", Path(row[0]))
                    if len(rows) - start >= a.limit:
                        warnings.append("Index limit reached")
                        break
        finally:
            con.close()
    return {"candidates": rows, "warnings": warnings, "action": "REVIEW_SEARCH", "submitted": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    p = sub.add_parser("find")
    p.add_argument("terms", nargs="+")
    p.add_argument("--project", type=Path, required=True)
    for key in ("primary", "backup", "catalog", "index"):
        p.add_argument("--" + key, type=Path, action="append", default=[])
    p.add_argument("--config", type=Path)
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--verify", action="store_true")
    for name in ("receive", "draft", "check"):
        p = sub.add_parser(name)
        p.add_argument("--blender")
        p.add_argument("--cache", type=Path)
        if name == "receive":
            p.add_argument("model", type=Path)
            p.add_argument("output", type=Path)
            p.add_argument("--height-m", required=True, type=float)
            p.add_argument("--asset", required=True)
            p.add_argument("--tags", nargs="+", default=[])
            p.add_argument("--min-maps", type=int, default=0)
        else:
            p.add_argument("scene", type=Path)
            p.add_argument("--frame", type=int)
            if name == "draft":
                p.add_argument("--seed", type=Path)
                p.add_argument("--single-asset-seed", action="store_true", help="Legacy single prop only")
                p.add_argument("--output", type=Path)
    p = sub.add_parser("archive")
    p.add_argument("model", type=Path)
    p.add_argument("master", type=Path)
    p.add_argument("--library", required=True, type=Path)
    p.add_argument("--title", required=True)
    p.add_argument("--rights", required=True)
    p.add_argument("--tags", required=True, nargs="+")
    a = parser.parse_args()
    result = {"receive": receive, "draft": draft, "check": check,
              "archive": archive, "find": find}[a.command](a)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError, sqlite3.Error) as e:
        sys.exit("TRIPO_STOP " + str(e))
