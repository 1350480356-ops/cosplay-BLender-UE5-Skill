"""One project-level review choice. No renderer, reviewer or service is started by menu, init or status."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PROMPT = """本项目选哪种审片方式？两种都默认四格，保留布料模拟、结构装配、零件精雕与原寸复查。
1  原版快速 · 当前会话看实渲图并自评，流程较快，无需独立签发。适合试稿和快速迭代。
2  新版严格 · 独立判读、复核签发、逐件返修。检查更细，有助于提高整体精细度，复杂场景可能跑十几个小时，也会使用已登录的 Codex 额度。
回复「原版」或「新版」即可。已选的项目版本沿用原决定。"""
EN = ('Choose quick or strict. Quick uses local visual self-review. Strict adds independent '
      'review, countersigning and rework for finer detail. Complex reviews may take well over '
      'ten hours and use Codex quota. Both start at 2x2.')
LABELS = {'quick': '原版快速 · 看图自评', 'strict': '新版严格 · 独立盲审'}
SCHEMAS = {'cos-classic-delivery-1': 'quick', 'cos-delivery-1': 'strict'}
CODES = {'quick': 'cos-classic-detail-1', 'strict': 'cos-detail-review-2'}

def select(arg=None, *, interactive=False):
    if arg is None:
        print(PROMPT)
        print(EN,flush=True)
        if interactive and sys.stdin and sys.stdin.isatty():
            try:arg=input('1 / 2 > ').strip()
            except EOFError:pass
    if arg is None or not str(arg).strip():
        print('REVIEW_MODE_REQUIRED --review-mode quick | strict')
        return None
    s=str(arg).strip().lower().replace(' ','')
    for mode,values in [('quick',('1','quick','classic','original','原版','快速','原版快速','原版快速审片','快速审片')),
                        ('strict',('2','strict','new','新版','严格','新版严格','新版严格审片','严格审片'))]:
        if s in values:return mode
    raise ValueError('请选择原版快速 quick 或新版严格 strict。没有自动切换。')

def initial_choice(value,dialog,project):
    if value is not None:
        return select(value)
    interactive=bool(sys.stdin and sys.stdin.isatty())
    if dialog or (sys.platform=='win32' and interactive):
        try:
            from review_picker import choose
            choice=choose(project)
        except Exception as e:
            print('DIALOG_UNAVAILABLE',str(e),file=sys.stderr)
            return select(interactive=interactive)
        if choice is None:
            print('REVIEW_CANCELLED')
            return None
        return select(choice)
    return select(interactive=interactive)

def getdoc(path):
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError('重复字段 '+k)
            d[k]=v
        return d
    def bad(n):raise ValueError('无效数值 '+n)
    doc=json.loads(Path(path).read_text('utf-8-sig'),object_pairs_hook=unique,parse_constant=bad)
    if not isinstance(doc,dict):raise ValueError('无效清单')
    return doc

def mode_of(doc):
    mode=SCHEMAS.get(doc.get('schema'))
    if not mode:raise ValueError('请指定由本技能生成的审片清单')
    # Pre-choice documents used the strict protocol. Never infer quick from a failed review.
    if doc.get('review_mode','strict')!=mode:
        raise ValueError('审片方式与此版清单不符。切换请另建版本，保留本轮图证和评分。')
    floor=doc.get('target',9)
    if type(floor)not in (int,float) or not 9<=floor<=10:raise ValueError('项目目标应在 9 到 10 分之间')
    if mode=='quick'and doc.get('review_grid') not in ('2×2','2x2','4',4,{'columns':2,'rows':2}):
        raise ValueError('原版快速审片采用四格，请恢复 2×2 或另建版本。')
    return mode

def run(mode,script,params):
    if mode not in LABELS or Path(script).name!=script:raise ValueError('Invalid entry point')
    entry=(ROOT/'quick' if mode=='quick' else ROOT)/'scripts'/script
    if not entry.is_file():raise ValueError('缺少本版本工具 '+script)
    return subprocess.call([sys.executable,'-B','-X','utf8',str(entry),*map(str,params)])

def local_page(params):
    return run('quick','review_page.py',params)

def active(doc):
    mode=mode_of(doc)
    return {'review_mode':mode,'label':LABELS[mode],'review_grid':doc.get('review_grid'),
            'target':doc.get('target',9),'independent':mode=='strict','scripts':'quick/scripts'if mode=='quick'else 'scripts'}

def detail_form(where):
    p=Path(where).resolve()
    if p.is_file():
        if p.name!='review.json':raise ValueError('需要分区评分表 review.json')
        return p
    if (p/'tiles.json').is_file():return p/'review.json'
    selected=getdoc(p/'gpu.json')['selected']
    x=(p/selected['output']).resolve()
    if x.name!='tiles.json' or not x.is_relative_to(p)or hashlib.sha256(x.read_bytes()).hexdigest()!=selected['sha256']:
        raise ValueError('原始分区报告与设备记录不匹配')
    return x.parent/'review.json'

def same_detail(cfg,folder):
    path=detail_form(folder)
    data=getdoc(path)
    if data.get('schema')!=CODES[mode_of(cfg)]:raise ValueError('分区记录属于另一种审片方式。请用当前版本重新取证。')
    if data.get('minimum',0)<cfg.get('target',9):raise ValueError('分区门槛低于项目目标，请按项目要求重新看图')
    grid=cfg.get('review_grid')
    if grid is not None:
        import review_grid as rg
        raw=getdoc(path.parent/'tiles.json')
        if rg.shape(grid)!=rg.captured(raw):raise ValueError('项目与实渲的分格不一致')
    return path

def main(args):
    if not args or args[0]in ('-h','--help','menu'):
        print(PROMPT); print(EN)
        print('init DIR --review-mode {quick,strict} [--name NAME] [--edition V01] [--target 9.5]')
        print('status | doctor | tiles | detail | render | frame | zoom | build | check | submit | dual  MANIFEST [arguments]')
        return 0
    op=args[0]
    if op in ('init','zoom','build','check'):
        return run('strict','review_page.py',args)
    if len(args)<2:raise ValueError('请在操作名后提供审片清单路径')
    manifest=Path(args[1]).resolve()
    cfg=getdoc(manifest)
    mode=mode_of(cfg);tail=args[2:]
    if op=='status':
        print(json.dumps(active(cfg),ensure_ascii=False,indent=2));return 0
    if op in ('doctor','submit'):
        if mode!='strict':raise ValueError('原版快速使用当前会话看图自评，不调用独立服务。')
        if op=='doctor':
            if tail:raise ValueError('doctor 不需要额外参数')
            return run(mode,'auto_blind.py',['doctor'])
        if len(tail)<2 or tail[0] not in ('detail','frame','zoom'):
            raise ValueError('submit 需要指定 detail、frame 或 zoom 以及对应表')
        k=tail[0]
        sheet=Path(tail[1]).resolve()
        if not sheet.is_relative_to(manifest.parent):raise ValueError('仅可送审本项目目录内的图证')
        record=getdoc(sheet)
        if record.get('review_mode')in ('quick','classic-local-1') or str(record.get('schema','')).startswith('cos-classic-'):
            raise ValueError('原版记录不可提交给新版')
        if k=='detail':same_detail(cfg,sheet)
        if k=='zoom'and record.get('minimum',9)<cfg.get('target',9):raise ValueError('原寸复核目标偏低')
        if k=='frame'and record.get('context',{}).get('user_floor',9)<cfg.get('target',9):
            raise ValueError('请将整图 context.user_floor 提高到项目目标')
        return run(mode,'auto_blind.py',['run',*tail])
    if op=='tiles':
        if not tail or any(v.split('=')[0]in ('--task','--grid','--grid-from','--detail')for v in tail):
            raise ValueError('tiles 需要新输出目录与 --scene，布局直接读取清单')
        return run(mode,'gpu_render.py',['render',*tail,'--task','tiles','--grid-from',manifest])
    if op=='detail':
        if not tail:raise ValueError('请提供本轮局部实渲目录和 --scene')
        same_detail(cfg,tail[0])
        return run(mode,'detail_gate.py',['check',*tail])
    if op=='render':
        parser=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
        parser.add_argument('--detail',type=Path,required=True)
        a,_=parser.parse_known_args(tail)
        same_detail(cfg,a.detail)
        return run(mode,'gpu_render.py',['render',*tail])
    if op=='frame':
        if not tail:raise ValueError('请提供整图评分表')
        if any(v.split('=')[0]=='--delivery'for v in tail):raise ValueError('已指定项目清单')
        record=getdoc(tail[0])
        if mode=='quick' and ('blind_ticket'in record or 'blind_receipt'in record):raise ValueError('请单独记录原版自评')
        if mode=='strict' and record.get('review_mode')=='classic-local-1':raise ValueError('不能把原版自评当成新版成绩')
        if record.get('context',{}).get('user_floor',9)<cfg.get('target',9):raise ValueError('整图目标偏低')
        return run(mode,'review.py',tail+([]if '--sheet-only'in tail else ['--delivery',manifest]))
    if op=='dual':return run(mode,'verify_dual.py',tail)
    raise ValueError('未知操作 '+op)

if __name__=='__main__':
    try:raise SystemExit(main(sys.argv[1:]))
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError)as e:
        print('REVIEW_MODE_ERROR',str(e),file=sys.stderr);raise SystemExit(2)

