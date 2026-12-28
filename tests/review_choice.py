"""Check mode selection and isolation without contacting any reviewer or invoking Blender."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
def invoke(*args,expected=0,page=False,pref=None):
    path=ROOT/'scripts'/('review_page.py' if page else 'review_flow.py')
    env=os.environ.copy()
    env.pop('COS_REVIEW_GRID',None)
    if pref is not None:env['COS_REVIEW_GRID']=pref
    run=subprocess.run([sys.executable,'-B','-X','utf8',str(path),*map(str,args)],env=env,
                       input='',capture_output=True,encoding='utf-8',timeout=25)
    assert run.returncode==expected,(args,run.returncode,run.stdout[-350:],run.stderr[-350:])
    return run.stdout+run.stderr
def read(path):return json.loads(path.read_text('utf-8-sig'))
def fingers(p):
    return {str(k.relative_to(p)):hashlib.sha256(k.read_bytes()).hexdigest() for k in p.rglob('*') if k.is_file()}
with tempfile.TemporaryDirectory(prefix='choice-')as tmp:
    d=Path(tmp).resolve()
    for alt in [False,True]:
        msg=invoke('init',d/'unselected',page=alt,expected=2)
        assert all(x in msg for x in ('REVIEW_MODE_REQUIRED','原版','新版','精细度','十几个小时','额度'))and not (d/'unselected').exists()
    for mode in ('quick','strict'):
        project=d/mode;cfg=project/'审片清单.json'
        html=project/(mode+'_审片.html')
        info=invoke('init',project,'--review-mode','原版'if mode=='quick'else '新版','--target','9.5')
        q=read(cfg)
        assert q['review_mode']==mode and q['target']==9.5 and q['review_grid']=='2×2'
        assert 'REVIEW_MODE '+mode in info and 'data-review-mode="'+mode+'"' in html.read_text('utf8')
        assert read(project/(mode+'_审片_核验.json'))['review_mode']==mode
        old=fingers(project)
        status=json.loads(invoke('status',cfg))
        assert status['review_mode']==mode and status['independent']==(mode=='strict')
        for verb in ['build','check']:
            info=invoke(verb,cfg,expected=2)
            assert 'REVIEW_MODE_REQUIRED'not in info and 'PAGE_INCOMPLETE'in info
        assert old==fingers(project)
        invoke('init',project,'--review-mode','strict' if mode=='quick'else 'quick',expected=1)
        assert old==fingers(project)
        changed=dict(q,review_mode='strict'if mode=='quick'else 'quick')
        other=d/'mismatched.json';other.write_text(json.dumps(changed),'utf8')
        invoke('status',other,expected=2)
        invoke('build',other,expected=1)
        if mode=='quick':
            for task in ('doctor','submit'):
                assert '不调用独立服务'in invoke(task,cfg,expected=2)
            assert old==fingers(project)
            invoke('init',d/'bad','--review-mode','quick','--grid','16',expected=1)
            assert not (d/'bad').exists()
        else:
            oldcfg=d/'old.json';q.pop('review_mode');oldcfg.write_text(json.dumps(q),'utf8')
            assert json.loads(invoke('status',oldcfg))['review_mode']=='strict'
    invoke('init',d/'wide','--review-mode','strict','--grid','3x2')
    assert read(d/'wide/审片清单.json')['review_grid']=='3×2'
    invoke('init',d/'fixed','--review-mode','quick',pref='16')
    assert read(d/'fixed/审片清单.json')['review_grid']=='2×2'
    for value in ('', 'not-a-mode'):
        invoke('init',d/'unknown','--review-mode',value,expected=2 if not value else 1)
        assert not (d/'unknown').exists()
print('CHOICE_OK quick and strict, no implicit selection, noninteractive stop, saved choice, review isolation, protection and legacy')

