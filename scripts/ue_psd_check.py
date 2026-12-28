"""Check a native UE Movie Render Graph PSD. Publish a separate lossless 300 PPI copy."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import struct

import print_density as density


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(p, *, after_resources=False):
    with p.open('rb') as f:
        if after_resources:
            header = f.read(26)
            need(header[:6] == b'8BPS\x00\x01', 'Expected a standard PSD')
            for _ in range(2):  # Color mode data, then the image resource section
                size, = struct.unpack('>I', f.read(4))
                f.seek(size, 1)
            need(f.tell()+6 <= p.stat().st_size, 'Truncated layer and composite blocks')
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inspect_layers(src, record):
    import numpy as np
    from psd_tools import PSDImage
    from psd_tools.constants import ColorMode

    ps = PSDImage.open(src)
    width, height = ps.size
    need(list(ps.size)==record['size'] and ps.depth==16 and ps.color_mode==ColorMode.RGB,
         'PSD dimensions, depth or colour mode mismatch')
    names = [name.casefold() for name in record['layers']]
    expected_alpha = {name.casefold() for name in record['transparent_layers']}
    actual = [layer.name.casefold() for layer in ps]
    need(2 <= len(names) <= 12 and len(names)==len(set(names)) and sorted(names)==sorted(actual),
         'Missing, duplicate or unexpected layer')
    need(expected_alpha.issubset(names) and (not expected_alpha or record['alpha_output']==1),
         'Unknown transparent layer or Alpha Output disabled')
    layers, seen = [], set()
    for layer in ps:
        need(layer.kind=='pixel' and tuple(layer.bbox)==(0, 0, width, height),
             'Missing full-size pixels in '+layer.name)
        rgb = layer.numpy('color')
        need(rgb is not None and rgb.shape==(height,width,3) and float(rgb.max())>float(rgb.min()),
             'Empty or flat layer '+layer.name)
        h = hashlib.sha256()
        for band in range(0, height, 128):
            h.update(np.ascontiguousarray(rgb[band:band+128], dtype='<f4'))
        del rgb
        rgb_hash = h.hexdigest()
        need(rgb_hash not in seen, 'Duplicate RGB content in '+layer.name)
        seen.add(rgb_hash)
        alpha = layer.numpy('shape')
        need(alpha is not None and alpha.shape==(height,width,1) and float(alpha.max())>0,
             'Missing or invisible alpha in '+layer.name)
        clear = int(np.count_nonzero(alpha <= 0.001))
        visible = int(np.count_nonzero(alpha > 0.01))
        if layer.name.casefold() in expected_alpha:
            need(clear>0 and visible>0, 'No usable foreground transparency in '+layer.name)
        layers.append(dict(name=layer.name, rgb_float32_sha256=rgb_hash,
                           clear_pixels=clear, visible_pixels=visible,
                           alpha_range=[float(alpha.min()), float(alpha.max())]))
        del alpha
    return layers


def process(receipt, dest):
    record = json.loads(receipt.read_text(encoding='utf-8-sig'))
    need(record.get('schema')=='cos-ue-graph-1' and record['engine'].startswith('5.9.')
         and record.get('written') is True and record.get('queue_success') is True
         and record.get('errors')==[] and len(record['files'])==1, 'Graph did not finish cleanly')
    root = receipt.resolve().parent
    src = (root/record['files'][0]).resolve()
    need(src.is_relative_to(root) and src.is_file() and src.suffix.lower()=='.psd',
         'Missing PSD or unexpected file path')
    proof = dest.with_suffix('.check.json')
    need(dest.suffix.lower()=='.psd' and not os.path.lexists(proof) and not os.path.lexists(dest),
         'Use a fresh PSD output name and report path')
    original = digest(src)
    layers = inspect_layers(src, record)
    payload = digest(src, after_resources=True)
    with density.new_output(dest) as tmp:
        stamp = density.export(src, tmp)
        need(density.check(tmp, deep=True)==stamp and stamp['ppi']==300 and
             stamp['bits']==16 and stamp['size']==record['size'], 'Print copy metadata changed')
        need(digest(tmp, after_resources=True)==payload and digest(src)==original,
             'Source or layer/composite bytes changed')
        output_digest = digest(tmp)
    report = dict(schema='cos-ue-psd-1', graph=record['graph'], engine=record['engine'],
                  print_copy=stamp, source_sha256=original, file_sha256=output_digest,
                  identical_layer_and_composite_sha256=payload, layers=layers,
                  note='Check silhouettes and layer order visually. These are alternate renders, not additive passes.')
    with proof.open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('receipt', type=Path, help='graph_render.json from the new take')
    ap.add_argument('output', type=Path, help='new 300 PPI .psd file')
    args = ap.parse_args()
    try:
        report = process(args.receipt, args.output)
    except (OSError, TypeError, AttributeError, ImportError, ValueError, KeyError, struct.error) as e:
        ap.exit(2, 'UE_PSD_FAILED '+str(e)+'\n')
    print('UE_PSD_OK', report['print_copy']['size'], len(report['layers']), '300 PPI')


if __name__=='__main__':
    main()
