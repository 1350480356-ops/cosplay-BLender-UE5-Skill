"""Measure two resolved UE stills with matching MRQ evidence. Never issue a review score."""
import argparse
from pathlib import Path
import json
import hashlib
import cv2
import numpy as np
import print_density
import review_grid as grid


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def pair(a, b):
    for record in (a, b):
        need(record['schema']=='cos-ue-device-1' and record['queue_success'] is True
             and record['passed'] is True and len(record['exr_files'])==1, 'Expected a successful single EXR job')
        need(record['engine'].startswith(('5.8.', '5.9.')), 'Unsupported UE version')
        need(record['static_camera']['camera']['size']==record['size'] and record['static_camera']['level']==record['level'],
             'Camera evidence does not match output')
    for field in ('level','sequence','queue','job','size','selected','samples','static_camera','detail'):
        need(a[field]==b[field], 'Comparison mismatch in '+field)
    need(a.get('cut')==b.get('cut'), 'Different or inconsistently checked camera cuts')
    for field in ('rhi','feature_level','adapter'):
        need(a['capability'][field]==b['capability'][field], 'Device mismatch in '+field)
    need(a['take']!=b['take'] or a['engine']!=b['engine'], 'Supply two independent takes')


def metrics(a, b):
    """No registration or normalization. Include halo rows for the 11-pixel SSIM window."""
    hist=np.zeros(65536,dtype=np.int64)
    absolute=ssim=0.0
    pixels=a.shape[0]*a.shape[1]

    def blur(plane):
        return cv2.GaussianBlur(plane, (11,11), 1.5)

    for row in range(0,a.shape[0],256):
        end=min(row+256,a.shape[0])
        left,right=max(0,row-6),end+6
        diff=cv2.absdiff(a[row:end],b[row:end])
        absolute+=diff.sum(dtype=np.float64)
        hist+=np.bincount(diff.max(axis=2).ravel(),minlength=65536)
        x,y=[cv2.cvtColor(m[left:right],cv2.COLOR_BGR2GRAY).astype(np.float32)/65535 for m in (a,b)]
        u,v=blur(x),blur(y)
        contrast=2*(blur(x*y)-u*v)+0.03**2
        variance=(blur(x*x)-u*u)+(blur(y*y)-v*v)+0.03**2
        s=(2*u*v+0.01**2)*contrast/((u*u+v*v+0.01**2)*variance)
        ssim+=s[row-left:end-left].sum(dtype=np.float64)
    return dict(pixels=pixels, mae8=round(float(absolute/(pixels*3*257)),5),
                p99max8=round(float(np.searchsorted(np.cumsum(hist),pixels*.99)/257),4),
                max_diff_over_8_pct=round(float(hist[8*257+1:].sum()/pixels*100),4),
                luma_ssim=round(float(ssim/pixels),8))


def compare(first, second, look, layout=None):
    need(look.strip(), 'Record the common display transform and exposure')
    dev, frames, inputs = [], [], []
    for path in (first,second):
        record=path.parent/'ue_device.json'
        job=json.loads(record.read_text(encoding='utf-8-sig'))
        need(path.suffix.lower()=='.png' and print_density.check(path,deep=True)['size']==job['size'],
             'Use a matching print PNG')
        dev.append(job)
    pair(*dev)
    for path,job in zip((first,second),dev):
        master=(path.parent/job['exr_files'][0]).resolve()
        need(master.parent==path.parent.resolve() and master.suffix.lower()=='.exr' and master.stat().st_size>128,
             'Keep the corresponding EXR beside the receipt')
        with master.open('rb') as f:
            need(f.read(4)==b'\x76\x2f\x31\x01', 'Unexpected EXR header')
        im=cv2.imdecode(np.fromfile(path,dtype=np.uint8),cv2.IMREAD_UNCHANGED)
        w,h=job['size']
        need(im is not None and im.shape==(h,w,3) and im.dtype==np.uint16, 'Use 16-bit RGB display PNGs')
        frames.append(im)
        inputs.append(dict(engine=job['engine'], take=job['take'], file=path.name,
                           sha256=digest(path), exr_sha256=digest(master), receipt_sha256=digest(path.parent/'ue_device.json')))
    need(first.resolve()!=second.resolve() and not first.samefile(second), 'The same image was supplied twice')
    zones={}
    for cell in grid.cells(w,h,0,layout):
        x,y,x1,y1=cell['core']
        zones[cell['id']]=dict(core=cell['core'],**metrics(*(im[y:y1,x:x1] for im in frames)))
    return dict(schema='cos-ue-compare-1',inputs=inputs,total=metrics(*frames),zones=zones,look=look,
                cut=dev[0].get('cut'),pass_name=dev[0]['selected'],samples=dev[0]['samples'],
                note='Verify exposure, lens overrides and pixel registration visually. Metrics describe this pair only.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('first',type=Path)
    p.add_argument('second',type=Path)
    p.add_argument('report',type=Path)
    p.add_argument('--look',required=True)
    p.add_argument('--grid',default='2x2')
    args=p.parse_args()
    try:
        cv2.setNumThreads(4)
        need(args.report.suffix.lower()=='.json' and not args.report.exists(),'Use a new JSON report')
        result=compare(args.first,args.second,args.look,grid.shape(args.grid))
        with args.report.open('x',encoding='utf8') as f:
            json.dump(result,f,indent=2,ensure_ascii=False)
        print('UE_COMPARE_OK',result['total'])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, cv2.error) as e:
        p.exit(2,'UE_COMPARE_FAILED '+str(e)+'\n')


if __name__=='__main__':
    main()
