"""Optional offline TripoSG image-to-static-mesh adapter. Supply your own trusted installation."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tripo_jobs import digest, need
from tripo_sources import inspect_glb

# Presets are local production choices, not Studio versions or hardware guarantees.
LEVELS = {"preview": (16, 7, 7), "standard": (36, 7, 8), "fine": (50, 8, 9)}


def plate(path, plain=False):
    from PIL import Image, ImageOps
    with Image.open(path) as image:
        need(not getattr(image, "is_animated", False), "Use a single still")
        cutout = ImageOps.exif_transpose(image).convert("RGBA")
    mask = cutout.getchannel("A")
    if mask.getextrema()[0] == 255:
        need(plain, "Isolate the object or explicitly confirm a plain background")
    bbox = mask.point([0] * 20 + [255] * 236).getbbox()
    need(bbox and min(bbox[2] - bbox[0], bbox[3] - bbox[1]) >= 32, "Empty or tiny foreground")
    cutout = cutout.crop(bbox)
    cutout.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
    extent = max(cutout.size)
    canvas = ImageOps.pad(cutout, (extent, extent), color=(255, 255, 255, 0))
    board = Image.new("RGB", canvas.size, "white")
    board.paste(canvas, mask=canvas.getchannel("A"))
    return ImageOps.expand(board, border=max(1, round(extent * 0.10)), fill="white")


def generate(a):
    out = a.output.resolve()
    receipt = out.with_suffix(".tripo.json")
    need(out.suffix.lower() == ".glb" and not out.exists() and not receipt.exists(),
         "Use a new GLB output and receipt")
    weights = a.weights.resolve(strict=True)
    need((weights / "model_index.json").is_file() and any(weights.rglob("*.safetensors")),
         "Provide the local image-conditioned TripoSG safetensors folder")
    if a.source:
        root = a.source.resolve(strict=True)
        need((root / "triposg/pipelines/pipeline_triposg.py").is_file(), "Check trusted TripoSG source")
        sys.path.insert(0, str(root))
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    if a.cache:
        for key, folder in (("TMPDIR", "Temp"), ("TEMP", "Temp"), ("TMP", "Temp"),
                            ("HF_HOME", "HF"), ("TORCH_HOME", "Torch"),
                            ("TRITON_CACHE_DIR", "Triton"), ("CUDA_CACHE_PATH", "CUDA")):
            dst = a.cache.resolve() / folder
            dst.mkdir(parents=True, exist_ok=True)
            os.environ[key] = str(dst)
    image_hash = digest(a.image)
    picture = plate(a.image, a.plain)
    import torch
    import numpy as np
    import trimesh
    need(torch.cuda.is_available(), "A compatible CUDA environment is required for this adapter")
    device = torch.device("cuda", a.device)
    torch.cuda.set_device(device)
    free, total = torch.cuda.mem_get_info(device)
    need(total >= 8 * 1024**3 and free >= 7 * 1024**3, "Insufficient free CUDA memory for a local trial")
    torch.cuda.set_per_process_memory_fraction(min(0.90, (free - 1024**3) / total), device)
    from triposg.pipelines.pipeline_triposg import TripoSGPipeline
    pipeline = TripoSGPipeline.from_pretrained(str(weights), local_files_only=True,
                                              use_safetensors=True, torch_dtype=torch.float16)
    pipeline.to(device, torch.float16)
    steps, coarse, fine = LEVELS[a.preset]
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        prediction = pipeline(image=picture, num_inference_steps=steps, guidance_scale=7.0,
                              generator=torch.Generator(device=device).manual_seed(a.seed),
                              dense_octree_depth=coarse, hierarchical_octree_depth=fine,
                              use_flash_decoder=False)
    points, faces = prediction.samples[0]
    need(points is not None and faces is not None and len(faces) >= 10 and np.isfinite(points).all(),
         "Could not reconstruct a usable mesh")
    model = trimesh.Trimesh(vertices=np.asarray(points, dtype="float32"),
                            faces=np.ascontiguousarray(faces), process=True)
    if model.volume < 0:
        model.invert()
    need(digest(a.image) == image_hash, "Input changed during generation")
    payload = model.export(file_type="glb")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("xb") as f:
        f.write(payload)
    inspect_glb(out)
    result = dict(schema="tripo-local-1", provider="TripoSG", method="local-image",
                  preset=a.preset, steps=steps, seed=a.seed, grid=2 ** fine,
                  vertices=len(model.vertices), faces=len(model.faces), watertight=bool(model.is_watertight),
                  source_sha256=image_hash, mesh_sha256=digest(out), review="pending", textures=False)
    with receipt.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print("TRIPOSG_MESH_ONLY", result["faces"], result["mesh_sha256"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--weights", type=Path, required=True)
    p.add_argument("--source", type=Path, help="Trusted TripoSG repository root if not installed")
    p.add_argument("--cache", type=Path)
    p.add_argument("--preset", choices=LEVELS, default="standard")
    p.add_argument("--device", type=int, default=0)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--plain", action="store_true", help="Confirm an isolated subject on a plain background")
    generate(p.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        sys.exit("TRIPOSG_STOP " + str(exc))
