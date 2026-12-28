"""Package only the explicitly listed public files into a single reproducible installation archive."""
import argparse
import ast
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
NAME = 'cos-backplate-lab'
VERSION = '1.2.6'
LIST = ROOT / 'tools' / 'release-files.txt'
REPO_ONLY = {'.gitignore', '.gitattributes', 'tools/bundle.py', 'tools/release-files.txt'}
DOC_ART = 'docs/capabilities-zh.png'


def approved_files():
    result = {}
    keys = set()
    for line in LIST.read_text(encoding='utf-8').splitlines():
        name = line.strip()
        if not name or name.startswith('#'):
            continue
        rel = PurePosixPath(name)
        if (rel.is_absolute() or '..' in rel.parts or ':' in name or '\\' in name or
                name != rel.as_posix() or name.casefold() in keys or '.git' in rel.parts):
            raise ValueError(f'Invalid or duplicated release path {name!r}')
        path = ROOT / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f'Missing file or external link {name!r}')
        keys.add(name.casefold())
        data = path.read_bytes()
        if name.startswith("assets/photo-bench/") and name.endswith(".jpg"):
            if not re.fullmatch(r"assets/photo-bench/PH[0-9]{2}[.]jpg",name):
                raise ValueError("Unexpected photographic reference")
        elif name != DOC_ART:
            text = data.decode('utf-8')
            if re.search(r'(?im)(?:(?<![\w\\])[A-Za-z]:[\\/]|file:[/]{2}|(?:^|\s)/(?:Users|home)/[^/\s]+/)', text):
                raise ValueError(f'Review local path in {name}')
        result[name] = data
    for essential in ('LICENSE', 'NOTICE.md', 'LICENSES/GPL-3.0-or-later.txt',
                      'LICENSES/blender-skills-MIT.txt', 'scripts/cloth_fit.py',
                      'tests/cloth_blender.py', 'tests/cloth_report.py',
                      'scripts/recast_mesh.py', 'scripts/recast_source_blender.py',
                      'SKILL.md', 'README.md', 'agents/openai.yaml', 'assets/review.html',
                      'assets/detail.html', 'scripts/blender_print.py', 'scripts/print_density.py',
                      'scripts/review_flow.py','scripts/review_picker.py','tests/review_choice.py',
                      'references/review-modes.md','references/quick-review.md','references/balanced-review.md',
                      'scripts/review_budget.py', 'scripts/review_focus.py',
                      'tests/balanced_review.py', 'tests/balanced_modes.py',
                      'quick/scripts/review_page.py','quick/scripts/detail_gate.py','quick/scripts/detail_ui.py',
                      'quick/scripts/review.py','quick/scripts/review_grid.py','quick/scripts/final_zoom.py',
                      'quick/scripts/assembly_scene.py','quick/scripts/cloth_fit.py','quick/scripts/gpu_render.py',
                      'quick/assets/detail.html','quick/assets/review.html','quick/templates/delivery.json',
                      'scripts/auto_blind.py', 'scripts/review_grid.py',
                      'scripts/codex_selection.py',
                      'scripts/review_identity.py',
                      'references/auto-review.md',
                      'references/visual-mandate.md',
                      'references/ue59.md',
                      'scripts/ue_engine.py',
                      'scripts/ue_mcp_check.py',
                      'scripts/ue_graph_psd.py',
                      'scripts/ue_psd_check.py',
                      'scripts/ue_compare.py',
                      'templates/ue-still.json',
                      'templates/ue-layers.json',
                      'tests/ue_versions.py',
                      'tests/ue_outputs.py',
                      'tests/codex_review.py',
                      'tests/review_packets.py',
                      'supervisor/Bridge.cs',
                      'supervisor/Setup.ps1',
                      'supervisor/issuer.py',
                      'supervisor/transport.py',
                      'supervisor/visual.py',
                      'tools/check.py','scripts/blind.py','references/blind-review.md','assets/photo-bench/gallery.html', DOC_ART):
        if essential not in result:
            raise ValueError(f'Missing required entry {essential}')
    # Refuse a release missing the two referenced license texts or Blender file notices.
    for name, marker in (("LICENSE", "Copyright (c) 2026 COS Backplate Lab contributors"),
                         ("LICENSES/GPL-3.0-or-later.txt", "END OF TERMS AND CONDITIONS"),
                         ("LICENSES/blender-skills-MIT.txt", "Copyright (c) 2026 blender-skills contributors")):
        if marker not in result[name].decode("utf-8"):
            raise ValueError(f"Check license text in {name}")
    blender_modules = {"bpy", "bpy_extras", "mathutils", "bmesh"}
    for name, data in result.items():
        if not name.endswith(".py"):
            continue
        text = data.decode("utf-8")
        modules = set()
        for node in ast.walk(ast.parse(text, name)):
            if isinstance(node, ast.Import):
                modules.update(item.name.split(".")[0] for item in node.names)
            if isinstance(node, ast.ImportFrom) and node.module:
                modules.add(node.module.split(".")[0])
            if isinstance(node, ast.Name) and node.id == "bpy":
                modules.add("bpy")
        if modules & blender_modules and not any(
                line == "# SPDX-License-Identifier: GPL-3.0-or-later" for line in text.splitlines()[:5]):
            raise ValueError(f"Review Blender license tag in {name}")
    sys.path.insert(0, str(ROOT / "scripts"))
    import blind_rules
    certified = {"assets/photo-bench/"+r["file"] for r in blind_rules.catalog().values()}
    if certified != {k for k in result if k.endswith(".jpg")}:
        raise ValueError("Missing or unregistered photographs")
    return result


def install_files(data):
    files = {n: b for n, b in data.items()
             if n not in REPO_ONLY and not n.startswith(('.github/', 'docs/'))}
    # Keep the full offline instructions. Drop only the optional poster and its link.
    md = files['README.md'].decode('utf-8')
    md = '\n'.join(s for s in md.splitlines() if DOC_ART not in s and s != '<br clear="right">')
    files['README.md'] = (re.sub(r'\n{3,}', '\n\n', md).rstrip() + '\n').encode('utf-8')
    return files


def pack(path, files):
    with ZipFile(path, 'x') as bundle:
        for name, body in sorted(files.items()):
            item = ZipInfo(f'{NAME}/{name}', date_time=(2026, 12, 29, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            bundle.writestr(item, body, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(path) as bundle:
        if (bundle.testzip() is not None or len(files) != len(bundle.namelist()) or
                any(bundle.read(f'{NAME}/{n}') != b for n,b in files.items())):
            raise ValueError('Archive verification failed')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New folder outside the repository')
    args = parser.parse_args()
    out = args.output.resolve()
    if out.is_relative_to(ROOT) or os.path.lexists(out):
        parser.error('Choose an unused directory outside the repository')
    payload = approved_files()
    out.mkdir(parents=True)
    files=install_files(payload)
    dest=out/f'{NAME}-v{VERSION}.zip'
    digest=pack(dest,files)
    print(dest.name,len(files),digest)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
