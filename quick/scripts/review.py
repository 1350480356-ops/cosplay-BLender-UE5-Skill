"""Classic visual review. The reviewer supplies observations. The program checks evidence and arithmetic."""
from pathlib import Path
from decimal import Decimal
import argparse
import csv
import hashlib
import json
import math

WEIGHTS={'camera':15,'composition':10,'construction':15,'materials':20,'contact':12,'lighting':15,'air':5,'output':8}
GATES=['brief_matched','no_people','all_assets_reviewed','physical_pass','repeatable','native_crop_reviewed','clean_plate','rights_checked']
VIEWS=['whole','hero','ground','background','before','after']
MODE='classic-local-1'
def read(path):
    def unique(pairs):
        obj={}
        for key,value in pairs:
            if key in obj:raise ValueError('JSON 字段重复 '+key)
            obj[key]=value
        return obj
    def invalid(token):raise ValueError('无效 JSON 数值 '+token)
    return json.loads(Path(path).read_text('utf-8-sig'),object_pairs_hook=unique,parse_constant=invalid)

def number(value):
    return type(value) in (float,int) and 0<=value<=10 and math.isfinite(value)

def filled(value):
    return isinstance(value,str) and value.strip().casefold() not in ('','-','待填','待补','待定','待查','未填','todo','tbd','none','n/a','...')

def floors(record,target=9):
    ctx=record.get('context') or {}
    if not isinstance(ctx,dict):raise ValueError('评分门槛格式无效')
    extra=ctx.get('user_floor',0)
    each=ctx.get('component_floor',8.5)
    if not (number(target) and target>=9 and number(extra) and number(each) and each>=8.5):
        raise ValueError('整幅目标为 9 到 10 分，单项底线为 8.5 到 10 分')
    total=max(9.0,target,extra)
    return total,max(each,total if total>9 else 8.5)

def sha(path):
    with path.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def check(record,root,role=None,target=9):
    root=Path(root)
    issues=[]
    if record.get('review_mode',MODE)!=MODE or set(record).intersection({'blind_ticket','blind_receipt'}):
        issues.append('请为经典四格版单独填写本次看图记录')
    goal,minimum=floors(record,target)
    def evidence(ref,label):
        if not filled(ref):issues.append(label+' 缺路径');return
        p=(root/ref).resolve()
        if p.suffix.lower() not in ('.png','.exr','.jpg','.jpeg','.tif','.tiff','.webp') or not p.is_file() or p.stat().st_size<64:
            issues.append(label+' 证据不可用 '+ref);return
        return p
    if not filled(record.get('camera_lock')):issues.append('缺机位、分辨率、曝光记录')
    if not filled(record.get('iteration')):issues.append('缺改动与复核结论')
    for k in GATES:
        if record.get('gates',{}).get(k) is not True:issues.append('未过 '+k)
    seen=set()
    for key in VIEWS:
        p=evidence(record.get('views',{}).get(key),key)
        if p:
            stamp=sha(p)
            if stamp in seen:issues.append('重复使用同一视图 '+key)
            seen.add(stamp)
            if key=='whole' and record.get('render_sha256')!=stamp:issues.append('全图与审片记录不对应，需更新图证并复评')
    ledger=root/(record.get('assets_csv') or 'assets.csv')
    rows=[]
    if ledger.is_file():
        with ledger.open(encoding='utf-8-sig',newline='')as f:rows=list(csv.DictReader(f))
    if not rows:issues.append('缺逐件台账')
    ids=set()
    for i,row in enumerate(rows,2):
        name=row.get('id') or ''
        if not filled(name)or name in ids:issues.append(f'台账第{i}行 ID 缺失或重复')
        ids.add(name)
        for k in ('source','scale','silhouette','construction','surface','age','support','variation','check'):
            if not filled(row.get(k)):issues.append(name+' 缺 '+k)
        if row.get('check')!='pass':issues.append(name+' 待修')
        evidence(row.get('proof'),name)
    points=Decimal(0)
    rated=0
    for key,weight in WEIGHTS.items():
        row=record.get('scores',{}).get(key,{})
        n=row.get('rating')
        if not number(n):issues.append('缺有效评分 '+key);continue
        if n<minimum:issues.append(f'单项低于{minimum:g} '+key)
        if not filled(row.get('reason')):issues.append('缺观察结论 '+key)
        if row.get('view') not in VIEWS:issues.append('缺图证 '+key)
        points+=Decimal(str(n))*weight
        rated+=1
    if points<Decimal(str(goal))*100:issues.append(f'加权总分低于{goal:g}')
    return dict(review_mode=MODE,passed=not issues,threshold=goal,component_floor=minimum,
                weighted=float(points/100) if rated==len(WEIGHTS) else None,assets=len(rows),issues=issues,
                meaning='制作方据图自评。程序核对文件、台账、硬检查和未取整的加权成绩。')



if __name__=='__main__':
    import sys
    if hasattr(sys.stdout,'reconfigure') and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import review_page

    ap=argparse.ArgumentParser(description='Check one rating sheet and refresh its project review page.')
    ap.add_argument('record',type=Path)
    opts=ap.add_mutually_exclusive_group()
    opts.add_argument('--delivery',type=Path,help='Use this project manifest if not in an ancestor folder')
    opts.add_argument('--sheet-only',action='store_true',help='Read the rating sheet only. Never certifies a project.')
    a=ap.parse_args()
    result=check(read(a.record),a.record.parent)
    result['sheet_passed']=result['passed']
    if a.sheet_only:
        result['scope']='sheet-only'
        result['meaning']+=' 只读单表检查，不能作为项目交付结论。'
    else:
        result['scope']='delivery'
        try:
            page=review_page.refresh_for_sheet(a.record,a.delivery)
            result['page']=page
            if not page['passed']:
                result['issues'].append('审片页未通过，查看 page.issues')
        except review_page.ERRORS+(ImportError,) as exc:
            result['issues'].append('审片页未就绪 · '+str(exc))
        result['passed']=not result['issues'] and result.get('page',{}).get('passed',False)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['passed'] else 2)
