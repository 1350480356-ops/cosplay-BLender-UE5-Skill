"""Fixed two-by-two layout for native region and final crop evidence."""
import re
DEFAULT=(2,2)
CELL_PATTERN=r"[AB][12]"

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def shape(value=None):
    if value is None:
        return DEFAULT
    if isinstance(value,dict) and set(value)=={'columns','rows'}:
        value=(value['columns'],value['rows'])
    if isinstance(value,(tuple,list)):
        valid=tuple(value)==DEFAULT and all(type(x)is int for x in value)
    else:
        valid=type(value) in (int,str) and re.fullmatch(r'4|2\s*[xX×]\s*2',str(value).strip())
    check(valid,'经典版只接受四格 2×2。已有其他布局的项目请另建版本。')
    return DEFAULT

def selection(value=None):
    """Other installed skills may use COS_REVIEW_GRID. This edition always starts with four."""
    return shape(value)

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
    check(meta.get('schema') == 'tile-run-2' and meta.get('kind') == 'regions'
          and isinstance(meta.get('grid'), dict), '未记录本次实渲的分区设置')
    return shape(meta['grid'])

def label(layout):
    cols, rows = shape(layout)
    return f'{cols}×{rows}'

def directory(layout):
    cols, rows = shape(layout)
    return '全图'+str(cols*rows)+'区'
