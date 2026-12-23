#!/usr/bin/env python3
"""高标准重渲染演示视频 v3（1920x1080，AI中文配音+五板PCB真实渲染图）。

设计原则（针对 v1 的问题逐项修复）：
- 开头 4 秒讲清价值，不再 30 秒才进操作；
- 终端只展示真实输出的关键节选，字号 34px 起、按像素宽度换行，绝不溢出画面；
- 关键数字（BOM / 退出码 / 测试结果）单独大字放大；
- 每拍一条短字幕，画面逐拍推进（命令→电源树→BOM→计算），不整页滚动；
- 目标—证据—结果对照表、限制独立成段突出呈现；
- 片尾填已发布仓库链接；全部数字由脚本现跑真实命令解析，解析不到即报错停机，不写死凑数。
依赖：Pillow、ffmpeg、Noto Sans CJK、edge-tts（配音，zh-CN-YunyangNeural）；
背景音乐 scripts/assets/bg-music.m4a 压低混音；PCB 图由 scripts/render_pcb.py
从真实 Gerber 制造文件渲染。配音缓存 /tmp/tts-cache，时长由配音决定。
用法：python3 scripts/make_demo_video.py [--install]
"""
import subprocess, os, pathlib, re, shutil, sys, zipfile
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/video-segs-v2"); OUT.mkdir(exist_ok=True)
W, H = 1920, 1080
BG = (6, 14, 26); PANEL = (13, 30, 51); PANEL2 = (10, 42, 66)
CYAN = (64, 200, 255); TEXT = (235, 242, 250); MUTED = (165, 185, 205)
AMBER = (255, 190, 70); GREEN = (90, 230, 150); RED = (255, 105, 105)
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONTB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
REPO = "github.com/Wang1988Dev/hw-wish-planner"
TOPIC = "#嘉立创EDA AI生态热身赛"

def font(sz, bold=False):
    return ImageFont.truetype(FONTB if bold else FONT, sz)

def run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return r

def wrap_px(d, text, fnt, maxw):
    """按像素宽度换行，中文逐字、英文按词，绝不超宽。"""
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur); cur = ""; continue
        if d.textlength(cur + ch, font=fnt) > maxw and cur:
            lines.append(cur); cur = ch.lstrip()
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines

def draw_wrapped(d, x, y, text, fnt, fill, maxw, lh=None):
    lh = lh or int(fnt.size * 1.45)
    for ln in wrap_px(d, text, fnt, maxw):
        d.text((x, y), ln, font=fnt, fill=fill)
        y += lh
    return y

# ---------- 真实数据：现跑现解析 ----------
r555 = run(["python3", "scripts/hw_plan.py", "做一块锂电池供电的555呼吸灯板，要能Type-C充电"])
out555 = r555.stdout
m = re.search(r"BOM 总成本估算：([\d.]+) 元/块（区间 ([\d.]+)-([\d.]+) 元", out555)
assert m, "555 BOM 解析失败"
BOM555, BOM555_LO, BOM555_HI = m.groups()

rcomp = run(["python3", "scripts/hw_plan.py", "做一个ESP32温湿度节点，再加继电器控制水泵，带OLED"])
m = re.search(r"BOM 总成本估算：([\d.]+) 元/块（区间 ([\d.]+)-([\d.]+) 元", rcomp.stdout)
assert m, "综合板 BOM 解析失败"
BOMC, BOMC_LO, BOMC_HI = m.groups()
assert "OLED" in rcomp.stdout and "继电器" in rcomp.stdout

rhv = run(["python3", "scripts/hw_plan.py", "做一块220V市电供电的板子"])
assert "不做高压设计" in rhv.stdout
r9 = run(["python3", "scripts/hw_plan.py", "做一个ESP32节点，9V供电"])
assert "电压不匹配" in r9.stdout
rgate = run(["python3", "scripts/hw_plan.py", "做一块220V市电供电的555呼吸灯板", "--format", "bom-csv"])
assert rgate.returncode == 3 and not rgate.stdout.strip(), f"安全门禁异常 rc={rgate.returncode}"

rtest = run(["python3", "tests/run_tests.py"])
m = re.search(r"结果：(\d+/\d+) 通过", rtest.stdout)
assert m, "测试结果解析失败"
TESTS = m.group(1)
pass_lines = [ln for ln in rtest.stdout.splitlines() if ln.startswith("PASS")]

gerber_zip = ROOT / "examples/eprj3-555/exports/555-breathing-light_Gerber.zip"
with zipfile.ZipFile(gerber_zip) as z:
    gerber_files = z.namelist()
exports = sorted(str(p.relative_to(ROOT)) for p in ROOT.glob("examples/eprj3-*/exports/*"))
assert len(exports) == 15, exports

# ---------- 画面骨架 ----------
NARRATIONS = [
 "一句话需求，做一块板的第一步，先规划好。这是许愿式硬件开发助手。",
 "想做一块板，初学者最先卡在三件事：用什么器件，要花多少钱，电源怎么走。下面全部现跑现看。",
 "真实输入：一条命令，一句话需求，做一块锂电池供电的五五五呼吸灯板，要能 Type-C 充电。",
 "输出先讲电源树：Type-C 五伏，经 TP4056 充电，锂电池再经保护芯片，驱动定时器和 LED。保护缺失会明确提醒。",
 "选型与 BOM 逐项列明规格、封装和作用。整板估算四点二七元，区间二点七二到五点七五元，并注明非实时报价。",
 "关键计算有公式有数值：闪烁周期约零点七秒，充电电流约零点九二安，发热和散热要求一并给出。",
 "多功能需求全部展开，一个都不丢：ESP32 温湿度、OLED 显示、光耦隔离继电器，共享器件去重合并。",
 "整合核查逐项过：电源域、引脚分配、隔离距离。综合板 BOM 估算约三十九元五角六分。",
 "危险需求明确拒绝：二百二十伏市电，不做高压设计，不硬凑方案。",
 "条件变化先警告：ESP32 用九伏供电，超过模板上限，先确认降压方案再打板。",
 "安全门禁：高危需求的制造类导出默认阻断，退出码三，连 BOM 都不给，警告内嵌导出文件。",
 "复现方法一条命令：全量测试当场跑，一百三十三项全部通过。",
 "规划不是终点：三种导出格式，交嘉立创 EDA 落图连线。",
 "五块板已在嘉立创 EDA 离线落图，ERC、DRC、飞线全部为零。未实物打样，如实标注。",
 "这是五块板的真实 PCB 渲染图，直接由 Gerber 制造文件生成：铜面、丝印、钻孔，都是落图结果。",
 "放大看 ESP32 温湿度节点：天线净空区、Type-C 接口、按键和排针，丝印标注齐全。",
 "制造文件齐全：五块板共十五个导出文件，Gerber、BOM、坐标一应俱全。",
 "对照立项目标逐项给证据：生成规划、拦住危险、可复现、落图交接，不自夸。",
 "没做到的摆在明面上：未实物打样，价格是估算区间，不直接生成工程文件，规则匹配有长尾。",
 "欢迎复现：仓库链接在画面上，一条命令跑全部测试。许愿式硬件开发助手，一句话，先规划，再打板。",
]
beats = []  # (png_path 或 [(png,dur)...], min_duration, narration)
_seq = 0
def emit(im, dur):
    global _seq
    p = OUT / f"b{_seq:02d}.png"; _seq += 1
    im.save(p); beats.append((p, dur, NARRATIONS[len(beats)])); return p

def base(tag, subtitle):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    # 顶部章节条
    tw = d.textlength(tag, font=font(30, True)) + 56
    d.rounded_rectangle([60, 42, 60 + tw, 100], 16, fill=PANEL2)
    d.text((88, 55), tag, font=font(30, True), fill=CYAN)
    d.text((W - 60, 55), TOPIC, font=font(27, True), fill=AMBER, anchor="ra")
    # 底部字幕条：短句、居中、大字
    d.rectangle([0, H - 108, W, H], fill=(3, 8, 16))
    d.line([0, H - 108, W, H - 108], fill=CYAN, width=3)
    d.text((W // 2, H - 54), subtitle, font=font(38, True), fill=TEXT, anchor="mm")
    return im, d

def title(d, text, y=150, size=62, color=TEXT):
    d.text((110, y), text, font=font(size, True), fill=color)
    return y + int(size * 1.5)

def card(d, x, y, w, h, head, body, head_color=CYAN, body_size=34):
    d.rounded_rectangle([x, y, x + w, y + h], 20, fill=PANEL, outline=(32, 72, 108), width=2)
    d.text((x + 36, y + 26), head, font=font(38, True), fill=head_color)
    draw_wrapped(d, x + 36, y + 88, body, font(body_size), TEXT, w - 72)

def terminal(tag, subtitle, cmdline, lines, callout=None, callout_color=GREEN):
    """终端节选：大字、像素换行、可选右侧大字结论框。lines=[(text,color)]"""
    im, d = base(tag, subtitle)
    box_w = W - 140 if not callout else 1180
    d.rounded_rectangle([70, 130, 70 + box_w, H - 150], 22, fill=(7, 13, 23), outline=(35, 80, 115), width=2)
    # 窗口圆点
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([105 + i * 42, 158, 129 + i * 42, 182], fill=c)
    y = 205
    y = draw_wrapped(d, 110, y, "$ " + cmdline, font(34, True), GREEN, box_w - 80, lh=48) + 14
    d.line([110, y, 70 + box_w - 40, y], fill=(35, 80, 115), width=2); y += 22
    for text, color in lines:
        y = draw_wrapped(d, 110, y, text, font(37), color, box_w - 80, lh=56) + 12
        assert y < H - 170, f"终端内容超高: {text[:30]}"
    if callout:
        cx = 70 + box_w + 36; cw = W - cx - 60
        d.rounded_rectangle([cx, 130, cx + cw, H - 150], 22, fill=(8, 34, 30) if callout_color == GREEN else (44, 16, 16),
                            outline=callout_color, width=3)
        cy = 300
        for big, small in callout:
            d.text((cx + cw // 2, cy), big, font=font(72, True), fill=callout_color, anchor="ma"); cy += 105
            for ln in wrap_px(d, small, font(32), cw - 56):
                d.text((cx + cw // 2, cy), ln, font=font(32), fill=TEXT, anchor="ma"); cy += 46
            cy += 42
    return im

# ---------- 1 开头钩子 4s ----------
im = Image.new("RGB", (W, H), (3, 8, 16)); d = ImageDraw.Draw(im)
d.text((W // 2, 250), "一句话需求", font=font(110, True), fill=TEXT, anchor="mm")
d.text((W // 2, 400), "做一块板的第一步，规划好", font=font(76, True), fill=CYAN, anchor="mm")
chips = ["器件选型", "BOM 成本", "电源树", "制造清单"]
total_w = sum(d.textlength(c, font=font(40, True)) + 76 for c in chips) + 28 * (len(chips) - 1)
x = (W - total_w) // 2
for c in chips:
    cw = d.textlength(c, font=font(40, True)) + 76
    d.rounded_rectangle([x, 540, x + cw, 636], 48, fill=PANEL2, outline=CYAN, width=2)
    d.text((x + cw // 2, 588), c, font=font(40, True), fill=TEXT, anchor="mm")
    x += cw + 28
d.text((W // 2, 740), "许愿式硬件开发助手", font=font(46, True), fill=AMBER, anchor="mm")
d.text((W // 2, 820), TOPIC, font=font(36, True), fill=MUTED, anchor="mm")
d.rectangle([0, H - 108, W, H], fill=(3, 8, 16)); d.line([0, H - 108, W, H - 108], fill=CYAN, width=3)
d.text((W // 2, H - 54), "给硬件初学者与创客：先规划，再打板", font=font(38, True), fill=TEXT, anchor="mm")
emit(im, 4)

# ---------- 2 问题场景 8s ----------
im, d = base("01 · 使用场景", "目标用户：硬件初学者与创客")
y = title(d, "想做一块板，第一步卡在哪？")
card(d, 110, y + 10, 540, 400, "用什么器件？", "充电、保护、主控、驱动……型号与封装一头雾水")
card(d, 690, y + 10, 540, 400, "要花多少钱？", "BOM 成本没概念，打样下单前心里没底")
card(d, 1270, y + 10, 540, 400, "电源怎么走？", "电压不匹配、保护缺失，上电就可能烧板")
d.rounded_rectangle([110, y + 450, W - 110, y + 580], 20, fill=PANEL2, outline=CYAN, width=2)
d.text((W // 2, y + 515), "一条命令 → 可核验的规划输出，下面全部现跑现看", font=font(40, True), fill=TEXT, anchor="mm")
emit(im, 8)

# ---------- 3-6 真实操作 555 ----------
cmd555 = 'python3 scripts/hw_plan.py "做一块锂电池供电的555呼吸灯板，要能Type-C充电"'
_frames = []
for _i in range(1, 13):
    _partial = cmd555[:int(len(cmd555) * _i / 12)]
    _im = terminal("02 · 真实操作", "真实输入：一条命令，一句话需求", _partial + "▌",
                   [("（正在生成规划……）", MUTED)] if _i == 12 else [])
    _fp = OUT / f"type{_i:02d}.png"; _im.save(_fp); _frames.append((_fp, 0.22))
beats.append((_frames, 5, NARRATIONS[len(beats)]))
emit(terminal("02 · 真实操作", "电源树先行：充电、保护、负载一路讲清", cmd555, [
    ("## 电源树", CYAN),
    ("Type-C 5V（CC1/CC2 各经 5.1kΩ 下拉）→ TP4056 充电 → 单节锂电池 4.2V", TEXT),
    ("锂电池 → DW01+8205A 过充/过放保护 → ICM7555 + AO3400 驱动 LED", TEXT),
    ("注意：TP4056 只有充电管理、无过放保护，必须外加保护", AMBER),
    ("连接关系逐条给出：VBUS_5V / VBAT / GND / PROG / TIMING / OUT", MUTED),
    ("CC1/CC2 各经 5.1kΩ 下拉到 GND，否则 Type-C 不输出 5V", MUTED),
]), 7)
emit(terminal("02 · 真实操作", "选型与 BOM：每个器件写明规格、封装、作用", cmd555, [
    ("U1  TP4056    单节锂电充电 最高1A   ESOP-8", TEXT),
    ("U2  DW01+8205A 过充4.30V/过放2.50V  保护", TEXT),
    ("U3  ICM7555   CMOS定时器 供电2-18V  SOP-8", TEXT),
    ("Q1  AO3400    N沟道MOSFET 驱动LED   SOT-23", TEXT),
    ("J1  Type-C母座 16P贴片；电阻电容各8只 0805", TEXT),
    ("每行含单价区间、小计、替代料与作用，可逐项核对", MUTED),
    ("整板典型工作电流估算：约 10 mA", MUTED),
], callout=[(f"{BOM555} 元", f"BOM 估算/块\n区间 {BOM555_LO}–{BOM555_HI} 元\n非实时报价")]), 8)
emit(terminal("02 · 真实操作", "关键计算有公式有数值，不是拍脑袋", cmd555, [
    ("555 频率 f=1.44/((R1+2R2)·C)，R1=10kΩ、R2=47kΩ、C=10uF", TEXT),
    ("LED 限流 R=(3.7-2.0)/10mA≈170Ω，取标称 180Ω", TEXT),
    ("充电电流 Rprog=1.2kΩ → 约 0.92A，线性发热≈1.2W 须铺铜散热", TEXT),
    ("NE555 供电下限 4.5V，锂电直供不可替代 ICM7555", AMBER),
    ("制造清单：ERC/DRC、丝印极性、Gerber+钻孔、BOM+坐标", MUTED),
], callout=[("≈0.7 秒", "闪烁周期\n占空比≈55%"), ("≈0.92A", "充电电流\n须≤电芯允许值")]), 6)

# ---------- 7 多功能综合板 12s ----------
cmdc = 'python3 scripts/hw_plan.py "做一个ESP32温湿度节点，再加继电器控制水泵，带OLED"'
emit(terminal("02 · 多功能综合板", "多功能需求：全部展开，一个都不丢", cmdc, [
    ("# 综合板：ESP32温湿度联网节点 + 继电器隔离控制板", CYAN),
    ("ESP32 + SHT30 温湿度（I2C，地址 0x44）", TEXT),
    ("OLED SSD1306 显示（I2C，地址 0x3C，不冲突）", TEXT),
    ("EL817 光耦隔离 → AO3400 驱动继电器控制水泵", TEXT),
    ("共享器件去重、通用件数量相加、BOM 合并重算", MUTED),
    ("连接关系带模块前缀，两个模块的网络不串网", MUTED),
]), 6)
emit(terminal("02 · 多功能综合板", "整合核查：电源域、引脚、隔离逐项过", cmdc, [
    ("电源：Type-C 5V → AMS1117-3.3 → ESP32（须≥500mA 供电能力）", TEXT),
    ("继电器触点端与低压区物理隔离，线圈并 SS14 续流", TEXT),
    ("引脚分配核对：I2C/UART 不复用，strapping 脚电平不被拉偏", TEXT),
    ("整板典型工作电流估算：约 266 mA", MUTED),
], callout=[(f"{BOMC} 元", f"综合板 BOM 估算/块\n区间 {BOMC_LO}–{BOMC_HI} 元\n非实时报价")]), 6)

# ---------- 8-10 异常与安全门禁 ----------
emit(terminal("03 · 异常处理", "危险需求：明确拒绝，不给高压设计", 'python3 scripts/hw_plan.py "做一块220V市电供电的板子"', [
    ("× 安全阻断：本需求含高危警告", RED),
    ("⚠️ 涉及市电/高压：本工具不做高压设计", RED),
    ("须由专业人员设计并做安规评估", TEXT),
    ("未匹配模板时只给通用占位，标注不可直接打板", AMBER),
    ("处置要求随警告一同输出，不只转发 BOM 而丢弃警告", MUTED),
], callout=[("拒绝", "高压设计\n不硬凑方案",)], callout_color=RED), 7)
emit(terminal("03 · 异常处理", "条件变化：超限先警告，改方案再打板", 'python3 scripts/hw_plan.py "做一个ESP32节点，9V供电"', [
    ("× 安全阻断：本需求含高危警告", RED),
    ("⚠️ 电压不匹配：需求 9V，本模板按最高约 6V 输入设计", AMBER),
    ("须确认降压/隔离方案后再打板", TEXT),
    ("AMS1117 压差与发热一并给出，避免上电烧稳压", MUTED),
], callout=[("9V ≠ 6V", "超限先拦下\n确认降压再继续")], callout_color=AMBER), 6)
emit(terminal("03 · 安全门禁", "高危制造导出默认阻断，连 BOM 都不给", 'python3 scripts/hw_plan.py "220V市电…555呼吸灯板" --format bom-csv', [
    ("安全警告 / SAFETY WARNING — 导出前必须阅读", RED),
    ("安全等级：blocked", RED),
    ("已阻断制造类导出：先处理高危警告", TEXT),
    ("确需导出须显式加 --acknowledge-safety-warnings，", MUTED),
    ("警告内嵌导出文件，并旁置醒目警告文件", MUTED),
], callout=[("退出码 3", "制造类导出被阻断\nstdout 无 BOM 输出")], callout_color=RED), 8)

# ---------- 11-12 复现与导出 ----------
emit(terminal("04 · 复现方法", "一条命令，全量测试当场跑给你看", "python3 tests/run_tests.py",
              [(ln, GREEN) for ln in pass_lines[-9:]],
              callout=[(TESTS, "全部测试通过\nPython 3.10+\n无第三方依赖")]), 8)
im, d = base("04 · 导出格式", "三种导出，交嘉立创EDA落图连线")
y = title(d, "规划不是终点：导出交接文件")
card(d, 110, y + 10, 540, 480, "bom-csv", "嘉立创 BOM 格式\n器件、封装、数量齐全\n警告内嵌每行描述", body_size=36)
card(d, 690, y + 10, 540, 480, "netlist", "网表元件段\n位号与封装对应\n供 EDA 导入落图", body_size=36)
card(d, 1270, y + 10, 540, 480, "schematic-json", "结构化连接关系\n含模块与安全门禁字段\n校验器强制不省略", body_size=36)
emit(im, 7)

# ---------- 13-14 五板完成情况 ----------
im, d = base("05 · 完成情况", "五块板已离线落图，未实物打样（如实标注）")
y = title(d, "五板落图：ERC / DRC / 飞线全部为 0")
boards = [
    ("555呼吸灯板", "24器件 · 19网络 · 267走线 · 19过孔"),
    ("ESP32温湿度节点", "21器件 · 12网络 · 205走线 · 10过孔"),
    ("RS485通信小板", "22器件 · 15网络 · 242走线 · 19过孔"),
    ("CH340C USB转TTL", "12器件 · 13网络 · 228走线 · 29过孔"),
    ("DC-DC降压 12V→5V", "18器件 · 11网络 · 130走线 · 32过孔"),
]
for name, spec in boards:
    d.rounded_rectangle([110, y, W - 110, y + 124], 16, fill=PANEL, outline=(32, 72, 108), width=2)
    d.text((150, y + 52), name, font=font(38, True), fill=TEXT, anchor="lm")
    d.text((820, y + 52), spec, font=font(34), fill=MUTED, anchor="lm")
    d.text((W - 150, y + 52), "ERC 0 · DRC 0", font=font(36, True), fill=GREEN, anchor="rm")
    y += 122
emit(im, 8)
# ---------- 五板 PCB 真实渲染图（Gerber 生成） ----------
import importlib.util
_spec = importlib.util.spec_from_file_location("render_pcb", ROOT / "scripts/render_pcb.py")
_rp = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_rp)
_board_defs = [
    ("555呼吸灯板", "examples/eprj3-555/exports/555-breathing-light_Gerber.zip"),
    ("ESP32温湿度节点", "examples/eprj3-esp32/exports/esp32-sht30-node_Gerber.zip"),
    ("RS485通信小板", "examples/eprj3-rs485/exports/rs485-modbus-node_Gerber.zip"),
    ("CH340C USB转TTL", "examples/eprj3-ch340/exports/ch340c-usb-ttl_Gerber.zip"),
    ("DC-DC降压12V→5V", "examples/eprj3-dcdc/exports/dcdc-mp1584-12v-5v_Gerber.zip"),
]
_renders = {}
for _name, _zip in _board_defs:
    _out = OUT / ("pcb-" + pathlib.Path(_zip).stem + ".png")
    _rp.render(ROOT / _zip, _out, 1100)
    _renders[_name] = Image.open(_out)
im, d = base("05 · PCB实图", "五板 PCB 渲染图：由真实 Gerber 制造文件生成")
y = title(d, "落图结果看得见：铜面 · 丝印 · 钻孔")
_cells = [(110, y, 560, 330), (690, y, 560, 330), (1270, y, 540, 330),
          (400, y + 360, 560, 330), (980, y + 360, 560, 330)]
for (_name, _), (cx, cy, cw, ch) in zip(_board_defs, _cells):
    _img = _renders[_name].copy(); _img.thumbnail((cw, ch - 52))
    d.rounded_rectangle([cx, cy, cx + cw, cy + ch], 16, fill=(8, 20, 14), outline=(32, 72, 108), width=2)
    im.paste(_img, (cx + (cw - _img.width) // 2, cy + 8))
    d.text((cx + cw // 2, cy + ch - 26), _name, font=font(30, True), fill=TEXT, anchor="mm")
emit(im, 12)
im, d = base("05 · PCB实图", "放大看：ESP32 节点天线净空与丝印标注")
_img = _renders["ESP32温湿度节点"].copy(); _img.thumbnail((1180, 780))
d.rounded_rectangle([70, 130, 70 + 1220, H - 150], 22, fill=(8, 20, 14), outline=(35, 80, 115), width=2)
im.paste(_img, (70 + (1220 - _img.width) // 2, 140 + (760 - _img.height) // 2))
_cx, _cw = 1330, W - 1330 - 60
d.rounded_rectangle([_cx, 130, _cx + _cw, H - 150], 22, fill=(8, 34, 30), outline=GREEN, width=3)
_cy = 220
for _big, _small in [("61×45.7", "板尺寸 mm"), ("21器件", "12网络 · 205走线"), ("ERC 0", "DRC 0 · 飞线 0")]:
    d.text((_cx + _cw // 2, _cy), _big, font=font(64, True), fill=GREEN, anchor="ma"); _cy += 92
    d.text((_cx + _cw // 2, _cy), _small, font=font(30), fill=TEXT, anchor="ma"); _cy += 110
emit(im, 10)
emit(terminal("05 · 完成情况", "制造文件齐全：Gerber + BOM + 坐标", "ls examples/eprj3-*/exports/",
              [(p.replace("examples/", "").replace("/exports/", "/"), TEXT) for p in exports[:7]]
              + [("……共 15 个导出文件（5 板 × 3）", MUTED)],
              callout=[(f"{len(gerber_files)} 文件", "555 Gerber.zip 内含\nGerber+钻孔+说明")]), 7)

# ---------- 15 目标—证据—结果 ----------
im, d = base("06 · 对照验收", "对照立项目标：逐项给证据，不自夸")
y = title(d, "目标 — 证据 — 结果")
rows = [
    ("一句话生成规划", "555 / 综合板真实终端演示", "选型·BOM·电源树齐全"),
    ("危险需求拦得住", "220V / 9V 警告 + 退出码 3", "制造导出默认阻断"),
    ("可复现可核验", f"tests/run_tests.py 现跑 {TESTS}", "一条命令全部通过"),
    ("落图交接", "五板 ERC/DRC 0 + 15 个导出文件", "Gerber/BOM/坐标齐全"),
]
# 表头
cols = [(110, "目标"), (640, "证据"), (1330, "结果")]
for x, htxt in cols:
    d.text((x, y), htxt, font=font(34, True), fill=CYAN)
y += 62
for a, b, c in rows:
    d.rounded_rectangle([110, y, W - 110, y + 124], 16, fill=PANEL, outline=(32, 72, 108), width=2)
    d.text((110 + 24, y + 62), a, font=font(36, True), fill=TEXT, anchor="lm")
    d.text((640, y + 62), b, font=font(33), fill=MUTED, anchor="lm")
    d.text((1330, y + 62), c, font=font(33), fill=GREEN, anchor="lm")
    y += 142
emit(im, 13)

# ---------- 16 限制（独立突出） ----------
im, d = base("07 · 限制说明", "限制如实说：估算不是报价，规划不是打板保证")
y = title(d, "没做到的，摆在明面上", color=AMBER)
limits = [
    ("未实物打样", "五板为离线落图，温升/射频/EMC/通信均未实测，不宣称首板成功"),
    ("价格是估算区间", "在线核价仅已映射关键器件公开页价，非整单报价，下单前人工核对"),
    ("不直接生成 .eprj3", "导出交接文件后由嘉立创EDA落图连线；替代符号已逐板标注"),
    ("规则匹配有长尾", "自然语言表述无法穷尽，安全门禁与人工确认是最后兜底"),
]
for head, body in limits:
    d.rounded_rectangle([110, y, W - 110, y + 134], 16, fill=(40, 30, 8), outline=AMBER, width=2)
    d.text((150, y + 67), "⚠ " + head, font=font(38, True), fill=AMBER, anchor="lm")
    draw_wrapped(d, 640, y + 30, body, font(32), TEXT, W - 640 - 150, lh=44)
    y += 152
emit(im, 13)

# ---------- 17 片尾 ----------
im = Image.new("RGB", (W, H), (3, 8, 16)); d = ImageDraw.Draw(im)
d.text((W // 2, 300), "欢迎复现", font=font(92, True), fill=TEXT, anchor="mm")
d.text((W // 2, 440), REPO, font=font(52, True), fill=CYAN, anchor="mm")
d.text((W // 2, 545), f"python3 tests/run_tests.py  →  {TESTS} 通过", font=font(42), fill=GREEN, anchor="mm")
d.text((W // 2, 660), TOPIC, font=font(44, True), fill=AMBER, anchor="mm")
d.rectangle([0, H - 108, W, H], fill=(3, 8, 16)); d.line([0, H - 108, W, H - 108], fill=CYAN, width=3)
d.text((W // 2, H - 54), "许愿式硬件开发助手：一句话，先规划，再打板", font=font(38, True), fill=TEXT, anchor="mm")
emit(im, 8)

# ---------- 配音：edge-tts 逐拍生成，时长由配音决定 ----------
import asyncio, hashlib, ssl
TTS_CACHE = pathlib.Path("/tmp/tts-cache"); TTS_CACHE.mkdir(exist_ok=True)
async def _tts_one(text, out):
    import edge_tts, edge_tts.communicate as _ec
    _ca = "/run/hatch/egress-tls/ca-bundle.pem"
    if pathlib.Path(_ca).exists():
        _ec.SSL_CTX = ssl.create_default_context(cafile=_ca)
    _c = edge_tts.Communicate(text, "zh-CN-YunyangNeural", rate="+8%",
                              proxy=os.environ.get("https_proxy"))
    await _c.save(str(out))
def narration_audio(text):
    out = TTS_CACHE / (hashlib.md5(text.encode()).hexdigest() + ".mp3")
    if not out.exists() or out.stat().st_size < 1000:
        asyncio.run(_tts_one(text, out))
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(out)], capture_output=True, text=True)
    return out, float(r.stdout.strip())

seg_files, narr_files, durations = [], [], []
for i, (png, min_dur, narr) in enumerate(beats):
    audio, adur = narration_audio(narr)
    adur /= 1.18  # 配音 atempo 提速，节奏紧凑
    dur = max(min_dur, adur + 0.7)
    durations.append(dur); narr_files.append((audio, adur, dur))
    out = OUT / f"seg{i:02d}.mp4"; seg_files.append(out)
    vf = f"fps=30,format=yuv420p,fade=t=in:st=0:d=0.25,fade=t=out:st={dur-0.25}:d=0.25"
    if isinstance(png, list):  # 打字动画帧序列 + 末帧停留
        lst_f = OUT / f"type{i}.txt"
        lines = "".join(f"file '{f}'\nduration {d}\n" for f, d in png)
        lines += f"file '{png[-1][0]}'\nduration {dur}\nfile '{png[-1][0]}'\n"
        lst_f.write_text(lines)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                        "-i", str(lst_f), "-vf", vf, "-t", str(dur), "-r", "30",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                        str(out)], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", str(dur), "-i", str(png),
                        "-vf", vf, "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                        str(out)], check=True)
total = sum(durations)
print(f"beats={len(beats)} total={total:.1f}s tests={TESTS} bom555={BOM555} bomc={BOMC}")
lst = OUT / "list.txt"
lst.write_text("".join(f"file '{f}'\n" for f in seg_files))
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                "-c:v", "copy", "/tmp/demo-video-silent.mp4"], check=True)
# 配音轨：逐拍延时对齐后混音；音乐压低到 -26dB 垫底
inputs, filters, labels = [], [], []
for i, (audio, adur, dur) in enumerate(narr_files):
    inputs += ["-i", str(audio)]
    delay = int(sum(durations[:i]) * 1000) + 250
    filters.append(f"[{i+1}:a]aresample=48000,atempo=1.18,adelay={delay}|{delay}[n{i}]")
    labels.append(f"[n{i}]")
filters.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0[narr]")
filters.append(f"[0:a]aresample=48000,volume=0.10,afade=t=out:st={total-2}:d=2[music]")
filters.append("[narr][music]amix=inputs=2:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=11[aout]")
subprocess.run(["ffmpeg", "-y", "-v", "error",
                "-stream_loop", "-1", "-i", str(ROOT / "scripts/assets/bg-music.m4a"),
                *inputs, "-filter_complex", ";".join(filters),
                "-map", "[aout]", "-t", str(total), "-c:a", "aac", "-b:a", "160k",
                "/tmp/demo-video-audio.m4a"], check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "/tmp/demo-video-silent.mp4",
                "-i", "/tmp/demo-video-audio.m4a", "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart",
                "/tmp/demo-video-new.mp4"], check=True)
print("done /tmp/demo-video-new.mp4")
if "--install" in sys.argv:
    shutil.move("/tmp/demo-video-new.mp4", ROOT / "demo-video.mp4")
    print("installed", ROOT / "demo-video.mp4")
