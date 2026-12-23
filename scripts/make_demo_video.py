#!/usr/bin/env python3
"""重渲染演示视频：真实终端输出（现行测试数自动读取）+ 完成情况/限制卡。
依赖：Pillow、ffmpeg、Noto Sans CJK 字体；音频复用现有 demo-video.mp4 音轨。
用法：python3 scripts/make_demo_video.py [--install]  # --install 覆盖 demo-video.mp4
"""
import subprocess, textwrap, os, pathlib, re, shutil, sys
from PIL import Image, ImageDraw, ImageFont
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path("/tmp/video-segs"); OUT.mkdir(exist_ok=True)
W,H = 1920,1080
BG=(7,17,31); PANEL=(13,30,51); CYAN=(64,200,255); TEXT=(232,240,248); MUTED=(160,180,200); AMBER=(255,190,70); GREEN=(90,230,150); RED=(255,110,110)
FONT="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONTB="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
def font(sz,bold=False): return ImageFont.truetype(FONTB if bold else FONT, sz)
def run(cmd):
    r=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True)
    return (r.stdout+r.stderr).strip()
def base(tag, subtitle):
    im=Image.new("RGB",(W,H),BG); d=ImageDraw.Draw(im)
    d.rounded_rectangle([60,45,430,100],18,fill=(10,60,90))
    d.text((85,58),tag,font=font(30,True),fill=CYAN)
    d.text((W-560,58),"#嘉立创EDA AI生态热身赛",font=font(28,True),fill=AMBER)
    d.rectangle([0,H-95,W,H],fill=(4,10,20))
    d.line([0,H-95,W,H-95],fill=CYAN,width=3)
    d.text((70,H-68),subtitle,font=font(32),fill=TEXT)
    return im,d
def save(im,name): p=OUT/name; im.save(p); return p
def slide(tag,subtitle,title,items,name,title_color=TEXT):
    im,d=base(tag,subtitle)
    d.text((110,170),title,font=font(64,True),fill=title_color)
    y=300
    for it in items:
        d.rounded_rectangle([110,y,W-110,y+105],20,fill=PANEL,outline=(30,70,105),width=2)
        lines=textwrap.wrap(it,width=52)
        for i,ln in enumerate(lines[:2]):
            d.text((160,y+18+i*40),ln,font=font(34),fill=TEXT)
        y+=130
    return save(im,name)
def terminal(tag,subtitle,cmdline,output,name):
    # tall image for scrolling crop
    lines=[]
    for raw in output.splitlines():
        # wrap by display width approx
        if len(raw)<=105: lines.append(raw)
        else:
            lines += textwrap.wrap(raw,width=105,subsequent_indent="  ") or [""]
    lh=34; top=210; height=max(H, top+len(lines)*lh+140)
    im=Image.new("RGB",(W,height),BG); d=ImageDraw.Draw(im)
    d.rounded_rectangle([60,45,520,100],18,fill=(10,60,90))
    d.text((85,58),tag,font=font(30,True),fill=CYAN)
    d.text((W-560,58),"#嘉立创EDA AI生态热身赛",font=font(28,True),fill=AMBER)
    d.rounded_rectangle([70,125,W-70,height-120],22,fill=(8,14,24),outline=(35,80,115),width=2)
    d.text((110,145),"$ "+cmdline,font=font(30,True),fill=GREEN)
    y=top
    for ln in lines:
        color=TEXT
        if ln.startswith("PASS") or "通过" in ln: color=GREEN
        if "警告" in ln or "阻断" in ln or "SAFETY" in ln or ln.startswith("!"): color=RED if "阻断" in ln or "SAFETY" in ln else AMBER
        if ln.startswith("#"): color=CYAN
        d.text((110,y),ln,font=font(26),fill=color)
        y+=lh
    # subtitle fixed at very bottom of tall image won't show during scroll; burn into first screen area bottom via segment overlay later
    return save(im,name), subtitle

segs=[]  # (png, duration, subtitle or None, scroll_bool)
# title
im=Image.new("RGB",(W,H),(3,8,16)); d=ImageDraw.Draw(im)
d.text((W//2,360),"许愿式硬件开发助手",font=font(96,True),fill=CYAN,anchor="mm")
d.text((W//2,500),"一句话需求 → 选型 · BOM · 电源树 · 制造清单",font=font(44),fill=TEXT,anchor="mm")
d.text((W//2,600),"#嘉立创EDA AI生态热身赛",font=font(40,True),fill=AMBER,anchor="mm")
segs.append((save(im,"s00.png"),10,None,False))
segs.append((slide("01 · 使用场景","目标用户：硬件初学者与创客——先解决选型与成本估算的第一步",
  "想做一块板，第一步卡在哪？",
  ["不知道用什么器件：充电、保护、主控、驱动……型号、封装一头雾水",
   "不知道花多少钱：BOM 成本没概念，打样前心里没底",
   "不知道电源怎么走：电压不匹配、保护缺失，上电就烧",
   "许愿式硬件开发助手：一句话需求 → 可核验的规划输出"],"s01.png"),20,None,False))
out555=run(["python3","scripts/hw_plan.py","做一块锂电池供电的555呼吸灯板，要能Type-C充电"])
p,sub=terminal("02 · 真实操作演示","真实输入与可核验结果：电源树、BOM 4.27元(2.72-5.75)、关键计算",
  'python3 scripts/hw_plan.py "做一块锂电池供电的555呼吸灯板，要能Type-C充电"',out555,"s02.png")
segs.append((p,25,sub,True))
out_comp=run(["python3","scripts/hw_plan.py","做一个ESP32温湿度节点，再加继电器控制水泵，带OLED"])
p,sub=terminal("02 · 多功能综合板","多功能需求合并规划：ESP32+继电器+OLED全部展开，共享去重、整合核查",
  'python3 scripts/hw_plan.py "ESP32温湿度节点+继电器控制水泵+OLED"',out_comp,"s02b.png")
segs.append((p,15,sub,True))
out_hv=run(["python3","scripts/hw_plan.py","做一块220V市电供电的板子"])
p,sub=terminal("03 · 异常处理","异常处理：涉及220V市电——明确警告，不给高压设计",
  'python3 scripts/hw_plan.py "做一块220V市电供电的板子"',out_hv,"s03.png")
segs.append((p,13,sub,True))
out_9v=run(["python3","scripts/hw_plan.py","做一个ESP32节点，9V供电"])
p,sub=terminal("03 · 异常处理","条件变化：ESP32用9V供电——超限先警告，确认降压方案后再打板",
  'python3 scripts/hw_plan.py "做一个ESP32节点，9V供电"',out_9v,"s04.png")
segs.append((p,12,sub,True))
# safety gate real demo
r=subprocess.run(["python3","scripts/hw_plan.py","做一块220V市电供电的555呼吸灯板","--format","bom-csv"],
                 cwd=ROOT,capture_output=True,text=True)
gate_out=f"退出码 returncode={r.returncode}（制造类导出被阻断，stdout 无 BOM 输出）\n"+r.stderr.strip()
gate_out+="\n\n显式确认后：--acknowledge-safety-warnings 导出，警告内嵌 BOM 并旁置 .SAFETY-WARNING.txt 醒目警告文件"
p,sub=terminal("03 · 安全门禁","高危需求制造类导出默认阻断；显式确认后导出并旁置醒目警告文件",
  'python3 scripts/hw_plan.py "220V市电…555呼吸灯板" --format bom-csv',gate_out,"s05.png")
segs.append((p,15,sub,True))
out_tests=run(["python3","tests/run_tests.py"])
m=re.search(r"结果：(\d+/\d+) 通过", out_tests); assert m, out_tests[-200:]; TEST_RESULT=m.group(1)
p,sub=terminal("04 · 复现方法",f"复现：Python 3.10+ 无第三方依赖，一条命令全部测试——{TEST_RESULT} 通过",
  "python3 tests/run_tests.py",out_tests,"s06.png")
segs.append((p,22,sub,True))
exp=""
for fmt in ["bom-csv","netlist","schematic-json"]:
    o=run(["python3","scripts/hw_plan.py","做一块锂电池供电的555呼吸灯板，要能Type-C充电","--format",fmt])
    exp+=f"$ --format {fmt}\n"+"\n".join(o.splitlines()[:14])+"\n\n"
p,sub=terminal("04 · 导出格式","三种导出：bom-csv / netlist / schematic-json，交嘉立创EDA落图连线",
  'python3 scripts/hw_plan.py "…" --format bom-csv|netlist|schematic-json',exp,"s07.png")
segs.append((p,15,sub,True))
segs.append((slide("05 · 完成情况","五块板已实测落图：ERC/DRC/飞线 0（真实文件清单，非客户端截图）",
  "五板完成情况（离线落图，未实物打样）",
  ["555呼吸灯板：24器件/19网络，267走线/19过孔，ERC 0 / DRC 0",
   "ESP32温湿度节点：21器件/12网络，205走线/10过孔，ERC 0 / DRC 0",
   "RS485通信小板：22器件/15网络，242走线/19过孔，ERC 0 / DRC 0",
   "CH340C USB转TTL：12器件/13网络，228走线/29过孔，ERC 0 / DRC 0",
   "DC-DC降压12V转5V：18器件/11网络，130走线/32过孔，ERC 0 / DRC 0"],"s08.png"),18,None,False))
gerber=run(["bash","-c","ls examples/eprj3-555/exports/ examples/eprj3-esp32/exports/ examples/eprj3-rs485/exports/ examples/eprj3-ch340/exports/ examples/eprj3-dcdc/exports/ && unzip -l examples/eprj3-555/exports/555-breathing-light_Gerber.zip"])
p,sub=terminal("05 · 完成情况","制造文件齐全：Gerber + 钻孔 + BOM + 坐标（555现行267走线/19过孔）",
  "ls examples/eprj3-*/exports/ && unzip -l …555…Gerber.zip",gerber,"s09.png")
segs.append((p,15,sub,True))
segs.append((slide("06 · 完成情况与限制","现有限制如实说明：估算不是报价，规划不是打板保证",
  "做到了什么，没做到什么",
  [f"已完成：一句话规划、多功能综合板合并、异常与安全门禁、{TEST_RESULT}测试、三种导出、五板真实落图",
   "价格是估算区间：在线核价仅已映射关键器件公开页价，非整单报价",
   "规划脚本不直接生成 .eprj3：导出交接文件后由嘉立创EDA落图连线",
   "未实物打样：自动/人工坐标布局限制已标注，量产前须实测温升/射频/EMC"],"s10.png"),20,None,False))
im=Image.new("RGB",(W,H),(3,8,16)); d=ImageDraw.Draw(im)
d.text((W//2,450),"欢迎复现  #嘉立创EDA AI生态热身赛",font=font(64,True),fill=TEXT,anchor="mm")
d.text((W//2,560),f"python3 tests/run_tests.py  →  {TEST_RESULT} 通过",font=font(40),fill=CYAN,anchor="mm")
segs.append((save(im,"s11.png"),10,None,False))

total=sum(s[1] for s in segs); print("segments",len(segs),"total",total)
# subtitle overlay images for scrolling segs
def sub_png(text,name):
    im=Image.new("RGBA",(W,95),(4,10,20,255)); d=ImageDraw.Draw(im)
    d.line([0,0,W,0],fill=CYAN,width=3)
    d.text((70,28),text,font=font(32),fill=TEXT)
    p=OUT/name; im.save(p); return p

seg_files=[]
for i,(png,dur,sub,scroll) in enumerate(segs):
    out=OUT/f"seg{i:02d}.mp4"; seg_files.append(out)
    if scroll:
        sp=sub_png(sub,f"sub{i:02d}.png")
        vf=(f"[0:v]crop=1920:1080:0:'min((ih-1080)*t/{dur},ih-1080)',fps=30[bg];"
            f"[bg][1:v]overlay=0:985,format=yuv420p[v]")
        cmd=["ffmpeg","-y","-v","error","-loop","1","-t",str(dur),"-i",str(png),
             "-loop","1","-t",str(dur),"-i",str(sp),
             "-filter_complex",vf,"-map","[v]","-r","30","-c:v","libx264","-preset","ultrafast","-crf","23",str(out)]
    else:
        cmd=["ffmpeg","-y","-v","error","-loop","1","-t",str(dur),"-i",str(png),
             "-vf","fps=30,format=yuv420p","-r","30","-c:v","libx264","-preset","ultrafast","-crf","23",str(out)]
    subprocess.run(cmd,check=True)
    print(out,dur)
lst=OUT/"list.txt"; lst.write_text("".join(f"file '{f}'\n" for f in seg_files))
subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(lst),
                "-stream_loop","-1","-i",str(ROOT/"demo-video.mp4"),
                "-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-t",str(total),
                "/tmp/demo-video-new.mp4"],check=True)
print("done /tmp/demo-video-new.mp4")
if "--install" in sys.argv:
    shutil.move("/tmp/demo-video-new.mp4", ROOT/"demo-video.mp4")
    print("installed", ROOT/"demo-video.mp4")
