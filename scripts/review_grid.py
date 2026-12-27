"""One row-major layout for native camera tiles, proof checking and final crops.
External notation is COLUMNS x ROWS, or a total count. Never infer a smaller
layout from a damaged set of images. Legacy captures have exactly 4 x 4 cells.
"""
import math
import os
import re

DEFAULT = (2, 2)
LEGACY = (4, 4)
# V and W begin the existing frame-group and witness namespaces.
MAX_ROWS = ord('U') - ord('A') + 1
MAX_CELLS = 256
CELL_PATTERN = r'[A-U][1-9][0-9]{0,2}'

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def shape(value=None):
    if value is None:
        return DEFAULT
    if isinstance(value, dict):
        check(set(value) == {'columns', 'rows'}, '分区必须同时给出 columns 和 rows')
        cols, rows = value['columns'], value['rows']
    elif type(value) in (list, tuple) and len(value) == 2:
        cols, rows = value
    elif type(value) in (str, int):
        spec = str(value).strip()
        parts = re.fullmatch(r'([1-9][0-9]{0,2})(?:\s*[xX×]\s*([1-9][0-9]{0,2}))?', spec)
        check(parts, '请以总格数或列数×行数指定分区，如 4、16 或 3x2')
        cols = int(parts[1])
        if parts[2]:
            rows = int(parts[2])
        else:
            rows = math.isqrt(cols)
            while cols % rows:
                rows -= 1
            cols //= rows
    else:
        raise ValueError('请使用总格数或列数×行数')
    check(type(cols) is int and type(rows) is int and cols > 0 and 1 <= rows <= MAX_ROWS and
          2 <= rows * cols <= MAX_CELLS, '需要 2–256 个独立区域，行数 1–21（A 至 U）')
    return cols, rows

def selection(value=None):
    """Resolve preferences only at setup time. Archived proof never reads the environment."""
    return shape(value if value is not None else os.environ.get('COS_REVIEW_GRID'))

def spec(layout):
    cols, rows = shape(layout)
    return dict(columns=cols, rows=rows)

def ids(layout=None):
    cols, rows = shape(layout)
    return tuple(chr(65+j)+str(1+i) for j in range(rows) for i in range(cols))

def cells(w, h, pad=0, layout=None):
    cols, rows = shape(layout)
    check(type(w) is int and type(h) is int and w >= max(cols, 4) and h >= max(rows, 4),
          '画面尺寸不足以生成所选分区')
    check(type(pad) is int and 0 <= pad <= min(w, h)//4, '无效分区边距')
    out = []
    for n, code in enumerate(ids(layout)):
        j, i = divmod(n, cols)
        l, t, r, b = i*w//cols, j*h//rows, (i+1)*w//cols, (j+1)*h//rows
        rect = [max(0,l-pad), max(0,t-pad), min(w,r+pad), min(h,b+pad)]
        check(rect != [0,0,w,h], '分区边距过大，请减小 padding')
        out.append(dict(id=code, core=[l,t,r,b], rect=rect))
    return out

def captured(meta):
    if meta.get('schema') == 'tile-run-1':
        check(meta.get('kind') == 'grid4' and 'grid' not in meta, '旧版实渲只接受原始 4×4 布局')
        return LEGACY
    check(meta.get('schema') == 'tile-run-2' and meta.get('kind') == 'regions'
          and isinstance(meta.get('grid'), dict), '未记录本次实渲的分区设置')
    return shape(meta['grid'])

def label(layout):
    cols, rows = shape(layout)
    return f'{cols}×{rows}'

def directory(layout):
    cols, rows = shape(layout)
    return '全图'+str(cols*rows)+'区'

def layout_info(layout, size, pad=0):
    cells(*size, pad, layout)
    return dict(grid=spec(layout), size=list(size), padding=pad)

def packet_shape(packet):
    if 'layout' not in packet:
        return LEGACY
    meta = packet['layout']
    check(isinstance(meta,dict) and set(meta)=={'grid','size','padding'} and
          isinstance(meta['grid'],dict) and type(meta['size']) is list and len(meta['size'])==2 and
          all(type(a) is int and 0 < a <= 1000000 for a in meta['size']), '匿名分区布局无效')
    layout = shape(meta['grid'])
    check(packet.get('stage') in ('detail','zoom') and
          (packet['stage']=='detail' or meta['padding']==0), '布局不符合判读阶段')
    cells(*meta['size'],meta['padding'],layout)
    return layout

def check_packet(packet):
    """Validate ordered full coverage, grouped zoom roles and image geometry before judging."""
    stage = packet['stage']
    if stage == 'frame':
        check('layout' not in packet, '整图审片不得附加分区')
        return ()
    check(stage in ('detail','zoom'), '未知分区阶段')
    layout = packet_shape(packet)
    keys = ids(layout)
    n = len(keys)
    subjects = packet['subjects']
    codes = [s['id'] for s in subjects]
    images = packet['images']
    if stage == 'detail':
        check(len(codes) > n and codes[:n] == list(keys) and
              codes[n:] == ['O%06d'%(i+1) for i in range(len(codes)-n)], '分区或物件编号不完整')
        check({k for k in images if re.fullmatch(CELL_PATTERN,k)} == set(keys), '相机分区图证不齐')
        prefixes = ['']
    else:
        count, extra = divmod(len(codes),n)
        check(not extra and 1 <= count <= 3, '原寸复查分组不完整')
        prefixes = ['V'+str(i+1)+'-' for i in range(count)]
        check(codes == [prefix+k for prefix in prefixes for k in keys], '原寸分区顺序或分组不完整')
        check({k for k in images if k.startswith('V')} == set(codes)|{a[:-1] for a in prefixes},
              '原寸主图或分区图证不齐')
    if 'layout' in packet:
        info = packet['layout']
        parts = cells(*info['size'], info['padding'], layout)
        for i,prefix in enumerate(prefixes):
            if prefix:
                check(images[prefix[:-1]]['size']==info['size'], '原寸主图尺寸与分区不一致')
            for j,tile in enumerate(parts):
                rect = tile['rect']
                code = prefix+tile['id']
                check(subjects[i*n+j].get('rect') == rect and
                      images[code]['size']==[rect[2]-rect[0],rect[3]-rect[1]], '分区坐标或像素错误 '+code)
    return keys
