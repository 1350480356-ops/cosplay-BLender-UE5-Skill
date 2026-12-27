"""Only invoked by CosBlindIssuer's virtual service identity. No user-supplied paths."""
from pathlib import Path
import sys, os, zipfile, io, struct, json, re, tempfile, subprocess, hashlib, time, datetime, base64
import blind
import blind_rules as rules
from blind_rules import require, canonical, fingerprint, read
from transport import Isolated, emit
from review_identity import MODE, model_name, signed_run

ROOT=Path(__file__).resolve().parents[1]
SEC=Path(os.environ['ProgramData'])/'COSBackplateLab'
VAULT=SEC/'vault'
KEY=VAULT/'review-signing'
PUBLISHED=SEC/'state'
CACHE=VAULT/'cases'
TEMP=Path(os.environ['TEMP'])
POLICY,SSH=blind.host_paths()
BUILDER='scene-maker'
REVIEWER='codex-inspector'

def registered():
    global BUILDER, REVIEWER
    cfg,_=blind.policy()
    require(len(cfg['builders'])==1 and len(cfg['reviewers'])==1,'自动签发需要一对独立登记的身份')
    BUILDER=cfg['builders'][0]
    REVIEWER=next(iter(cfg['reviewers']))
    require(BUILDER!=REVIEWER,'独立审片与制作身份不得相同')

def tick():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def keyinfo():
    pub=KEY.with_suffix('.pub')
    require(pub.is_file() and KEY.is_file(),'签发凭据尚未由专用账户生成')
    fields=pub.read_text('utf-8').split()
    key=' '.join(fields[:2])
    fp=base64.b64encode(hashlib.sha256(base64.b64decode(fields[1],validate=True)).digest())
    return key,'SHA256:'+fp.decode().rstrip('=')

def provision():
    require(not POLICY.exists(),'已存在系统登记，拒绝更新')
    draft=PUBLISHED/'reviewers.draft.json'
    pub=KEY.with_suffix('.pub')
    if not KEY.exists():
        require(not pub.exists() and not draft.exists(),'已有登记痕迹，须核对原始签发端')
        op=subprocess.run([str(SSH),'-q','-t','ed25519','-N','','-f',str(KEY),'-C','cos-visual-agent'],
                          cwd=VAULT,capture_output=True,timeout=25)
        require(op.returncode==0,'Windows OpenSSH 无法在独立保管区生成签发凭据')
    k,fp=keyinfo()
    if not draft.exists():
        blind.policy_template(pub,BUILDER,REVIEWER,draft,9)
    data=read(draft)
    blind.validate_trust(data)
    require(data['reviewers']=={REVIEWER:k} and data['builders']==[BUILDER] and data['minimum']==9,
            '登记草案不匹配')
    return dict(status='PUBLIC_DRAFT',fingerprint=fp,policy_sha256=rules.file_hash(draft))

def trust():
    registered()
    cfg,exe=blind.policy()
    public_key,fp=keyinfo()
    require(BUILDER in cfg['builders'] and cfg['reviewers'].get(REVIEWER)==public_key,'登记与签发端不一致')
    return cfg,fp

def unpack(stream,root):
    header=stream.read(8)
    require(len(header)==8,'缺少包长度')
    size=struct.unpack('<q',header)[0]
    require(50<size<=2**31,'匿名包大小异常')
    with tempfile.TemporaryFile(dir=TEMP) as fp:
        while size:
            chunk=stream.read(min(size,2**20))
            require(chunk,'匿名包不完整')
            fp.write(chunk);size-=len(chunk)
        fp.seek(0)
        with zipfile.ZipFile(fp) as archive:
            names=archive.namelist()
            require(2<len(names)<=50000 and len(names)==len({e.lower()for e in names})
                    and {'manifest.json','rubric.json'}<=set(names),'提交内容不符合匿名包结构')
            for info in archive.infolist():
                n=info.filename
                require(n in ('manifest.json','rubric.json','selection.json') or
                        re.fullmatch(r'(?:[ABCD][1-4]|O\d{6}|S\d{5}|W\d+|whole|hero|ground|background|target|V[1-9](?:-[ABCD][1-4])?)\.png',n),
                        '只接收匿名图证，禁止输入自评、历史回件、脚本或私钥')
                require(info.compress_type==zipfile.ZIP_STORED and
                        info.file_size==info.compress_size and not (info.flag_bits&1)
                        and 0<info.file_size<=(320*2**20 if n.endswith('.png') else 16*2**20),
                        '仅允许原始未压缩的匿名提交')
                require(n!='selection.json' or info.file_size<=256, '模型选择字段异常')
                with archive.open(info)as f,(root/n).open('xb')as out:
                    while True:
                        chunk=f.read(2**20)
                        if not chunk:break
                        out.write(chunk)

def verified_job(folder):
    manifest=read(folder/'manifest.json')
    rules.exact(manifest,('schema','stage','binding','rules','images','subjects'),'包格式')
    stage=manifest['stage']
    require(stage in blind.LEVELS and manifest['schema']==rules.PROTOCOL
            and re.fullmatch('[0-9a-f]{64}',manifest['binding'])
            and manifest['rules']==fingerprint(rules.rulebook())
            and canonical(read(folder/'rubric.json'))==canonical(rules.judge_guide()),'工作流版本不符')
    images=manifest['images']
    require(set(images)=={p.stem for p in folder.glob('*.png')},'实拍图证清单不符')
    for code,meta in images.items():
        rules.exact(meta,('size','sha256'),'图像元数据')
        path=folder/(code+'.png')
        raster=path.read_bytes()
        size=list(struct.unpack('>II',raster[16:24]))
        require(size==meta['size'] and 0<min(size) and max(size)<=32768 and size[0]*size[1]<=100000000
                and hashlib.sha256(raster).hexdigest()==meta['sha256']
                and blind.neutral_png(raster)==raster,'图片已变更、含附加信息或尺寸越界')
        del raster
    subjects=manifest['subjects']
    ids=[s['id']for s in subjects]
    require(ids and len(ids)==len(set(ids)),'重复或空白物件')
    if stage=='detail':
        require(ids[:16]==list(rules.GRID) and ids[16:]==['O%06d'%(i+1) for i in range(len(ids)-16)],
                '十六区或物件编号不完整')
    elif stage=='frame':
        require(ids==list(rules.WEIGHTS) and set(blind.FRAME_VIEWS)<=set(images),'整幅缺少维度或图证')
    else:
        require(len(ids)%16==0 and len(ids)<=48 and ids==['V%d-%s'%(i+1,k)
                for i in range(len(ids)//16)for k in rules.GRID],'原寸复查分组不完整')
    for subject in subjects:
        code=subject['id']
        require(set(subject) in (set(('id','fields','proof','cross')),set(('id','fields','proof','cross','rect'))),'条目含额外字段')
        expected={'detail':list(rules.LOCAL),'frame':[code],'zoom':['quality']}[stage]
        require(subject['fields']==expected and isinstance(subject['proof'],list) and subject['proof']
                and isinstance(subject['cross'],list) and set(subject['proof']+subject['cross'])<=set(images)-{'target'},
                '有条目缺图或检查维度异常')
        if stage=='frame':
            require(subject['proof']==list(blind.FRAME_VIEWS),'全图图证不齐')
        if stage=='zoom' or code in rules.GRID:
            require(subject['proof']==[code],'分区主证据错位')
        if 'rect' in subject:
            require(len(subject['rect'])==4 and all(type(v)is int and abs(v)<=1000000 for v in subject['rect']),'坐标无效')
    return manifest

def same_case(folder,manifest):
    packet=verified_job(folder)
    require(packet==manifest,'待签期间图证发生变化')

def reply_blob(folder):
    raw=(folder/'decision.json').read_bytes()
    sig=(folder/'decision.json.sig').read_text('ascii')
    answer=json.loads(raw)
    require(raw==canonical(answer) and sig.startswith('-----BEGIN SSH SIGNATURE-----')
            and answer['case']==folder.name and answer['reviewer']==REVIEWER,'签发记录不完整')
    return raw,sig

def result(folder,data,photos,cached):
    raw,sig=reply_blob(folder)
    answer=json.loads(raw)
    respect=blind.authenticate(dict(builder=BUILDER),answer,sig)
    scored=rules.evaluate(data,answer,photos)
    summary=rules.summary(data,answer,scored,respect)
    attested=read(folder/'audit.json')
    require(attested['case']==answer['case'] and attested['sha256']==hashlib.sha256(raw).hexdigest(),
            '签发审计不符')
    return dict(status='SIGNED',case=answer['case'],reviewer=REVIEWER,run=answer['run'],
                cached=cached,decision=base64.b64encode(raw).decode('ascii'),signature=sig,
                review_passed=summary['passed'],audit=attested)

def issue():
    trust()
    photos=rules.catalog()
    with tempfile.TemporaryDirectory(dir=TEMP,prefix='evidence-')as tmp:
        folder=Path(tmp)
        unpack(sys.stdin.buffer,folder)
        packet=verified_job(folder)
        choice=folder/'selection.json'
        chosen=None
        if choice.exists():
            request=read(choice)
            rules.exact(request,('model','protocol'),'模型设置')
            require(request['protocol']==MODE and choice.read_bytes()==canonical(request),'请求格式不符')
            chosen=model_name(request['model'])
        case=fingerprint(packet)
        CACHE.mkdir(exist_ok=True)
        saved=CACHE/case
        saved.mkdir(exist_ok=True)
        if (saved/'decision.json.sig').is_file():
            return result(saved,packet,photos,True)
        if (saved/'hold.json').is_file():
            return dict(status='REVIEW_HOLD',case=case,cached=True,issues=read(saved/'hold.json'))
        import visual
        selection_file=saved/'selection.json'
        if selection_file.is_file():
            previous=read(selection_file)['model']
            require(chosen in (previous,None),'本次审片已绑定另一模型。请恢复原选择，不要重复抽审')
            chosen=previous
        elif chosen:
            require(not any(saved.iterdir()),'旧任务不得更换模型重新审查')
            blind.store(selection_file,dict(model=chosen))
        api=Isolated(model=chosen)
        if not (saved/'approved.json').exists():
            answer,audit,holds=visual.review(api,folder,packet,photos,saved,REVIEWER)
            if holds:
                blind.store(saved/'hold.json',holds)
                return dict(status='REVIEW_HOLD',case=case,cached=False,issues=holds)
            require(answer['case']==case and answer['reviewer']==REVIEWER,'判读与任务不符')
            rules.evaluate(packet,answer,photos)
            require(audit and all(v['verified'] and v['reader']!=v['checker'] for v in audit),
                    '缺少独立审片与复核记录')
            if chosen:
                answer['run']=signed_run(case,chosen,audit,len(packet['subjects']))
            blind.store(saved/'approved.json',{'answer':answer,'review':audit})
        signed=read(saved/'approved.json')
        answer=signed['answer']
        require(answer['case']==case and signed['review'] and all(v['verified'] and
                v['reader']!=v['checker'] for v in signed['review']),'未经双会话核准')
        if chosen:
            require(answer['run']==signed_run(case,chosen,signed['review'],len(packet['subjects'])),
                    '实际模型与绑定回执不一致')
        same_case(folder,packet)
        rules.evaluate(packet,answer,photos)
        dst=saved/'decision.json'
        payload=canonical(answer)
        if not dst.exists():
            with dst.open('xb')as f:f.write(payload)
        require(dst.read_bytes()==payload,'回件不是原始判读')
        trust()
        audit=saved/'audit.json'
        if not audit.exists():
            blind.store(audit,dict(case=case,sha256=hashlib.sha256(payload).hexdigest(),issued=tick(),stage=packet['stage'],
             subjects=len(answer['rows']),batches=len(signed['review']),reviews=signed['review'],
             brief_sha256=rules.file_hash(ROOT/'references/reviewer-brief.md'),rulebook=packet['rules']))
        op=subprocess.run([str(SSH),'-Y','sign','-f',str(KEY),'-n',blind.NAMESPACE,str(dst)],
                           cwd=VAULT,capture_output=True,timeout=50,stdin=subprocess.DEVNULL)
        require(op.returncode==0,'独立签发端无法完成签名')
        return result(saved,packet,photos,False)

def main():
    require(ROOT==POLICY.parent/'Issuer' and ROOT.resolve()==ROOT
            and SEC.resolve()==SEC and VAULT.resolve()==VAULT and TEMP.resolve()==TEMP,
            '未安装至独立签发环境')
    action=sys.argv[1]
    if action=='ENROLL':return provision()
    if action=='CHECK':
        api=Isolated()
        api.start()
        if not POLICY.exists():
            return dict(status='PENDING_ENROLLMENT',login='chatgpt',photos=len(rules.catalog()))
        cfg,fp=trust()
        import visual
        return dict(status='ISSUER_READY',login='chatgpt',fingerprint=fp,minimum=cfg['minimum'],
                    protocol=MODE,mandate=visual.PROTOCOL,
                    builder=BUILDER,reviewer=REVIEWER,photos=len(rules.catalog()))
    require(action=='ISSUE','unsupported operation')
    return issue()

if __name__=='__main__':
    try:
        emit('DONE',main())
    except Exception as exc:
        message=type(exc).__name__
        if isinstance(exc,(RuntimeError,ValueError)) and not isinstance(exc,json.JSONDecodeError):
            message+=' '+str(exc)[:230]
        elif isinstance(exc,OSError):
            message+=' '+str(getattr(exc,'winerror',None) or exc.errno)
        try:
            import traceback
            frames=traceback.extract_tb(exc.__traceback__)
            with (PUBLISHED/'diagnostic.log').open('a',encoding='utf8')as f:
                f.write(tick()+' '+message+' '+str([(Path(v.filename).name,v.lineno)for v in frames[-4:]])+'\n')
        except Exception:pass
        emit('FAIL',dict(status='HOLD',reason=message))
