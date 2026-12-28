"""Offline regressions on generated pixels. No real project, issuer or network calls."""
from pathlib import Path
import copy
import json
import os
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import blind
import detail_gate as gate
import review_budget as clock
import review_flow as flow
import review_focus as focus
import review_page as page
from blind_flow import proof
from blind_review import fixture
from regions import placeholder
from trial_support import Trial,expect_error

def manifest(home):
    data=blind.read(ROOT/'templates/delivery.json')
    data.update(name='Synthetic test',edition='T1',shot='fixture',review_grid='2×2',target=9,
                caption='synthetic pixels',composition='test only',composite='protocol',limits='no actual render')
    data['excluded']={k:'fixture'for k in ('clean','psd','exr','stereo','masks','clay','rig','station','structure','revision')}
    clock.configure(data)
    clock.initialize(home,data)
    path=home/'审片清单.json'
    blind.store(path,data)
    return data,path


def capture(folder,data):
    folder.mkdir()
    scene=folder/'test.blend'
    scene.write_bytes(b'BLENDER fixture only'+bytes(64))
    src=gate.hashfile(scene)
    size=[199,107]
    grid=gate.grid_for(*size,2,'2x2')
    for i,row in enumerate(grid):
        l,t,r,b=row['rect']
        path=folder/(row['id']+'.png')
        path.write_bytes(placeholder(r-l,b-t,i))
        row.update(file=path.name,sha256=gate.hashfile(path),size=[r-l,b-t],hardware_rt=False,
                   trace='cpu_trace',seconds=1,bytes=path.stat().st_size)
    layout=gate.rg.spec((2,2))
    objects=[dict(id='item%02d'%n,zones=[grid[n%4]['id']],rect=grid[n%4]['core'],group=str(n%8),
                  type='MESH',materials=['steel' if n%2 else 'cloth'],extra_required=False,
                  instanced=n>=8,blockers=[])for n in range(30)]
    objects.append(dict(id='hidden',zones=[],type='MESH',extra_required=True,blockers=[]))
    obj=folder/'subjects.json'
    gate.write(obj,dict(schema='cos-inventory-1',source_sha256=src,size=size,frame=7,objects=objects,grid=layout))
    camera=dict(camera='Test',world_matrix=[[1]],frame=7,size=size,lens=35,focus=8)
    gate.write(folder/'tiles.json',dict(schema='tile-run-2',kind='regions',status='ok',ok=True,
               engine='CYCLES',camera=camera,samples=1,padding=2,source_name=scene.name,
               source_sha256=src,inventory_sha256=gate.hashfile(obj),object_count=len(objects),
               backend='CPU',name='fixture',grid=layout,rows=grid))
    form=focus.prepare(gate.prepare(folder),data)
    witness=folder/'corner.png'
    proof(witness,17,23,55)
    form.update(limits='synthetic only',parts_reviewed=True,inventory_note='generated data',
                proof={'aux':dict(file=witness.name,sha256=gate.hashfile(witness))})
    for row in form['zones']+form['items']:
        row['wear_detail']=dict(location='edge',cause='contact',protected='back',intensity='light')
    for row in form['items']:
        row['inspection']='camera'
    form['items'][-1].update(inspection='supplement',proof=['aux'])
    form['parts']=[dict(form['items'][-1],id='joint',parent='item01')]
    path=folder/'review.json'
    gate.write(path,form)
    focus.shortlist(folder,['item19'])
    return path,scene


def accept(trial,path,stage,role=None,bad=False):
    from trial_support import issue
    with clock.Dispatch(path,stage,role) as session:
        session.preflight()
        t=blind.setup_ticket(path,stage,role,'maker-01',path.parent if role else None)
        data=blind.read(path)
        data['blind_ticket']=t
        gate.write(path,data)
        packet,_,_=blind.manifest(data,path.parent,t)
        token=blind.fingerprint(packet)
        session.before(packet,token,'test-model')
        assert session.timeout()>0
        def mark(form):
            if bad:
                form['rows'][-1]['unresolved']=['Synthetic missing image for the last object']
        result,folder,answer=issue(trial,path,stage,role,mark)
        if stage=='detail':
            check=gate.verify(path.parent,path.parent/'test.blend',7)
            gate.page(path.parent,check)
            assert check['passed']==(not bad),check['errors'][:4]
        # Check only the receiver's wire-format validator in an offline fixture.
        with patch.dict(os.environ,ProgramData=str(trial.root),TEMP=str(trial.root)):
            sys.path.insert(0,str(ROOT/'supervisor'))
            try:
                import issuer
                assert issuer.verified_job(folder)==packet
            finally:
                sys.path.pop(0)
        session.finish(result)
        return result,blind.read(folder/'manifest.json')


def main_case(home,trial):
    rec=fixture(home/'case')
    root=rec.parent
    spec,config=manifest(root)
    state=clock.start(root,spec)
    sheet,scene=capture(root/'tiles',state)
    plan=focus.shortlist(sheet.parent)
    assert plan['sample_count']==16 and plan['technical_only']==16
    selected={r['id']for r in plan['selected']}
    assert {'item19','joint','hidden'}<=selected
    assert all(any(r['zone']==key for r in plan['selected'])for key in focus.CELLS)
    assert flow.same_detail(spec,sheet)==sheet
    strict=blind.read(ROOT/'templates/delivery.json')
    expect_error(lambda:flow.same_detail(strict,sheet))
    expect_error(lambda:clock.match(strict,blind.read(sheet)))
    assert clock.preview(config,'detail',sheet)['subjects']==20
    assert not blind.read(sheet).get('blind_ticket')
    expect_error(lambda:gate.admit(sheet.parent,scene,7))
    expect_error(lambda:focus.shortlist(sheet.parent,['missing']))
    expect_error(lambda:focus.shortlist(sheet.parent,['item%02d'%i for i in range(22)]))
    initial=sheet.read_bytes()
    def wrong_change(row,field,value):
        form=blind.read(sheet)
        next(x for x in form['items']if x['id']==row)[field]=value
        gate.write(sheet,form)
        expect_error(lambda:clock.preview(config,'detail',sheet))
        sheet.write_bytes(initial)
    sampled_out=next(row['id']for row in blind.read(sheet)['items']if row['id']not in selected)
    wrong_change(sampled_out,'issues',['unresolved'])
    wrong_change(sampled_out,'geometry',10)
    wrong_change(sampled_out,'wear_detail',{})
    receipt,packet=accept(trial,sheet,'detail')
    assert receipt['passed'] and receipt['count']==20
    assert 'item19'not in json.dumps(packet) and 'deadline'not in json.dumps(packet)
    detail=gate.admit(sheet.parent,scene,7)
    assert detail['passed_count']=={'zones':4,'items':16}
    assert detail['objects']==32 and detail['coverage']['technical_only']==16
    assert all(r.get('geometry') is None for r in blind.read(sheet)['items'] if r['id']not in selected)
    # The full local roster remains bound even when an object has no individual score.
    stored=sheet.read_bytes()
    tmp=blind.read(sheet)
    next(q for q in tmp['items'] if q['id']==sampled_out)['wear_detail']['cause']='changed'
    gate.write(sheet,tmp)
    expect_error(lambda:gate.admit(sheet.parent,scene,7))
    sheet.write_bytes(stored)
    expect_error(lambda:focus.shortlist(sheet.parent,['item25']))
    frame=blind.read(rec)
    img=root/frame['views']['whole']
    proof(img,199,107,81)
    proof(root/frame['views']['before'],199,107,80)
    frame['render_sha256']=blind.file_hash(img)
    rec.write_bytes(blind.canonical(frame))
    assert clock.preview(config,'frame',rec,'final')['subjects']==8
    clock.attach_frame(config,rec,'final')
    assert blind.read(rec)['context']['user_floor']==9
    (root/'guide.md').write_text('Synthetic protocol test.',encoding='utf8')
    proof(root/'tile.png',22,11,81)
    spec['details']=[dict(file='tile.png',name='synthetic detail',rect=[11,10,33,21])]
    spec['files'].update(project='tiles/test.blend',guide='guide.md',final=img.name,review=rec.name,
                         before=frame['views']['before'],detail='tiles/check.json',gpu='gpu.json')
    spec['views']['before']='synthetic comparison'
    dev=dict(ok=True,exit=0,slot=0,name='test',backend='CPU',rt=False,hardware_rt=False,
             reason='cpu_trace',label='still-01',size=[199,107],frame=7,sha256=blind.file_hash(img))
    device=dict(schema='cos-cycles-device-1',mode='cpu',action='render',task='still',status='ok',
                selected=dev,attempts=[dict(dev,label='probe-01'),dev],detail_check=detail,fallback=False)
    blind.store(root/'gpu.json',device)
    gate.write(config,spec)
    def page_run(action):
        return page.execute(action,config,root,root/'page.html',spec)
    expect_error(lambda:page_run('zoom'))
    assert accept(trial,rec,'frame','final')[0]['passed']
    spec['ue']['requested']=True
    expect_error(lambda:page_run('zoom'))
    spec['ue']['requested']=False
    spec['excluded'].pop('clean')
    expect_error(lambda:page_run('zoom'))
    spec['excluded']['clean']='fixture'
    signed=rec.read_bytes()
    rec.write_bytes(signed+b' ')
    expect_error(lambda:page_run('zoom'))
    rec.write_bytes(signed)
    zoom=page_run('zoom')[1]
    path=root/zoom['relative']
    form=blind.read(path)
    form.update(limits='synthetic only')
    for row in form['zones']:
        row['action']='retain test pixels'
    gate.write(path,form)
    assert clock.preview(config,'zoom',path)['subjects']==4
    assert accept(trial,path,'zoom')[0]['passed']
    rc,summary,html,report=page_run('build')
    assert not rc and summary['passed'],summary['errors']
    assert 'data-review-mode="balanced"'in html.read_text(encoding='utf8')
    assert summary['review_mode']=='balanced' and summary['budget']['state']=='reviewed'
    with patch.object(clock,'now',return_value=state['deadline']+7200):
        assert page_run('check')[0]==0
        expect_error(lambda:clock.start(root,spec))
    expect_error(lambda:clock.revised(root,spec,'already complete'))

def limits(home,trial):
    home.mkdir()
    spec,config=manifest(home)
    assert clock.snapshot(clock.state(home,spec),True)['remaining_seconds']==43200
    with patch.object(clock,'now',return_value=1000000):
        first=clock.start(home,spec)
        sheet,_=capture(home/'part1',first)
        original=blind.read(sheet)
        result,_=accept(trial,sheet,'detail',bad=True)
        assert not result['passed']
        failed=clock.state(home,spec)
        assert failed['rework'] and failed['required']
        expect_error(lambda:clock.start(home,spec))
    with patch.object(clock,'now',return_value=1001800):
        second=clock.revised(home,spec,'repair in part two')
        assert second['round']==2 and second['remaining_seconds']==41400
        assert clock.start(home,spec)['start']==1000000
        expect_error(lambda:clock.match(spec,original,home))
        form=copy.deepcopy(original)
        form['balanced']=clock.stamp(clock.state(home,spec))
        form['balanced']['required'].append('part-not-added-yet')
        run=blind.read(sheet.parent/'tiles.json')
        roster=blind.read(sheet.parent/'subjects.json')
        assert 'part-not-added-yet' in focus.select(run,roster,form,draft=True)['missing_required']
        expect_error(lambda:focus.select(run,roster,form))
        expect_error(lambda:clock.revised(home,spec,'third round'))
    with patch.object(clock,'now',return_value=1036000):
        expect_error(lambda:clock.checkpoint(clock.state(home,spec),clock.RESERVE['detail']))
    with patch.object(clock,'now',return_value=1043200):
        assert clock.phase(clock.state(home,spec))=='expired'
        expect_error(lambda:clock.start(home,spec))
        expect_error(lambda:clock.revised(home,spec,'expired clock'))
        rc,summary,html,_=page.execute('build',config,home,home/'pending.html',spec)
        assert rc==2 and not summary['passed'] and '已到时' in html.read_text(encoding='utf8')
    record=clock.state(home,spec)
    record['deadline']+=1
    gate.write(home/clock.STATE,record)
    expect_error(lambda:clock.state(home,spec))

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='balanced-review-') as work,Trial() as trial:
        root=Path(work).resolve()
        main_case(root,trial)
        limits(root/'negative',trial)
    print('BALANCED_OK 32 items / 16 visual, signed detail, frame and zoom, isolation, rework and 12-hour cutoff')
