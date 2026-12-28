"""Local wall-clock ledger for the optional balanced workflow.

The ledger controls scheduling. Only the original independent reviewer and
the normal gates judge or authorize images. No local score is generated here.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import os
import re
import secrets
import tempfile
import time

MODE = 'balanced'
SCHEMA = 'cos-balanced-delivery-1'
DETAIL = 'cos-balanced-detail-1'
CLOCK = 'cos-budget-1'
STATE = '中档进度.json'
HOURS = 12
SECONDS = HOURS * 3600
MAX_ROUNDS = 2
MAX_FOCUS = 16
FIRST_BATCH_SECONDS = 600
# Keep time for a real render, all selected frame roles, full resolution checks and a final report.
RESERVE = dict(detail=4*3600, frame=2*3600, zoom=900)
MAX_BATCHES = dict(detail=16, frame=1, zoom=12)
MAX_IMAGES = dict(detail=45, frame=21, zoom=40)
STAGES = ('detail','final','clean','ue','zoom')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def now():
    return int(time.time())


def utc(sec):
    return datetime.fromtimestamp(sec,timezone.utc).isoformat(timespec='seconds') if sec is not None else None


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def load(path):
    from review_flow import getdoc
    return getdoc(path)


def write(path, data, *, create=False):
    need(not path.is_symlink(), '进度文件不可使用链接')
    payload = (json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf8')
    if create:
        with path.open('xb') as stream:
            stream.write(payload)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as stream:
        temp = Path(stream.name)
        stream.write(payload)
    try:
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)


def configure(spec):
    spec.update(schema=SCHEMA, review_mode=MODE, review_grid='2×2',
                balanced=dict(id=secrets.token_hex(16),seconds=SECONDS,rounds=MAX_ROUNDS,
                              target=spec['target'],limit=MAX_FOCUS))
    validate_spec(spec)


def validate_spec(spec):
    b=spec.get('balanced')
    if spec.get('schema')!=SCHEMA:
        need('balanced' not in spec and spec.get('review_mode')!=MODE,'不能更改中档清单的方式')
        return
    need(spec.get('review_mode')==MODE and isinstance(b,dict) and
         re.fullmatch('[a-f0-9]{32}',str(b.get('id',''))) and
         b==dict(id=b['id'],seconds=SECONDS,rounds=MAX_ROUNDS,target=spec['target'],limit=MAX_FOCUS)
         and spec.get('review_grid')=='2×2', '中档使用四格和固定的 12 小时总预算，禁止改写本版目标')


def is_balanced(spec):
    validate_spec(spec)
    return spec.get('review_mode')==MODE


def initialize(root,spec):
    need(is_balanced(spec),'需要中档清单')
    data=dict(schema=CLOCK,policy=spec['balanced'],project=[spec[k] for k in ('name','edition','shot')],
              start=None,deadline=None,round=1,complete=None,attempts=[],verified={},
              previous=[],required=[],rework=False,updated=None)
    write(root/STATE,data,create=True)


def state(root,spec):
    need(is_balanced(spec),'只有中档项目使用时间预算')
    p=root/STATE
    need(p.is_file() and not p.is_symlink() and p.resolve().parent==root.resolve(),
         '中档进度缺失，请恢复本次记录，不能重新计时')
    data=load(p)
    t,end=data['start'],data['deadline']
    need(data['schema']==CLOCK and data['policy']==spec['balanced'] and
         data['project']==[spec[k] for k in ('name','edition','shot')] and
         type(data['round']) is int and 1<=data['round']<=MAX_ROUNDS and
         data['round']==1+len(data['previous']) and isinstance(data['attempts'],list) and
         set(data['verified'])<=set(STAGES) and type(data['rework']) is bool,
         '中档进度与项目或轮次不符')
    if t is None:
        need(end is None and data['complete'] is None and not data['verified'] and
             not data['attempts'] and data['round']==1 and data['updated'] is None,
             '中档记录不能回到未开始状态')
    else:
        need(type(t) is int and t>0 and end==t+SECONDS and t<=data['updated']<=end,
             '审片开始时间或截止时间无效')
        if data['complete'] is not None:
            need(t<=data['complete']<=end and 'zoom' in data['verified'] and not data['rework'],
                 '核对中档完成时间与原寸记录')
    return data


@contextmanager
def lease(root):
    """One foreground operation per edition. OS releases the lock on process exit."""
    lock=root/'.cos-balanced.lock'
    need(not lock.is_symlink() and lock.resolve().parent==root.resolve(),'中档锁路径异常')
    with lock.open('a+b') as stream:
        if not stream.tell():
            stream.write(b'1')
            stream.flush()
        stream.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('本版中档正在处理，保留现有进度，避免重复派工') from exc
        yield


def phase(data):
    if data['start'] is None:
        return 'not_started'
    if data['complete'] is not None:
        return 'reviewed'
    if now()>=data['deadline']:
        return 'expired'
    if data['rework']:
        return 'hold' if data['round']>=MAX_ROUNDS else 'rework'
    return 'active'


def remaining(data):
    if data['start'] is None:
        return SECONDS
    return max(0,min(SECONDS,data['deadline']-(data['complete'] or now())))


def checkpoint(data, reserve=0):
    need(data['start'] is not None and now()>=data['updated'],'请先启动审片，检查项目时钟是否回退')
    need(data['complete'] is None,'已完成本版独立审片，新画面需要新版本')
    need(remaining(data)>reserve,'BALANCED_HOLD 剩余时间不足，停止新增任务，保留已完成的证据和待审项')
    need(not data['rework'],'BALANCED_REWORK 请处理退回记录，另存返修轮次，不得跳过低分项')


def start(root,spec):
    with lease(root):
        data=state(root,spec)
        if data['start'] is None:
            t=now()
            data.update(start=t,deadline=t+SECONDS,updated=t)
            write(root/STATE,data)
        checkpoint(data)
        return data


def stamp(data):
    need(data['start'] is not None,'中档尚未开始')
    return dict(policy=data['policy'],start=data['start'],deadline=data['deadline'],
                round=data['round'],required=data['required'])


def validate_stamp(record):
    b=record.get('balanced')
    need(isinstance(b,dict) and set(b)=={'policy','round','start','deadline','required'} and
         isinstance(b['policy'],dict) and type(b['start'])is int and b['deadline']==b['start']+SECONDS and
         type(b['round'])is int and 1<=b['round']<=MAX_ROUNDS and isinstance(b['required'],list),
         '中档证据缺少本版的有效时间与范围')
    cfg=dict(schema=SCHEMA,review_mode=MODE,balanced=b['policy'],review_grid='2×2',target=b['policy']['target'])
    validate_spec(cfg)
    return b


def match(spec,record,root=None):
    if not is_balanced(spec):
        need('balanced' not in record and record.get('schema')!=DETAIL and 'review_focus' not in record,
             '中档重点盲审不能代替严格逐件审片')
        return
    b=validate_stamp(record)
    need(b['policy']==spec['balanced'],'中档记录属于其他项目版本')
    if root is not None:
        need(b==stamp(state(root,spec)),'中档记录来自另一轮或计时已改变')


def owner(path):
    for folder in path.resolve().parents:
        p=folder/'审片清单.json'
        if p.is_file():
            spec=load(p)
            need(is_balanced(spec),'请在独立的中档项目目录中操作')
            return folder,spec
    raise ValueError('找不到中档项目的审片清单')


def require_current(path,record,slot, *, new_work=False):
    root,spec=owner(path)
    data=state(root,spec)
    match(spec,record,root)
    entry=data['verified'].get(slot)
    need(entry and entry['sha256']==digest(path) and entry['file']==path.relative_to(root).as_posix()
         and data['start']<=entry['at']<=data['deadline'],'未在时间预算内完成当前证据的独立核验 · '+slot)
    if new_work:
        checkpoint(data,RESERVE['frame'] if slot=='detail' else RESERVE['zoom'])
    return data


def time_per_batch(data):
    samples=[e['seconds']/e['batches'] for e in data['attempts']
             if e.get('batches') and e.get('seconds',0)>0 and e.get('status') in ('passed','rework')]
    return max(FIRST_BATCH_SECONDS,math.ceil(sum(samples)/len(samples)*1.2)) if samples else FIRST_BATCH_SECONDS


def snapshot(data,live=False):
    result=dict(state=phase(data),round=data['round'],hours=HOURS,round_limit=MAX_ROUNDS,
                started=utc(data['start']),deadline=utc(data['deadline']),completed=utc(data['complete']),
                verified=sorted(data['verified']),attempts=len(data['attempts']),
                batch_seconds=time_per_batch(data),focus_limit=MAX_FOCUS,required=data['required'])
    if live:
        result.update(remaining_seconds=remaining(data),elapsed_seconds=SECONDS-remaining(data))
        if data['attempts']:
            last=data['attempts'][-1]
            result['last_attempt']={k:last.get(k) for k in ('slot','round','status','seconds','batches','images')}
        result['can_revise']=bool(data['attempts'] and not data['complete'] and
                                  data['round']<MAX_ROUNDS and remaining(data)>RESERVE['detail'])
    return result


def revised(root,spec,note):
    need(isinstance(note,str) and len(note.strip())>=4,'记录本轮真实返修与新版本路径')
    with lease(root):
        data=state(root,spec)
        need(data['start'] is not None and data['complete'] is None and
             data['round']<MAX_ROUNDS and data['updated']<=now() and remaining(data)>RESERVE['detail'],
             'BALANCED_HOLD 本次预算或返修轮数已用尽，保留阶段页')
        need(data['attempts'] or data['verified'],'首次送审前先完成本轮准备')
        data['previous'].append(dict(round=data['round'],verified=data['verified'],reason=note.strip(),
                                     required=data['required'],at=now()))
        keep=data['verified'].get('detail',{}).get('retain',[])
        data.update(round=data['round']+1,verified={},rework=False,updated=now(),
                    required=sorted(set(data['required'])|set(keep)))
        write(root/STATE,data)
        return snapshot(data,True)


def requested(spec):
    roles={'final'}
    if 'clean' not in spec.get('excluded',{}):roles.add('clean')
    if spec.get('ue',{}).get('requested') is True:roles.add('ue')
    return roles


def check_order(data,stage,role,record,spec,root):
    # Verify supporting sheets before spending a new batch on a dependent stage.
    if stage!='detail':
        for key in ('detail',*sorted(requested(spec) if stage=='zoom' else ())):
            stored=data['verified'].get(key)
            need(stored,'缺少本轮独立核验 · '+key)
            path=(root/stored['file']).resolve()
            need(path.is_relative_to(root) and path.is_file() and digest(path)==stored['sha256'],
                 '前一阶段的核验记录已变化 · '+key)
    expected=set(data['verified'])
    if stage!='detail':
        need('detail' in expected, '本轮需先取得独立分区核验')
    if stage=='zoom':
        roles=set(record['source']['images']) & {'final','clean','ue'}
        need(roles==requested(spec) and roles==expected & {'final','clean','ue'},
             '先完成每个交付角色的独立整图审片，不能删去待复核的净底或 UE')
        for key in roles:
            need(record['source']['images'][key]['sha256']==data['verified'][key]['render_sha256'],
                 '整图与本轮原寸复核来源不同')
    if stage=='frame':
        need(role in requested(spec),'只核验清单要求的整图角色，请先确认交付范围')

def forecast(data,packet):
    """Use the bundled issuer's actual batching algorithm, without starting the service."""
    import sys
    import importlib.util
    base=Path(__file__).resolve().parents[1]/'supervisor'
    name=str(base)
    sys.path.insert(0,name)
    try:
        module=importlib.util.spec_from_file_location('cos_local_plan',base/'visual.py')
        planner=importlib.util.module_from_spec(module)
        module.loader.exec_module(planner)
        batches=sum(1 for _ in planner.plan(packet))
    except (ImportError,OSError) as exc:
        raise ValueError('无法估算分批。请检查包内 supervisor 与图像依赖，未送审') from exc
    finally:
        sys.path.remove(name)
    stage=packet['stage']
    seconds=time_per_batch(data)*batches
    reserve=RESERVE[stage]
    issues=[]
    if batches>MAX_BATCHES[stage] or len(packet['images'])>MAX_IMAGES[stage]:
        issues.append('图证或批次数超出中档范围，核对重复视角和重点范围，不要删除必要图证')
    if remaining(data)<=seconds+reserve:
        issues.append('预估超出本轮可用时间，保留阶段结果，不启动新任务')
    if phase(data)!='active':
        issues.append('本轮当前不可启动送审')
    return dict(stage=stage,subjects=len(packet['subjects']),images=len(packet['images']),
                batches=batches,batch_limit=MAX_BATCHES[stage],expected_seconds=seconds,
                reserve_seconds=reserve,remaining_seconds=remaining(data),allowed=not issues,issues=issues)


def slot_of(stage,role):
    if stage=='frame':
        need(role in ('final','clean','ue'),'缺少当前交付角色')
        return role
    need(stage in ('detail','zoom') and not role,'审片阶段和角色不匹配')
    return stage


def check_sheet(spec,root,data,path,stage,role,*,prepare=False,dry=False):
    need(path.is_relative_to(root.resolve()),'仅能处理当前项目内的原表')
    slot=slot_of(stage,role)
    record=load(path)
    if 'balanced' not in record:
        need(stage=='frame' and prepare and not any(k in record for k in ('blind_ticket','blind_receipt')) and
             record.get('review_mode') not in ('quick','classic-local-1','strict'),
             '请使用中档本轮未签发的整图表或本轮生成的分区及原寸记录')
        record['balanced']=stamp(data)
        record.setdefault('context',{}).setdefault('user_floor',spec['target'])
    match(spec,record,root)
    check_order(data,stage,role,record,spec,root)
    if stage=='detail':
        need(record.get('schema')==DETAIL,'中档分区需重新实渲，不接收旧表')
    if stage=='zoom':
        need(record['source'].get('balanced')==stamp(data),'原寸表轮次不匹配')
    threshold=record.get('context',{}).get('user_floor',9) if stage=='frame' else record.get('minimum')
    need(threshold==spec['target'],'请保持项目的原目标分数')
    prev=data['verified'].get(slot)
    if prev:
        need(prev['file']==path.relative_to(root).as_posix() and digest(path)==prev['sha256'],
             '本轮已通过该角色，证据变化需要返修轮次')
    if prepare and not dry and 'balanced' not in load(path):
        write(path,record)
    return record


class Dispatch:
    """Keep the deadline across commands, rework and service retries."""
    def __init__(self,path,stage,role):
        self.path,self.stage,self.role=path,stage,role
        self.root,self.spec=owner(path)
        self.slot=slot_of(stage,role)
        self.lock=lease(self.root)
        self.started=None
        self.entry=None

    def __enter__(self):
        self.lock.__enter__()
        try:
            self.data=state(self.root,self.spec)
            self.record=check_sheet(self.spec,self.root,self.data,self.path,self.stage,self.role)
            self.saved=self.slot in self.data['verified']
            if not self.saved:
                checkpoint(self.data,RESERVE[self.stage])
            return self
        except BaseException:
            self.lock.__exit__(None,None,None)
            raise

    def __exit__(self,*exc):
        try:
            if self.entry and self.entry['status']=='running':
                self.save('pending')
        finally:
            self.lock.__exit__(*exc)

    def save(self,status):
        self.entry.update(status=status,seconds=max(0,now()-self.started))
        self.data['updated']=min(self.data['deadline'],max(self.data['updated'],now()))
        write(self.root/STATE,self.data)

    def preflight(self):
        if self.saved:return
        checked=preview(self.root/'审片清单.json',self.stage,self.path,self.role)
        need(checked['allowed'],'BALANCED_HOLD '+' / '.join(checked['issues']))
        prior=[a for a in self.data['attempts'] if a['round']==self.data['round'] and a['slot']==self.slot]
        need(len(prior)<2,'BALANCED_HOLD 同一任务已尝试两次，请保留原始记录并排查阻塞')

    def before(self,packet,case,model):
        checkpoint(self.data,RESERVE[self.stage])
        estimate=forecast(self.data,packet)
        print('BALANCED_PLAN',json.dumps(estimate,ensure_ascii=False),flush=True)
        need(estimate['allowed'],'BALANCED_HOLD '+' / '.join(estimate['issues']))
        previous=[a for a in self.data['attempts'] if a['round']==self.data['round'] and a['slot']==self.slot]
        need(all(a['case']==case and a['model']==model for a in previous),
             '本轮已有另一份图证或模型，不能重抽或改派')
        need(len(previous)<2,'BALANCED_HOLD 同一任务已尝试两次，请保留原始记录并排查阻塞')
        self.started=now()
        self.entry=dict(slot=self.slot,round=self.data['round'],case=case,model=model,at=self.started,
                        batches=estimate['batches'],images=estimate['images'],subjects=estimate['subjects'])
        self.data['attempts'].append(self.entry)
        self.save('running')

    def timeout(self):
        if self.saved:return None
        checkpoint(self.data,RESERVE[self.stage])
        return max(1,self.data['deadline']-RESERVE[self.stage]-now())

    def finish(self,result):
        import blind
        record=load(self.path)
        match(self.spec,record,self.root)
        if self.saved:
            require_current(self.path,record,self.slot)
            return
        if self.entry is None:
            # A previously returned result may only be recovered from the same recorded request.
            old=[e for e in self.data['attempts'] if e['round']==self.data['round'] and e['slot']==self.slot]
            need(old and old[-1]['case']==result.get('case') and old[-1]['model']==result.get('model'),
                 '找不到本轮对应的已发送请求')
            self.entry=old[-1]
            self.started=self.entry['at']
        if result.get('status')=='REVIEW_HOLD':
            self.save('pending')
            return
        evidence=blind.verified(record,self.path.parent,self.stage,self.role)
        need(evidence['case']==self.entry['case'],'回件与预计批次不符')
        checkpoint(self.data)
        if not evidence['passed'] or not result.get('passed'):
            self.data['rework']=True
            if self.stage=='detail':
                from review_focus import failed_subjects
                self.data['required']=failed_subjects(self.path.parent,record,evidence)
            self.save('rework')
            return
        entry=dict(at=now(),sha256=digest(self.path),file=self.path.relative_to(self.root).as_posix(),case=evidence['case'])
        if self.stage=='frame':
            entry['render_sha256']=record['render_sha256']
        if self.stage=='detail':
            gate=load(self.path.with_name('check.json'))
            need(gate['passed'] and gate['review_sha256']==entry['sha256'],'未通过分区技术核验')
            entry['scene_sha256']=gate['scene_sha256']
            entry['retain']=sorted(set(record.get('review_focus',[])) |
                                   {r['id']for r in record['items']+record.get('parts',[]) if r.get('risk') is True})
        need(entry['at']<self.data['deadline'],'BALANCED_HOLD 审片时间已到')
        self.data['verified'][self.slot]=entry
        if self.stage=='zoom':
            self.data['complete']=entry['at']
        self.save('passed')


def acceptance(spec,root,record,slot,path):
    """An on-time ledger is required in addition to normal signature validation."""
    match(spec,record,root)
    if is_balanced(spec):
        require_current(path,record,slot)


def attach_frame(manifest,path,role):
    spec=load(manifest)
    with lease(manifest.parent):
        data=state(manifest.parent,spec)
        if role not in data['verified']:
            checkpoint(data,RESERVE['frame'])
        check_sheet(spec,manifest.parent,data,path,'frame',role,prepare=True)


def preview(manifest,stage,path,role=None):
    """Preflight only. Never submits, exports, edits the rating sheet or creates a nonce on disk."""
    import blind
    root=manifest.parent
    spec=load(manifest)
    data=state(root,spec)
    record=check_sheet(spec,root,data,path,stage,role,prepare=True,dry=True)
    t=record.get('blind_ticket') or blind.setup_ticket(path,stage,role,'scene-maker',root if stage=='frame' else None)
    need(t['stage']==stage and t['role']==role,'核对当前阶段')
    packet,_,_=blind.manifest(record,path.parent,t)
    return forecast(data,packet)

def page_header(template,status):
    """Static ledger snapshot. The residual clock is drawn locally, never written into scores."""
    import html
    marker='<div class="reviewMethod" data-review-mode="strict">新版严格审片 · 独立判读与复核签发</div>'
    need(template.count(marker)==1,'检查中档页面模板')
    msg={'not_started':'尚未开始计时','active':'审片中','expired':'已到时，待审',
         'rework':'待返修','hold':'本轮已结束，待处理','reviewed':'独立审片已记录，仍需整体验收'}
    status=status or dict(state='hold',round=1,deadline=None,verified=[])
    until=html.escape(status.get('deadline') or '')
    badge=msg[status['state']]
    done='、'.join({'detail':'分区','final':'成片','clean':'净底','ue':'UE','zoom':'原寸'}[x]
                  for x in status['verified']) or '暂无'
    intro=('<div class="reviewMethod" data-review-mode="balanced" style="width:100%;line-height:1.8">'
           '<strong>中档均衡 · 12 小时重点盲审</strong>　'+badge+'　·　第 '+str(status['round'])+
           ' / 2 轮<br>每件技术核查，四格和最多 16 个重点件独立评分。整幅与原寸按角色独审。'
           '未选中物件没有独立视觉分。<br>已核验　'+done)
    if until:
        intro+='<br>截止时间　<time id="balEnd" datetime="'+until+'">'+until+'</time>'
        if status['state']=='active':
            intro+='　<span id="balRemaining"></span>'
        intro+=("""<script>(()=>{const el=document.getElementById('balEnd'),due=Date.parse(el.dateTime);
el.textContent=new Date(due).toLocaleString();const out=document.getElementById('balRemaining');
if(out){const tick=()=>{let s=Math.max(0,Math.ceil((due-Date.now())/1000));
out.textContent=s?'剩余 '+Math.floor(s/3600)+' 小时 '+Math.floor(s%3600/60)+' 分':'已到时，保留待审记录'};
tick();setInterval(tick,30000)}})()</script>""")
    template=template.replace("d.count.toLocaleString()+' 条物件与部件记录，最低 '+d.low.items+' 分'",
                              "d.count.toLocaleString()+' 条技术核查，重点独审 '+d.sample+' 项，样本最低 '+d.low.items+' 分'")
    return template.replace('出片前逐件检查','分区和重点检查').replace(marker,intro+'</div>').replace('出片前 · 逐区与逐件','出片前 · 四格与重点件')
