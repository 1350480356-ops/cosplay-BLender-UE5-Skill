"""Standard-library tests for balanced CLI, deadline, offline guard and read-only queue checks."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import contextlib
import hashlib
import re
import io
import json
import os
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import auto_blind
import review_budget as clock
import review_flow as flow
import review_focus as focus
from trial_support import expect_error


def cli(*args,code=0):
    env=dict(os.environ,COS_REVIEW_GRID='16')
    result=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'scripts/review_flow.py'),*map(str,args)],
                          input='',capture_output=True,encoding='utf8',env=env,timeout=25)
    assert result.returncode==code,(args,result.stdout[-320:],result.stderr[-300:])
    return result.stdout+result.stderr


def routing(root):
    mode='balanced'
    assert all(flow.select(t)==mode for t in ('中档','均衡','medium','balanced','中档均衡审片'))
    assert flow.select('2')=='strict' and flow.select('1')=='quick'
    text=cli('init',root/'idle',code=2)
    assert all(t in text for t in ('quick','balanced','strict','12 小时','额度','超时保留待审'))
    assert not (root/'idle').exists()
    home=root/'branch'
    cfg=home/'审片清单.json'
    cli('init',home,'--review-mode','中档','--target','9.2')
    spec=flow.getdoc(cfg)
    assert spec['review_mode']==mode and spec['target']==9.2 and spec['review_grid']=='2×2'
    assert flow.mode_of(spec)==mode
    assert json.loads(cli('status',cfg))['budget']['state']=='not_started'
    assert 'data-review-mode="balanced"' in (home/'branch_审片.html').read_text('utf8')
    assert not any(k.suffix=='.png' for k in home.rglob('*'))
    cli('init',root/'wrong','--review-mode',mode,'--grid','4x4',code=1)
    assert not (root/'wrong').exists()
    start=json.loads(cli('start',cfg))
    again=json.loads(cli('start',cfg))
    assert start['deadline']==again['deadline'] and start['state']=='active'
    assert 43130<=again['remaining_seconds']<=43200
    cli('build',cfg,code=2)
    assert 'balRemaining' in (home/'branch_审片.html').read_text('utf8')
    assert 'PAGE_INCOMPLETE' in cli('check',cfg,code=2)
    cli('revise',cfg,'too early',code=2)
    info=clock.state(home,spec)
    assert info['deadline']==info['start']+43200
    with clock.lease(home):
        expect_error(lambda:clock.start(home,spec))
    for key,value in [('target',9),('review_grid','4×4'),('review_mode','strict')]:
        expect_error(lambda:flow.mode_of(dict(spec,**{key:value})))
    stage=home/'frame.json'
    clock.write(stage,{'schema':'plain'})
    with patch.object(auto_blind,'dispatch',side_effect=AssertionError('unexpected network call')):
        expect_error(lambda:auto_blind.run(SimpleNamespace(sheet=stage)))
    with patch.object(clock,'now',return_value=info['deadline']-7200):
        expect_error(lambda:clock.checkpoint(info,clock.RESERVE['frame']))
    with patch.object(clock,'now',return_value=info['deadline']):
        assert clock.remaining(info)==0 and clock.phase(info)=='expired'
        expect_error(lambda:clock.start(home,spec))
        expect_error(lambda:clock.revised(home,spec,'new round'))
    with patch.object(clock,'now',return_value=info['start']-1):
        expect_error(lambda:clock.start(home,spec))
    (home/clock.STATE).rename(home/'saved-clock.json')
    assert '进度缺失' in cli('start',cfg,code=2) and not (home/clock.STATE).exists()


def queue_checks():
    with patch.object(auto_blind,'dispatch',side_effect=[auto_blind.IssuerBusy('busy'),{'ok':True}]) as request:
        with patch.object(auto_blind.time,'sleep') as sleep,contextlib.redirect_stderr(io.StringIO()):
            assert auto_blind.available(80)['ok'] and sleep.call_count==1
        assert request.call_count==2 and all(call.args==('CHECK',) for call in request.call_args_list)
    with patch.object(auto_blind,'dispatch',side_effect=ValueError('unauthorized')) as request:
        expect_error(lambda:auto_blind.available(80))
        assert request.call_count==1
    expect_error(lambda:auto_blind.available(901))
    assert clock.time_per_batch({'attempts':[]})==600
    assert clock.time_per_batch({'attempts':[dict(seconds=3600,batches=3,status='passed')]})==1440


def revision_pins():
    setup=(ROOT/'supervisor/Setup.ps1').read_text(encoding='utf8')
    assert '$proposed -ne $pair[-1]' in setup and '$existing -notin $pair' in setup
    for name in ('scripts/blind.py','references/visual-mandate.md','references/reviewer-brief.md'):
        line=next(line for line in setup.splitlines() if name.replace('/','\\') in line and '=@(' in line)
        pins=re.findall(r'[0-9a-f]{64}',line)
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==pins[-1]
        if name.endswith('blind.py'):
            assert len(pins)==3 and '5d301ffdd2dd9aa55a3880dd062ff8a7aa0fa873e0c36df4d4073edde561877d' in pins


def rankings():
    run=dict(camera=dict(size=[1000,1000]),rows=[dict(id=key,core=[i%2*500,i//2*500,i%2*500+500,i//2*500+500])
                                                for i,key in enumerate(focus.CELLS)])
    items=[dict(id='fog'+str(i),rect=[0,0,1000,1000],zones=list(focus.CELLS),group='fog') for i in range(20)]
    for key,rect in [('hero', [400,400,485,485]),('silk',[700,100,770,170]),
                     ('bolt',[750,700,777,727]),('glass lamp',[300,700,380,750])]:
        items.append(dict(id=key,group=key,rect=rect,zones=list(focus.CELLS),materials=['a','b','c']))
    roster=dict(objects=items)
    sheet=dict(items=[dict(id=i['id']) for i in items],review_focus=['fog1'])
    sheet['items'][0]['risk']=True
    def pick():
        return [item['id']for item in focus.select(run,roster,sheet)['selected']]
    original=pick()
    assert len(original)==16 and set(original)>={'bolt','hero','silk','glass lamp','fog0','fog1'}
    sheet['items'].reverse()
    assert original==pick()
    sheet['review_focus']=['fog'+str(i) for i in range(17)]
    expect_error(pick)
    sample=dict(balanced=dict(policy=dict(target=9.6)),witnesses={})
    expect_error(lambda:focus.verify_witnesses(sample,{'A1'}))
    sample['witnesses']={'W1':{'subjects':['A1']}}
    focus.verify_witnesses(sample,{'A1'})
    sample['witnesses']['W2']={'subjects':['A1']}
    expect_error(lambda:focus.verify_witnesses(sample,{'A1'}))


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='balanced-modes-') as work:
        routing(Path(work).resolve())
    queue_checks()
    revision_pins()
    rankings()
    print('BALANCED_MODES_OK three choices, no default, clock, contention, same-model client guard and ranking')
