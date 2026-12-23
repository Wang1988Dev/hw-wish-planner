#!/usr/bin/env python3
"""从真实 Gerber 制造文件渲染 PCB 顶面图（演示视频用，图源可核验）。

解析 EasyEDA Pro 导出的 Gerber（RS-274X）：板框 GKO 定界，顶层铜 GTL
金色、顶层丝印 GTO 白色、钻孔 DRL 黑色，底色深绿阻焊。支持光圈
C/R/O、直线/圆弧（G01/G02/G03）、区域填充（G36/G37）、闪光 D03。
不造假：画的每一笔都来自 examples/eprj3-*/exports/*_Gerber.zip。
用法：python3 scripts/render_pcb.py <Gerber.zip> <out.png> [宽度px]
依赖：Pillow。
"""
import math, re, sys, zipfile
from PIL import Image, ImageDraw

def parse_gerber(text):
    """返回 (apertures, ops)。ops: ('line',ap,p1,p2) ('arc',ap,p1,p2,center,cw)
    ('flash',ap,p) ('region',[pts])，坐标单位 mm。"""
    apertures, ops = {}, []
    dec = 5  # FS 小数位，逐文件解析（4.5 或 4.6 都有）
    m = re.search(r'%FSLAX\d(\d)Y\d\d\*%', text)
    if m:
        dec = int(m.group(1))
    div = 10 ** dec
    # 扩展命令 %...%
    body = []
    for chunk in re.split(r'(%[^%]*%)', text):
        if chunk.startswith('%'):
            inner = chunk.strip('%').strip()
            m = re.match(r'ADD(\d+)([A-Za-z][\w.]*)(?:,(.*))?$', inner.rstrip('*'))
            if m:
                params = [float(x) for x in m.group(3).split('X')] if m.group(3) else []
                apertures[int(m.group(1))] = (m.group(2), params)
        else:
            body.append(chunk)
    cur_ap, cur, region, mode = None, (0.0, 0.0), None, 1
    for block in ''.join(body).split('*'):
        block = block.strip()
        if not block or block.startswith('G04') or block in ('M02', 'G75', 'G74'):
            continue
        if block == 'G36':
            region = []; continue
        if block == 'G37':
            if region:
                ops.append(('region', region))
            region = None; continue
        m = re.match(r'(?:G54)?D(\d+)$', block)
        if m and int(m.group(1)) >= 10:
            cur_ap = int(m.group(1)); continue
        m = re.match(r'(?:G0?([123]))?(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+))?(?:J(-?\d+))?(?:D0?([123]))?$', block)
        if not m:
            continue
        g, xs, ys, is_, js, d = m.groups()
        if g:
            mode = int(g)
        x = int(xs) / div if xs else cur[0]
        y = int(ys) / div if ys else cur[1]
        nxt = (x, y)
        d = int(d) if d else 1
        if region is not None:
            if d == 2 or not region:
                region.append(nxt)
            else:
                region.append(nxt)
            cur = nxt; continue
        if d == 2:
            cur = nxt
        elif d == 3:
            ops.append(('flash', cur_ap, nxt)); cur = nxt
        else:
            if mode == 1:
                ops.append(('line', cur_ap, cur, nxt))
            else:
                center = (cur[0] + (int(is_) / div if is_ else 0),
                          cur[1] + (int(js) / div if js else 0))
                ops.append(('arc', cur_ap, cur, nxt, center, mode == 2))
            cur = nxt
    return apertures, ops

def parse_drill(text):
    tools, holes, cur = {}, [], None
    for ln in text.splitlines():
        ln = ln.strip()
        m = re.match(r'T(\d+)C([\d.]+)', ln)
        if m:
            tools[int(m.group(1))] = float(m.group(2)); continue
        m = re.match(r'T(\d+)$', ln)
        if m:
            cur = int(m.group(1)); continue
        m = re.match(r'X(-?[\d.]+)Y(-?[\d.]+)', ln)
        if m and cur in tools:
            holes.append((float(m.group(1)), float(m.group(2)), tools[cur]))
    return holes

def bounds(ops_list):
    xs, ys = [], []
    for ops in ops_list:
        for op in ops:
            pts = op[1] if op[0] == 'region' else [p for p in op[2:] if isinstance(p, tuple)]
            for x, y in pts:
                xs.append(x); ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)

def render(zip_path, out_path, width=1400):
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        def read(suffix):
            n = [n for n in names if n.endswith(suffix)]
            return z.read(n[0]).decode('utf-8', 'replace') if n else ''
        outline = parse_gerber(read('BoardOutlineLayer.GKO'))
        copper = parse_gerber(read('Gerber_TopLayer.GTL'))
        silk = parse_gerber(read('Gerber_TopSilkscreenLayer.GTO'))
        holes = []
        for n in names:
            if n.endswith('.DRL'):
                holes += parse_drill(z.read(n).decode('utf-8', 'replace'))
    x0, y0, x1, y1 = bounds([outline[1]])
    pad = 1.2
    scale = width / (x1 - x0 + 2 * pad)
    height = int((y1 - y0 + 2 * pad) * scale)
    SS = 2  # 超采样抗锯齿
    im = Image.new('RGB', (width * SS, height * SS), (10, 26, 18))
    d = ImageDraw.Draw(im)
    def P(p):
        return ((p[0] - x0 + pad) * scale * SS, (y1 - p[1] + pad) * scale * SS)
    def W(mm):
        return max(1, int(mm * scale * SS))
    # 板体：板框区域填充深绿
    for op in outline[1]:
        if op[0] == 'region':
            d.polygon([P(p) for p in op[1]], fill=(13, 74, 44))
    def draw_ops(apertures, ops, color):
        for op in ops:
            if op[0] == 'region':
                d.polygon([P(p) for p in op[1]], fill=color)
            elif op[0] == 'line':
                _, ap, p1, p2 = op
                w = apertures.get(ap, ('C', [0.15]))[1][0]
                d.line([P(p1), P(p2)], fill=color, width=W(w))
                r = W(w) / 2
                for p in (p1, p2):
                    cx, cy = P(p); d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
            elif op[0] == 'arc':
                _, ap, p1, p2, c, cw = op
                w = apertures.get(ap, ('C', [0.15]))[1][0]
                r = math.hypot(p1[0] - c[0], p1[1] - c[1])
                a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
                a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
                if cw:
                    while a2 >= a1: a2 -= 2 * math.pi
                else:
                    while a2 <= a1: a2 += 2 * math.pi
                steps = max(8, int(abs(a2 - a1) * r * scale / 2))
                pts = [P((c[0] + r * math.cos(a1 + (a2 - a1) * i / steps),
                          c[1] + r * math.sin(a1 + (a2 - a1) * i / steps))) for i in range(steps + 1)]
                d.line(pts, fill=color, width=W(w), joint='curve')
            elif op[0] == 'flash':
                _, ap, p = op
                shape, params = apertures.get(ap, ('C', [0.5]))
                cx, cy = P(p)
                if shape == 'C':
                    r = W(params[0]) / 2
                    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
                elif shape in ('R', 'O') and len(params) >= 2:
                    hw, hh = W(params[0]) / 2, W(params[1]) / 2
                    if shape == 'R':
                        d.rectangle([cx - hw, cy - hh, cx + hw, cy + hh], fill=color)
                    else:
                        d.rounded_rectangle([cx - hw, cy - hh, cx + hw, cy + hh],
                                            radius=min(hw, hh), fill=color)
    draw_ops(copper[0], copper[1], (212, 160, 60))       # 沉金铜面
    draw_ops(silk[0], silk[1], (240, 244, 240))          # 白色丝印
    for op in outline[1]:                                 # 板框描边
        if op[0] == 'line':
            d.line([P(op[2]), P(op[3])], fill=(120, 200, 150), width=W(0.12))
    for x, y, dia in holes:                               # 钻孔
        cx, cy = P((x, y)); r = W(dia) / 2
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(5, 8, 6))
    im = im.resize((width, height), Image.LANCZOS)
    im.save(out_path)
    return im.size, (round(x1 - x0, 1), round(y1 - y0, 1))

if __name__ == '__main__':
    size, mm = render(sys.argv[1], sys.argv[2],
                      int(sys.argv[3]) if len(sys.argv) > 3 else 1400)
    print(f'{sys.argv[2]} {size[0]}x{size[1]} board {mm[0]}x{mm[1]}mm')
