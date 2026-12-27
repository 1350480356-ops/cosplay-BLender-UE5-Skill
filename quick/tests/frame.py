"""Arithmetic-only regression fixtures. No production scenes or ratings."""
from pathlib import Path
import copy,csv,sys,tempfile,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from regions import placeholder
import review
def verify():
    with tempfile.TemporaryDirectory()as td:
        base=Path(td)
        q=review.read(Path(review.__file__).resolve().parents[1]/'templates/review.json')
        assert not review.check(q,base)['passed']
        q.update(camera_lock='synthetic camera',iteration='synthetic arithmetic test')
        for k in q['gates']:q['gates'][k]=True
        for i,k in enumerate(review.VIEWS):
            q['views'][k]=k+'.png'
            (base/(k+'.png')).write_bytes(placeholder(24,19,i))
        q['render_sha256']=review.sha(base/'whole.png')
        ledger=base/'assets.csv'
        with ledger.open('w',encoding='utf8',newline='')as fp:
            f=csv.writer(fp)
            f.writerow('id source scale silhouette construction surface age support variation check proof'.split())
            f.writerow(['test']*9+['pass','hero.png'])
        for k in review.WEIGHTS:q['scores'][k].update(rating=9,reason='synthetic '+k,view='hero')
        assert sum(review.WEIGHTS.values())==100
        assert review.check(q,base)['passed']
        q['scores']['composition']['rating']=8.5
        q['scores']['materials']['rating']=9.25
        z=review.check(q,base)
        assert z['weighted']==9 and z['passed'] and z['component_floor']==8.5
        q['scores']['materials']['rating']=9.249999999999
        assert not review.check(q,base)['passed']
        q['scores']['materials']['rating']=10
        q['scores']['composition']['rating']=8.49999
        z=review.check(q,base);assert z['weighted']>9 and not z['passed']
        for k in review.WEIGHTS:q['scores'][k]['rating']=9.5
        assert review.check(q,base,target=9.5)['passed']
        q['scores']['air']['rating']=9.4
        assert not review.check(q,base,target=9.5)['passed']
        q['context']['user_floor']=9.5
        assert not review.check(q,base)['passed']
        q['context']['user_floor']=9
        for k in review.GATES:
            other=copy.deepcopy(q);other['gates'][k]=False
            assert not review.check(other,base)['passed']
        for v in [True,'10',float('nan'),float('inf'),None,10.1]:
            other=copy.deepcopy(q);other['scores']['output']['rating']=v
            assert not review.check(other,base)['passed']
        assert not review.check(dict(q,review_mode='foreign'),base)['passed']
        assert not review.check(dict(q,render_sha256='a'*64),base)['passed']
        assert review.check(q,base)['passed']
        (base/'after.png').write_bytes((base/'before.png').read_bytes())
        assert not review.check(q,base)['passed']
        for text in ['{"x":1,"x":2}','{"x":NaN}']:
            f=base/'data.json';f.write_text(text,'utf8')
            try:review.read(f)
            except ValueError:continue
            raise AssertionError('invalid JSON accepted')
    print('OK  classic weighted threshold, score floor, gates, evidence, user targets and stale files')
if __name__=='__main__':verify()

