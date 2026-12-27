"""Classic layout cannot inherit the grid preference of another edition."""
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import review_grid as g
def fail(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('accepted an incompatible layout')
for pref in ['16','6','2x3','9','unknown']:
    os.environ['COS_REVIEW_GRID']=pref
    assert g.selection()==(2,2)
for x in [4,'4',None,'2x2','2×2',{'columns':2,'rows':2},[2,2]]:
    assert g.ids(x)==('A1','A2','B1','B2')
for x in [True,False,1,3,16,'1x4','4x1','4x4',(2.,2),{'columns':True,'rows':2}]:
    fail(lambda:g.selection(x))
for width,height,margin in [(4,4,0),(53,29,3),(407,273,6),(8191,4567,31)]:
    rows=g.cells(width,height,margin)
    assert [o['core']for o in rows]==[[0,0,width//2,height//2],[width//2,0,width,height//2],
        [0,height//2,width//2,height],[width//2,height//2,width,height]]
    for q in rows:
        a,b,c,d=q['core']
        assert q['rect']==[max(0,a-margin),max(0,b-margin),min(width,c+margin),min(height,d+margin)]
fail(lambda:g.captured(dict(schema='tile-run-1',kind='grid4')))
fail(lambda:g.captured(dict(schema='tile-run-2',kind='regions',grid={'columns':4,'rows':4})))
print('OK  classic four, explicit dimensions, stale preferences, incompatible archives, odd outlines')

