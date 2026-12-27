"""Geometry and indexing regression tests. No accounts, real pictures or project files."""
from pathlib import Path
import sys,copy,os
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import review_grid as rg

def reject(fn,*args):
    try:fn(*args)
    except ValueError:return
    raise AssertionError('Invalid layout was accepted')

assert rg.ids()==('A1','A2','B1','B2')
for item in (0,1,-1,1.0,True,False,'','0004','2 by 3','0x2','4.0','2x1x1','1x22','17x17',
             {'columns':2,'rows':True},{'columns':2},[0,2],257,'A',[],{},'2X-3','..'):
    reject(rg.shape,item)
for value in range(2,257):
    w,h=2027,691
    name=rg.label(value)
    cols,rows=rg.shape(name)
    assert cols*rows==value and cols>=rows and rg.shape(rg.spec(value))==(cols,rows)
    parts=rg.cells(w,h,3,name)
    assert len(parts)==value==len(set(rg.ids(name)))
    area=0
    for i,z in enumerate(parts):
        x,y,u,v=z['core'];s,t,p,q=z['rect']
        assert 0<=s<=x<u<=p<=w and 0<=t<=y<v<=q<=h
        assert x==(parts[i-1]['core'][2]if i%cols else 0)
        assert y==(parts[i-cols]['core'][3]if i>=cols else 0)
        area+=(u-x)*(v-y)
    assert area==w*h
with patch.dict(os.environ,COS_REVIEW_GRID='2×3'):
    assert rg.selection()==(2,3) and rg.selection(4)==(2,2)
    assert rg.shape()==(2,2) and rg.captured(dict(schema='tile-run-1',kind='grid4'))==(4,4)
assert rg.shape('3x2')==(3,2) and rg.shape('6')==(3,2)
reject(rg.captured,dict(schema='tile-run-1',kind='grid4',grid=rg.spec(4)))
reject(rg.captured,dict(schema='tile-run-2',kind='regions'))
reject(rg.cells,7,7,1,'8x1')
reject(rg.cells,30,11,3,2)
for stage in ('detail','zoom'):
    for layout in (4,16,9,'3x2','2x3','1x5','14x2','4x16','12x20'):
        width,height=1127,907
        size=[width,height]
        pad=3 if stage=='detail'else 0
        meta=rg.layout_info(layout,size,pad);rows=[];images={}
        for prefix in ([''] if pad else ['V1-','V2-','V3-']):
            if prefix:images[prefix[:-1]]=dict(size=size)
            for z in rg.cells(width,height,pad,layout):
                code=prefix+z['id'];x,y,u,v=z['rect']
                rows.append(dict(id=code,rect=z['rect']))
                images[code]=dict(size=[u-x,v-y])
        if pad:rows.append(dict(id='O000001'))
        doc=dict(layout=meta,stage=stage,subjects=rows,images=images)
        assert rg.check_packet(doc)==rg.ids(layout)
        for move in ('missing','repeated','swap','shift','extent','extra','wrong','truncated'):
            m=copy.deepcopy(doc);seq=m['subjects']
            if move=='missing':seq.pop(0)
            if move=='repeated':seq[1]=seq[0]
            if move=='swap':seq[1],seq[0]=seq[0],seq[1]
            if move=='shift':seq[0]['rect'][2]+=1
            if move=='extent':m['images'][seq[0]['id']]['size'][0]+=1
            if move=='extra':m['images']['U256' if pad else 'V1-U256']={}
            if move=='wrong':m['layout']['grid']=rg.spec('3x4')
            if move=='truncated':m['layout']['size'][0]+=1
            reject(rg.check_packet,m)
print('GRID_LAYOUT_OK counts 2..256, coverage, odd sizes, mapping, legacy, roles and damaged-packet rejection')
