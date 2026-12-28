"""Balanced detail scope. The local ledger covers every object. Only sampled rows have visual grades."""
from pathlib import Path
import hashlib
import re

import review_budget as clock
from review_budget import need

CELLS=('A1','A2','B1','B2')
WEAR=('location','cause','protected')
LOCAL=('placement','geometry','surface','wear')


def filled(s):
    return isinstance(s,str) and s.strip().casefold() not in ('','-','待查','待填','待定','none','n/a','todo')


def wear_errors(row):
    wear=row.get('wear_detail')
    if not isinstance(wear,dict):
        return ['wear_detail']
    errors=['wear_detail.'+name for name in WEAR if not filled(wear.get(name))]
    if wear.get('intensity') not in ('light','moderate','heavy'):
        errors.append('wear_detail.intensity')
    if str(wear.get('location')).strip().casefold()==str(wear.get('protected')).strip().casefold():
        errors.append('same wear and protected area')
    return errors


def intersect(rect,other):
    if not rect:
        return 0
    return max(0,min(rect[2],other[2])-max(rect[0],other[0]))*max(0,min(rect[3],other[3])-max(rect[1],other[1]))


def rows_of(sheet,inventory):
    import detail_gate as gate
    by={o['id']:o for o in inventory['objects']}
    rows=gate.merged_items(sheet,by)
    need(rows and len(rows)==len(by) and len({o['id']for o in inventory['objects']})==len(inventory['objects'])
         and {r['id']for r in sheet['items']}=={o['id']for o in inventory['objects']}
         and {r['id']for r in rows}==set(by),'物件与合并子件必须全部登记且编号唯一')
    return rows,by


def select(capture,inventory,sheet,*,draft=False):
    """Stable, reproducible selection. It never reads grade values or previous visual scores."""
    rows,by=rows_of(sheet,inventory)
    need([r['id']for r in capture['rows']]==list(CELLS),'中档只接受四次独立区域实渲')
    cells={z['id']:z['core'] for z in capture['rows']}
    w,h=capture['camera']['size']
    center=(w//4,h//4,3*w//4,3*h//4)
    manual=sheet.get('review_focus',[])
    required=sheet.get('balanced',{}).get('required',[])
    need(all(isinstance(v,list) and all(filled(i)for i in v) for v in (manual,required)),'重点列表需要真实物件编号')
    must=set(manual+required)
    missing=must-set(by)
    need(not missing or draft,'缺少指定重点或退回项，补齐原编号再复核 · '+str(sorted(missing)[:4]))
    ranked=[]
    for row in rows:
        key=row['id']
        obj=by[key]
        part=obj.get('type')=='part'
        src=by[row['parent']] if part else obj
        rect=src.get('rect')
        zones=src.get('zones',[]) or []
        label=' '.join(str(x)for x in (key,src.get('name'),src.get('mesh'))).casefold()
        materials=tuple(src.get('materials') or ())
        surface=label+' '+' '.join(map(str,materials)).casefold()
        if row.get('risk') is True:
            must.add(key)
        if 'risk' in row:
            need(type(row['risk'])is bool,'risk 使用布尔值')
        family=src.get('group') or src.get('type') or ''
        group=(family,materials)
        host=src['id']
        area=intersect(rect,(0,0,w,h))
        core=intersect(rect,center)
        cell=max(zones,key=lambda z:intersect(rect,cells[z])) if zones else None
        flags=[]
        if part:flags.append('合并子件')
        if obj.get('extra_required') or not zones:flags.append('遮挡或需补证')
        if src.get('instanced'):flags.append('实例')
        if re.search('cloth|silk|velvet|fabric|drape|curtain|布料|衣|裙|织|绸|帘|丝绒',surface):flags.append('布料')
        if re.search('join|bolt|contact|foot|hinge|bracket|support|钉|接|轴|扣|支撑|柱脚|受力|榫',label):flags.append('接触与装配')
        if re.search('reflect|glass|mirror|water|crystal|金属|水面|镜|晶|玻璃|反射',surface):flags.append('反光与透明')
        if re.search(r'\b(?:hero|front|face|visage|hand|crown|foreground)\b|前景|特写|主件|手持|面甲|头冠|王冠|下颌',label):flags.append('近景与主体')
        if re.search('lamp|lantern|light|sconce|pendant|灯|烛|发光',label):flags.append('灯具与发光')
        # An enclosing box is not a visibility mask. Room shells and fog can
        # fill the entire image. Reserve space for small, central, complex parts.
        fraction=area/(w*h)
        if 0<fraction<=.012:flags.append('小件细节')
        if fraction>=.2:flags.append('大面积结构')
        prominence=min(1,fraction/.012,.09/max(.09,fraction))
        center_share=core/max(1,area)
        complexity=min(1,len(materials)/8)+min(1,(src.get('polygons') or 0)/25000)*.35
        score=prominence*(1+center_share)+.45*center_share+.65*complexity
        if not area:score*=.5
        if part:score*=.88
        ranked.append(dict(id=key,group=group,family=family,host=host,cell=cell,zones=zones,priority=score,
                           flags=flags,order=hashlib.sha256(key.encode()).hexdigest()))
    need(len(must)<=clock.MAX_FOCUS,'指定的高风险项已超过中档容量。保留全部必查项，当前目录待审，可另建严格版')
    ranked.sort(key=lambda r:(-r['priority'],r['order']))
    selected={}
    def add(record,reason):
        if len(selected)<clock.MAX_FOCUS and record['id']not in selected:
            selected[record['id']]={**record,'why':reason}

    for item in ranked:
        if item['id']in must:
            add(item,'退回必查' if item['id'] in required else '指定重点')
    def choose(options,reason):
        if not options or len(selected)>=clock.MAX_FOCUS:return
        hosts={r['host'] for r in selected.values()}
        groups={r['group'] for r in selected.values()}
        families={r['family'] for r in selected.values()}
        best=min(options,key=lambda r:(r['host'] in hosts,r['group'] in groups,
                                      r['family'] in families,-r['priority'],r['order']))
        add(best,reason)

    for key in CELLS:
        if any(s['cell']==key for s in selected.values()):continue
        options=[r for r in ranked if key in r['zones'] and r['id'] not in selected]
        choose([r for r in options if r['cell']==key] or options,'区域覆盖 '+key)
    for tag in ('近景与主体','接触与装配','布料','反光与透明','灯具与发光','合并子件',
                '小件细节','遮挡或需补证','实例','大面积结构'):
        if any(tag in s['flags'] for s in selected.values()) and tag!='遮挡或需补证':continue
        options=[r for r in ranked if tag in r['flags'] and r['id']not in selected]
        if tag=='遮挡或需补证':
            options=[r for r in options if '合并子件' not in r['flags']] or options
        choose(options,tag)
    while len(selected)<min(len(ranked),clock.MAX_FOCUS):
        choose([r for r in ranked if r['id'] not in selected],'材质与系列覆盖')
    # The service processes camera zones in order. Reusing the last zone first
    # reduces extra raster transfers without weakening any checks.
    order=['B2','A1','A2','B1',None]
    selected=sorted(selected.values(),key=lambda r:(order.index(r['cell']),r['order']))
    targets=[dict(id=e['id'],code='O%06d'%(i+1),why=e['why'],zone=e['cell'],flags=e['flags'],
                  extra_required=bool(by[e['id']].get('extra_required') or not by[e['id']].get('zones')))
             for i,e in enumerate(selected)]
    return dict(total=len(rows),sample_count=len(targets),technical_only=len(rows)-len(targets),
                zones=list(CELLS),selected=targets,missing_required=sorted(missing))


def prepare(sheet,data):
    sheet.update(schema=clock.DETAIL,balanced=clock.stamp(data),review_focus=[])
    return sheet


def shortlist(root,focus=None,*,draft=False):
    import detail_gate as gate
    path=root/'review.json'
    owner,spec=clock.owner(path)
    with clock.lease(owner):
        data=clock.state(owner,spec)
        sheet=gate.load(path)
        clock.match(spec,sheet,owner)
        need(sheet['schema']==clock.DETAIL,'请选择本版中档分区目录')
        capture,inventory=gate.read_capture(root)
        need(sheet['capture_sha256']==gate.hashfile(root/'tiles.json') and
             sheet['inventory_sha256']==gate.hashfile(root/'subjects.json'),'分区来源发生变化')
        if focus:
            clock.checkpoint(data)
            need(not any(k in sheet for k in ('blind_ticket','blind_receipt')),'已提交的清单不能改选')
            sheet['review_focus']=sorted(set(sheet.get('review_focus',[])+focus))
        result=select(capture,inventory,sheet,draft=draft and not focus)
        if focus:
            clock.write(path,sheet)
        result['round']=data['round']
        result['deadline']=clock.utc(data['deadline'])
        result['single_view_ceiling']=9.5
        result['witness_required']=spec['target']>9.5
        result['scheduled_objects']=[s['id']for s in result['selected']if s['extra_required']]
        dest=root/'重点清单.json'
        need(not dest.exists() or ('selected' in gate.load(dest) and 'zones'in gate.load(dest)),
             '已有其他同名文件，请勿覆盖')
        clock.write(dest,result)
        return result

def projection(sheet,base):
    """Keep the full local file in blind.base_data. Send only named, checked PNGs."""
    import detail_gate as gate
    clock.validate_stamp(sheet)
    need(sheet.get('schema')==clock.DETAIL and sheet.get('minimum')==sheet['balanced']['policy']['target'],
         '重点审片清单与时间预算不符')
    run,inventory=gate.read_capture(base)
    plan=select(run,inventory,sheet)
    rows,by=rows_of(sheet,inventory)
    lookup={q['id']:q for q in rows}
    selected={q['id'] for q in plan['selected']}
    proof=sheet.get('proof',{})
    extra=sheet.get('witnesses',{})
    need(type(proof)is dict and type(extra)is dict,'核对本版附图')
    seen={e['sha256'] for e in run['rows']}
    for key,meta in proof.items():
        need(filled(key) and isinstance(meta,dict),'附图需要唯一编号')
        p=gate.safe(base,meta['file'])
        need(p.name not in ('check.json','review.json','tiles.json','subjects.json')
             and p.suffix.lower() in ('.png','.exr','.jpg','.webp','.jpeg','.json','.csv')
             and p.name not in {k+'.png'for k in CELLS}
             and gate.hashfile(p)==meta['sha256'] and meta['sha256'] not in seen,
             '附证丢失、重复或被更换 · '+key)
        seen.add(meta['sha256'])
    def is_png(key):
        return Path(proof[key]['file']).suffix.lower()=='.png'
    for row in list(sheet['zones'])+rows:
        key=row['id']
        need(row.get('issues')==[] and not wear_errors(row),'仍有待修项或使用痕迹缺失 · '+key)
        refs=row.get('proof',[])
        need(type(refs)is list and len(refs)==len(set(refs)) and set(refs)<=set(proof),'附图关联错误 · '+key)
    for row in rows:
        key=row['id']
        src=by[key]
        linked=row.get('zones')
        refs=row.get('proof',[])
        how=row.get('inspection')
        need(not src.get('blockers'),'存在几何或依赖警报，不能略过 · '+key)
        need(type(linked)is list and len(linked)==len(set(linked)) and
             set(src.get('zones')or ())<=set(linked)<=set(CELLS),'物件与分区不一致 · '+key)
        need(how in ('camera','both','supplement')and (how=='supplement'or linked),
             '检查方式或主视图缺失 · '+key)
        other=not src.get('zones') or src.get('extra_required') or how!='camera'
        if other:
            need(refs,'缺少独立实测或附图 · '+key)
        if key in selected:
            need(not other or any(map(is_png,refs)),'重点项需要实际 PNG 附证 · '+key)
        else:
            need(all(row.get(k) is None for k in LOCAL),'技术核查项不得填写或继承视觉分数 · '+key)
    must_send=set()
    items,objects=[],[]
    for item in plan['selected']:
        row=lookup[item['id']]
        obj=by[row['id']]
        refs=[p for p in row['proof'] if is_png(p)]
        need(len(refs)<=2,'重点项最多两张独立实渲附图，其他检查保留在本地台账 · '+row['id'])
        if row.get('inspection')=='camera' and not item['extra_required']:
            need(len(refs)<=1,'作为主证的区域实渲之外只加一张附图，给独立旁证保留位置')
        must_send.update(refs)
        items.append(dict(row,proof=refs))
        objects.append(obj)
    for row in sheet['zones']:
        refs=[p for p in row.get('proof',[]) if is_png(p)]
        need(len(refs)<=1,'每格最多一张额外角度，请保留最能说明风险的图证')
        must_send.update(refs)
    allowed=set(CELLS)|{v['code']for v in plan['selected']}
    verify_witnesses(sheet,allowed)
    relevant={k:p for k,p in proof.items()if k in must_send}
    return dict(sheet,items=items,parts=[],proof=relevant),run,dict(inventory,objects=objects),plan


def verify_witnesses(sheet,allowed):
    extra=sheet.get('witnesses',{})
    need(isinstance(extra,dict),'旁证目录格式无效')
    supplied=set()
    for e in extra.values():
        labels=e['subjects']
        need(labels and len(labels)==len(set(labels)) and set(labels)<=allowed and not set(labels)&supplied,
             '中档每项至多一份异角度旁证，核对本轮重点编号')
        supplied.update(labels)
    target=sheet['balanced']['policy']['target']
    if target>9.5:
        need(supplied==allowed,'目标高于单视图上限 9.5，必须为每个独审项准备可靠的第二视角')


def failed_subjects(base,sheet,summary):
    """Map the returned anonymous row codes back to local IDs for the next round."""
    plan=select(clock.load(base/'tiles.json'),clock.load(base/'subjects.json'),sheet)
    low=set(summary.get('below',[]))
    low.update(v['id'] for v in sheet['blind_receipt']['answer']['rows'] if v.get('unresolved'))
    return sorted(set(sheet.get('review_focus',[])) | set(sheet['balanced']['required']) |
                  {r['id'] for r in sheet['items']+sheet.get('parts',[]) if r.get('risk') is True} |
                  {r['id']for r in plan['selected'] if r['code']in low})
