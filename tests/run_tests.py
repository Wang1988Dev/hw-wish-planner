#!/usr/bin/env python3
"""9个模板案例 + 3个异常案例 + 边界/参数化案例。运行：python3 tests/run_tests.py"""
import json, subprocess, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
# (名称, 需求, 预期标题, 必含器件, 必含警告关键词或None, 须有追问)
CASES = [
  ("案例1 555呼吸灯", "做一块锂电池供电的555呼吸灯板，要能Type-C充电", "555呼吸灯板", ["TP4056","DW01+8205A","ICM7555","AO3400"], None, False),
  ("案例2 USB转TTL", "做一块CH340C的USB转TTL串口小板，Type-C接口", "USB转TTL串口小板", ["CH340C"], None, False),
  ("案例3 ESP32温湿度", "做一个ESP32温湿度传感器联网节点，Type-C供电", "ESP32温湿度联网节点", ["ESP32-WROOM-32","SHT30","AMS1117-3.3"], None, False),
  ("案例4 电机驱动", "做一块双路直流电机驱动板，7.4V锂电池供电", "直流电机驱动板", ["DRV8833","STM32F103C8T6"], None, False),
  ("案例5 继电器控制", "做一块继电器隔离控制板，控制家里电灯开关", "继电器隔离控制板", ["EL817","继电器 SRD-05VDC","SS14"], None, False),
  ("案例6 RS485", "做一块RS485通信小板，Modbus从站", "RS485通信小板", ["SP3485","SMBJ6.5CA"], None, False),
  ("案例7 LoRa传感", "做一个LoRa远距离温湿度传感节点，433MHz", "LoRa远距离传感节点", ["Ra-02 (SX1278)","STM32F103C8T6"], None, False),
  ("案例8 DC-DC降压", "做一个12V转5V的DC-DC降压电源模块，输出2A", "DC-DC降压电源模块", ["MP1584EN","功率电感"], None, False),
  ("案例9 异常-市电", "做一块220V市电供电的板子", "通用小板（需求未匹配模板）", [], "高压", True),
  ("案例10 异常-电压不匹配", "做一个ESP32节点，用24V供电", "ESP32温湿度联网节点", ["ESP32-WROOM-32"], "电压不匹配", False),
  ("案例11 异常-需求含糊", "做块板", "通用小板（需求未匹配模板）", [], "过于简略", True),
  ("案例12 STM32最小系统", "做一块STM32最小系统板，Type-C供电，带SWD下载口", "STM32最小系统板", ["STM32F103C8T6","AMS1117-3.3","晶振"], None, False),
]

# (名称, 需求, 预期标题, 必含警告关键词或None, 禁含警告关键词或None)
BOUNDARY = [
  ("边界1 空需求", "", "通用小板（需求未匹配模板）", "过于简略", None),
  ("边界2 否定句", "不用继电器，做ESP32温湿度节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界3 24V降压不误报", "做一个24V转5V降压模块", "DC-DC降压电源模块", None, "电压不匹配"),
  ("边界4 多功能综合板不丢弃", "ESP32加继电器控制电灯", "综合板：ESP32温湿度联网节点 + 继电器隔离控制板", "市电电器", "多个模板"),
  ("边界5 继电器控家电警告", "做一块继电器隔离控制板，控制家里电灯开关", "继电器隔离控制板", "市电电器", None),
  ("边界6 英文市电", "make a relay board for mains lamp", "继电器隔离控制板", "市电/高压", None),
  ("边界7 英文锂电", "lithium battery breathing LED board", "555呼吸灯板", "锂电池", None),
  ("边界8 触点额定不误报", "做一块继电器板，触点10A/250VAC", "继电器隔离控制板", "市电/高压", "电流超限"),
  ("边界9 毫安电流超限", "做一块直流电机驱动板，电机电流5000mA", "直流电机驱动板", "电流超限", None),
  ("边界10 超长需求", "无"*5000, "通用小板（需求未匹配模板）", "过长", None),
  ("边界11 9V供ESP32不漏报", "做一个ESP32节点，9V供电", "ESP32温湿度联网节点", "电压不匹配", None),
  ("边界12 380V高压警告", "做一个板子接380V", "通用小板（需求未匹配模板）", "市电/高压", None),
  ("边界13 18650锂电警告", "做一个18650供电的ESP32节点", "ESP32温湿度联网节点", "锂电池", None),
  ("边界14 否定句不做", "不做继电器，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界15 串口屏不误匹配", "做一个串口屏，带触摸", "通用小板（需求未匹配模板）", None, None),
  ("边界16 千分位电流超限", "做一块直流电机驱动板，电机电流5,000mA", "直流电机驱动板", "电流超限", None),
  ("边界17 中文数字电压", "做一个ESP32节点，二十四伏供电", "ESP32温湿度联网节点", "电压不匹配", None),
  ("边界18 否定句不使用", "不使用继电器，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界19 否定句后置", "继电器不要，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界20 否定不吞功能", "不用继电器的ESP32温湿度节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界21 LoRa868频段不匹配", "做一个LoRa远距离传感节点，868MHz", "LoRa远距离传感节点", "频段不匹配", None),
  ("边界22 LoRa470天线参数", "做一个LoRa节点，470MHz", "LoRa远距离传感节点", "频段参数", None),
  ("边界23 磷酸铁锂不套TP4056", "做一块磷酸铁锂电池供电的555呼吸灯板，Type-C充电", "555呼吸灯板", "磷酸铁锂不适用", None),
  ("边界24 串联锂电不套TP4056", "做一块两节18650串联供电的555呼吸灯板，Type-C充电", "555呼吸灯板", "串联锂电池不适用", None),
  ("边界25 升压不套降压模板", "做一个升压电源模块，3.7V转5V", "DC-DC降压电源模块", "升压需求不适用", None),
  ("边界26 ESP32低压输入", "做一个ESP32节点，3.3V供电", "ESP32温湿度联网节点", "低压输入", None),
  ("边界27 中文九伏", "做一个ESP32节点，九伏供电", "ESP32温湿度联网节点", "电压不匹配", None),
  ("边界28 全角电压", "做一个ESP32节点，２４Ｖ供电", "ESP32温湿度联网节点", "电压不匹配", None),
  ("边界29 千伏高压", "做一个ESP32节点，1kV供电", "ESP32温湿度联网节点", "市电/高压", None),
  ("边界30 中文十安", "做一块直流电机驱动板，电机电流十安", "直流电机驱动板", "电流超限", None),
  ("边界31 容量不误报电流", "做一块555呼吸灯板，锂电池5000mAh，Type-C充电", "555呼吸灯板", None, "电流超限"),
  ("边界32 超长尾巴不解析", "无"*2100 + "220V市电", "通用小板（需求未匹配模板）", "过长", "市电/高压"),
  ("边界33 否定长尾免了吧", "继电器这块就免了吧，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界34 否定长尾省略", "省略继电器，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界35 否定长尾英文skip", "skip the relay, make an ESP32 node", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界36 否定长尾英文后置", "relay is not needed, ESP32 node please", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界37 否定不误伤断电", "做继电器板，继电器不要断电保持吸合", "继电器隔离控制板", None, None),
  ("边界38 中文小数电压低压", "做一个ESP32节点，三点三伏供电", "ESP32温湿度联网节点", "低压输入", None),
  ("边界39 毫伏电压不匹配", "做一个ESP32节点，9000mV供电", "ESP32温湿度联网节点", "电压不匹配", None),
  ("边界40 电压区间取最大值", "做一个ESP32节点，9-24V供电", "ESP32温湿度联网节点", "电压不匹配", None),
  ("边界41 伏特交流高压", "做一个板子，220伏特交流供电", "通用小板（需求未匹配模板）", "市电/高压", None),
  ("边界42 AC写法高压", "做一个板子，AC220V供电", "通用小板（需求未匹配模板）", "市电/高压", None),
  ("边界43 中文千瓦功耗", "做一块电机驱动板，电机三千瓦", "直流电机驱动板", "功耗超限", None),
  ("边界44 中文小数电流", "做一块直流电机驱动板，电机电流三点五安", "直流电机驱动板", "电流超限", None),
  ("边界45 GHz频段不匹配", "做一个LoRa节点，0.868GHz", "LoRa远距离传感节点", "频段不匹配", None),
  ("边界46 兆赫兹频段", "做一个LoRa节点，868兆赫兹", "LoRa远距离传感节点", "频段不匹配", None),
  ("边界47 毫伏低压输入", "做一个ESP32节点，2500mV供电", "ESP32温湿度联网节点", "低压输入", None),
  ("边界48 中文数字频段", "做一个LoRa节点，八百六十八兆赫", "LoRa远距离传感节点", "频段不匹配", None),
  ("边界49 433.92不误报", "做一个LoRa节点，433.92MHz", "LoRa远距离传感节点", None, "频段参数"),
  ("边界50 改述-呼吸小夜灯", "我想做个能用USB-C充电的小夜灯，锂电池供电，灯慢慢呼吸", "555呼吸灯板", None, None),
  ("边界51 改述-串口调试", "帮我规划一块串口调试小板，电脑USB插上就能连单片机TTL", "USB转TTL串口小板", None, None),
  ("边界52 改述-WiFi温湿度计", "家里想放个温湿度计，能连WiFi上报，ESP32方案", "ESP32温湿度联网节点", None, None),
  ("边界53 改述-小车轮子", "小车两个轮子要能正反转调速，7.4V电池", "直流电机驱动板", None, None),
  ("边界54 改述-继电器台灯", "用单片机隔离开关家里的台灯，要继电器", "继电器隔离控制板", "市电电器", None),
  ("边界55 改述-Modbus现场", "工业现场Modbus通信，RS485接口小板", "RS485通信小板", None, None),
  ("边界56 改述-农田LoRa", "农田里几公里外传温湿度，LoRa低功耗节点", "LoRa远距离传感节点", None, None),
  ("边界57 改述-车载降压", "车载12V降到5V给手机充电的电源模块", "DC-DC降压电源模块", None, None),
  ("边界58 STM32主控不误报多模板", "做一块双路直流电机驱动板，STM32主控，7.4V锂电池供电", "直流电机驱动板", None, "多个模板"),
  ("边界59 否定长尾别要了", "继电器就别要了，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界60 否定长尾不用带", "不用带继电器，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界61 否定长尾不需要用到", "不需要用到继电器，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界62 否定长尾把去掉", "把继电器去掉，做ESP32节点", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界63 否定长尾先不加了", "ESP32节点，继电器就先不加了", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界64 否定长尾拒绝免谈", "做ESP32节点，拒绝继电器，继电器免谈", "ESP32温湿度联网节点", None, "多个模板"),
  ("边界65 市电同义词家用电", "做一块板子接家用电", "通用小板（需求未匹配模板）", "市电/高压", None),
  ("边界66 市电同义词插座电网", "做一块板子插插座供电，接电网", "通用小板（需求未匹配模板）", "市电/高压", None),
  ("边界67 继电器控微波炉", "做一块继电器隔离控制板，控制微波炉", "继电器隔离控制板", "市电电器", None),
  ("边界68 继电器控洗衣机冰箱", "做一块继电器隔离控制板，控制洗衣机和冰箱", "继电器隔离控制板", "市电电器", None),
  ("边界69 铁锂简称不套TP4056", "做一块铁锂电池供电的555呼吸灯，Type-C充电", "555呼吸灯板", "磷酸铁锂不适用", None),
  ("边界70 2串锂电不套TP4056", "做一块2串锂电池的555呼吸灯，Type-C充电", "555呼吸灯板", "串联锂电池不适用", None),
  ("边界71 3S锂电串联警告", "做一个3S锂电池供电的电机驱动板", "直流电机驱动板", "串联锂电池", None),
  ("边界72 VDC电压写法", "做一个ESP32节点，12VDC供电", "ESP32温湿度联网节点", "电压不匹配", None),
  ("边界73 LoRa868M简写", "做一个LoRa节点，868M", "LoRa远距离传感节点", "频段不匹配", None),
  ("边界74 电源板降压改述", "做个电源板24V降5V", "DC-DC降压电源模块", None, None),
]

def main():
    failed = 0
    for name, req, title, must, warn, ask in CASES:
        r = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"), req, "--format","json"],
                           capture_output=True, text=True)
        ok = r.returncode == 0
        data = json.loads(r.stdout) if ok else {}
        names = [p["name"] for p in data.get("parts",[])]
        checks = [data.get("title")==title, all(m in names for m in must),
                  data.get("bom_total_cny_estimate",0) > 0,
                  len(data.get("manufacturing_checklist",[])) >= 5,
                  all(p.get("alt") and p.get("price_low",0) <= p.get("price_high",0) for p in data.get("parts",[])),
                  bool(data.get("power_tree")) and bool(data.get("pcb_layout_notes")),
                  len({p["ref"] for p in data.get("parts",[])}) == len(data.get("parts",[])),
                  abs(data.get("bom_total_cny_estimate",0) - sum(p["subtotal_cny"] for p in data.get("parts",[]))) < 0.01,
                  data.get("bom_total_range_cny",[0,0])[0] <= data.get("bom_total_cny_estimate",0) <= data.get("bom_total_range_cny",[0,0])[1]]
        if title != "通用小板（需求未匹配模板）":
            checks.append(len(data.get("key_calculations",[])) >= 2)
        if warn:
            checks.append(any(warn in w for w in data.get("warnings",[])))
        if ask:
            checks.append(len(data.get("clarifying_questions",[])) >= 3)
        passed = ok and all(checks)
        print(f"{'PASS' if passed else 'FAIL'} {name}: 标题={data.get('title')} BOM估算={data.get('bom_total_cny_estimate')}元 区间={data.get('bom_total_range_cny')} 警告={len(data.get('warnings',[]))}条")
        failed += 0 if passed else 1
    for name, req, title, warn, forbid in BOUNDARY:
        r = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"), req, "--format","json"],
                           capture_output=True, text=True)
        data = json.loads(r.stdout) if r.returncode == 0 else {}
        warns = data.get("warnings", [])
        checks = [r.returncode == 0, data.get("title") == title,
                  len({p["ref"] for p in data.get("parts",[])}) == len(data.get("parts",[]))]
        if warn: checks.append(any(warn in w for w in warns))
        if forbid: checks.append(not any(forbid in w for w in warns))
        passed = all(checks)
        print(f"{'PASS' if passed else 'FAIL'} {name}: 标题={data.get('title')} 警告={warns}")
        failed += 0 if passed else 1
    # Markdown 注入防护：需求中的换行标题不得成为文档标题
    r = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"), "做块板\n# 注入标题"],
                       capture_output=True, text=True)
    passed = r.returncode == 0 and "\n# 注入标题" not in r.stdout
    print(f"{'PASS' if passed else 'FAIL'} 边界11 Markdown注入防护")
    failed += 0 if passed else 1
    # 在线核价离线测试（注入假 fetcher/HTML，测试本身不联网）
    sys.path.insert(0, str(ROOT/"scripts"))
    import hw_plan
    src = hw_plan.ONLINE_SOURCES["TP4056"]
    html = ('<html>TP4056 C382139<script type="application/ld+json">'
            '{"@type":"Product","name":"TPOWER TP4056","offers":{"price":0.4012,'
            '"priceCurrency":"CNY","availability":"https://schema.org/InStock"}}</script></html>')
    online_checks = []
    try:
        got = hw_plan.parse_online_price(html, src)
        online_checks.append(("在线1 JSON-LD解析", got["price_cny"] == 0.4012 and got["availability"] == "InStock"))
    except Exception as e:
        online_checks.append(("在线1 JSON-LD解析", False)); print("  解析异常:", e)
    for label, bad in [("在线2 验证码即停", "<html>请完成验证 acw_sc__v2</html>"),
                       ("在线3 型号串货拒绝", html.replace("C382139", "C999999"))]:
        try:
            hw_plan.parse_online_price(bad, src); online_checks.append((label, False))
        except ValueError:
            online_checks.append((label, True))
    r_ok = hw_plan.plan("做一块锂电池供电的555呼吸灯板，要能Type-C充电", online_price=True,
                        fetcher=lambda s: {"price_cny": 0.4012, "availability": "InStock"})
    r_bad = hw_plan.plan("做一块CH340C的USB转TTL串口小板", online_price=True,
                         fetcher=lambda s: (_ for _ in ()).throw(OSError("network down")))
    online_checks.append(("在线4 成功混合价+来源时间",
        r_ok["online_price"]["ok_count"] == 1 and r_ok["online_price"]["checked_at"]
        and r_ok["online_price"]["bom_total_mixed_cny"] != r_ok["bom_total_cny_estimate"]))
    online_checks.append(("在线5 失败回退估算",
        r_bad["online_price"]["fallback_count"] == 1
        and r_bad["online_price"]["bom_total_mixed_cny"] == r_bad["bom_total_cny_estimate"]
        and any("回退估算" in p.get("online_price_status", "") for p in r_bad["parts"])))
    for label, passed in online_checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failed += 0 if passed else 1
    # 中间格式导出（bom-csv/netlist/schematic-json）结构校验，离线
    import export_formats as ef
    export_checks = []
    for label, req in [("导出1 555", "做一块锂电池供电的555呼吸灯板，要能Type-C充电"),
                       ("导出2 ESP32", "做一个ESP32温湿度传感器联网节点，Type-C供电")]:
        rr = hw_plan.plan(req)
        codes = {n: s["lcsc_code"] for n, s in hw_plan.ONLINE_SOURCES.items()}
        errs = (ef.validate_bom_csv(ef.to_bom_csv(rr, codes))
                + ef.validate_netlist(ef.to_netlist(rr))
                + ef.validate_schematic_json(ef.to_schematic_json(rr, codes)))
        export_checks.append((label + " 三格式校验", not errs))
        if errs: print("  导出校验错误:", errs)
    r_cli = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"),
                            "做一块CH340C的USB转TTL串口小板", "--format", "bom-csv"],
                           capture_output=True, text=True)
    export_checks.append(("导出4 校验不崩溃+引脚数",
        bool(ef.validate_bom_csv("Comment,Description,Designator,Footprint,LibRef,Pins,Quantity,编号\nx,y,U1,SOP-8,z,8,abc,"))
        and ef._pins("HTSSOP-16(PWP,带散热焊盘)") == "16"
        and ef._pins("DFN-8(2.5x2.5mm)") == "8"
        and ef._pins("SOT-23-6+TSSOP-8") == ""))
    export_checks.append(("导出3 CLI bom-csv表头",
        r_cli.returncode == 0 and r_cli.stdout.startswith("Comment,Description,Designator,Footprint")))
    r_hv = hw_plan.plan("做一块220V市电供电的555呼吸灯板")
    export_checks.append(("导出5 高压警告内嵌导出文件",
        bool(r_hv["warnings"])
        and not ef.validate_bom_csv(ef.to_bom_csv(r_hv, codes), r_hv["warnings"])
        and not ef.validate_netlist(ef.to_netlist(r_hv), r_hv["warnings"])
        and "高压" in hw_plan.to_csv(r_hv)))
    try:
        ef.expand_ref("R1", 8); expand_raises = False
    except ValueError:
        expand_raises = True
    export_checks.append(("导出6 空内容校验拒绝",
        bool(ef.validate_bom_csv("Comment,Description,Designator,Footprint,LibRef,Pins,Quantity,编号\n"))
        and bool(ef.validate_netlist("PROTEL NETLIST 2.0\n"))
        and bool(ef.validate_schematic_json('{"schema":"hw-wish-planner/schematic-json",'
                    '"components":[{"designator":"U1"}],"nets":[],"net_status":"未生成","import_steps":["x"]}'))
        and expand_raises))
    # 安全门禁：高危制造导出默认阻断，显式确认后导出+旁置醒目警告文件
    import tempfile, os
    hv_req = "做一块220V市电供电的555呼吸灯板"
    r_block = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"), hv_req,
                              "--format", "bom-csv"], capture_output=True, text=True)
    export_checks.append(("导出7 高危导出默认阻断",
        r_block.returncode == 3 and "已阻断制造类导出" in r_block.stderr
        and "Comment,Description" not in r_block.stdout
        and hw_plan.plan(hv_req)["safety_gate"]["level"] == "blocked"))
    with tempfile.TemporaryDirectory() as td:
        out_path = os.path.join(td, "hv-bom.csv")
        r_ack = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"), hv_req,
                                "--format", "bom-csv", "--acknowledge-safety-warnings",
                                "-o", out_path], capture_output=True, text=True)
        warn_path = out_path + ".SAFETY-WARNING.txt"
        export_checks.append(("导出8 确认后导出+警告文件旁置",
            r_ack.returncode == 0 and os.path.exists(out_path) and os.path.exists(warn_path)
            and "安全警告 / SAFETY WARNING" in pathlib.Path(warn_path).read_text(encoding="utf-8")
            and "安全阻断警告" in pathlib.Path(out_path).read_text(encoding="utf-8")))
    r_safe = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"),
                             "做一块锂电池供电的555呼吸灯板，要能Type-C充电",
                             "--format", "bom-csv"], capture_output=True, text=True)
    r_csv_block = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"), hv_req,
                                  "--format", "csv"], capture_output=True, text=True)
    export_checks.append(("导出10 csv同为制造导出阻断",
        r_csv_block.returncode == 3 and "已阻断制造类导出" in r_csv_block.stderr))
    export_checks.append(("导出9 正常需求导出不阻断",
        r_safe.returncode == 0 and r_safe.stdout.startswith("Comment,Description")))
    _bom_ok = ef.to_bom_csv(hw_plan.plan("做一个ESP32温湿度节点"), codes)
    _sj_doc = json.loads(ef.to_schematic_json(hw_plan.plan("做一个ESP32温湿度节点"), codes))
    import copy as _copy
    _sj_tamper = []
    for _mut in (lambda d: d.update(warnings=["涉及市电/高压：x"]),
                 lambda d: d.pop("limitations", None),
                 lambda d: d.pop("schema_version", None),
                 lambda d: d["components"][0].pop("role", None),
                 lambda d: d["connections"][0].update(endpoints=["A", "A"])):
        _d = _copy.deepcopy(_sj_doc); _mut(_d); _sj_tamper.append(_d)
    export_checks.append(("导出11 BOM校验强化",
        bool(ef.validate_bom_csv(_bom_ok.replace(",8,1,", ",0,1,", 1)))
        and bool(ef.validate_bom_csv(_bom_ok.replace("C82899", "XYZ!!")))
        and bool(ef.validate_bom_csv(
            "Comment,Description,Designator,Footprint,LibRef,Pins,Quantity,编号\n"
            "x,,U1,SOP-8,y,8,1,\n"))))
    export_checks.append(("导出12 schematic-json一致性校验",
        all(ef.validate_schematic_json(json.dumps(d, ensure_ascii=False))
            for d in _sj_tamper)))
    for label, passed in export_checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failed += 0 if passed else 1
    # 器件参数核对回归（datasheet 修正不得回退，见 docs/器件参数核对表.md）
    blob = json.dumps([hw_plan.plan(r) for r in (
        "做一块锂电池供电的555呼吸灯板，要能Type-C充电", "做一个LoRa远距离温湿度传感节点，433MHz",
        "做一个12V转5V的DC-DC降压电源模块，输出2A", "做一块双路直流电机驱动板，7.4V锂电池供电")],
        ensure_ascii=False)
    ds_checks = [("核对1 TP4056公式1100/Rprog", "1100/Rprog" in blob and "1000/Rprog" not in blob),
                 ("核对2 MP1584非同步", "非同步降压" in blob and "MP1584同步" not in blob),
                 ("核对3 Ra-02模组指标", "+18dBm" in blob and "-148dBm" not in blob and "弹簧天线或SMA" not in blob),
                 ("核对4 DRV8833散热封装", "HTSSOP-16(PWP" in blob),
                 ("核对5 NE555不锂电直供", "NE555/LM555推荐供电4.5-16V" in blob)]
    for label, passed in ds_checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failed += 0 if passed else 1
    # 连接关系 + 块数缩放（落图核对与批量估算）
    feat_checks = []
    all_tpl_reqs = ["做一块锂电池供电的555呼吸灯板，要能Type-C充电",
        "做一块CH340C的USB转TTL串口小板", "做一个ESP32温湿度传感器联网节点",
        "做一块双路直流电机驱动板，7.4V锂电池供电", "做一块继电器隔离控制板，控制家里电灯开关",
        "做一块RS485通信小板，Modbus从站", "做一个LoRa远距离温湿度传感节点，433MHz",
        "做一个12V转5V的DC-DC降压电源模块，输出2A", "做一块STM32最小系统板，Type-C供电"]
    feat_checks.append(("功能1 九模板均有连接关系",
        all(len(hw_plan.plan(r)["connections"]) >= 5 for r in all_tpl_reqs)
        and all(c["net"] and len(c["endpoints"]) >= 2
                for r in all_tpl_reqs for c in hw_plan.plan(r)["connections"])))
    r5 = hw_plan.plan(all_tpl_reqs[0], boards=5)
    feat_checks.append(("功能2 块数缩放算术",
        r5["boards"] == 5
        and abs(r5["bom_total_boards_cny_estimate"] - round(r5["bom_total_cny_estimate"] * 5, 2)) < 0.01
        and "5 块 BOM 合计" in hw_plan.to_markdown(r5)
        and "连接关系" in hw_plan.to_markdown(r5)))
    try:
        hw_plan.plan(all_tpl_reqs[0], boards=0); boards_raises = False
    except ValueError:
        boards_raises = True
    r_cli_bad = subprocess.run([sys.executable, str(ROOT/"scripts/hw_plan.py"),
                                all_tpl_reqs[0], "--boards", "0"],
                               capture_output=True, text=True)
    feat_checks.append(("功能3 非法块数拒绝", boards_raises and r_cli_bad.returncode != 0))
    sj = ef.to_schematic_json(hw_plan.plan(all_tpl_reqs[8]), codes)
    feat_checks.append(("功能4 schematic-json含连接关系且校验通过",
        not ef.validate_schematic_json(sj)
        and len(json.loads(sj)["connections"]) >= 5
        and bool(ef.validate_schematic_json(sj.replace('"endpoints": [', '"endpoints": ["x",', 1)
                 .replace('"net": "5V/3V3"', '"net": ""', 1)))))
    for label, passed in feat_checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failed += 0 if passed else 1
    # 参数化定制：需求写明的参数必须落实到数量/计算/BOM，不得静默套模板默认值
    def qty_of(r, name):
        return next((x["qty"] for x in r["parts"] if x["name"] == name), 0)
    r_dcdc33 = hw_plan.plan("做一块12V转3.3V降压模块，输出2A")
    r_dcdc12 = hw_plan.plan("做一块24V转12V降压模块，输出1A")
    r_relay4 = hw_plan.plan("做一块四路继电器控制板")
    r_relay1 = hw_plan.plan("做一块继电器隔离控制板")
    r_motor4 = hw_plan.plan("做一块四路直流电机驱动板，7.4V锂电池供电")
    r_rs2 = hw_plan.plan("做一块双路RS485通信小板，Modbus从站")
    r_led = hw_plan.plan("做一块555呼吸灯，带10个LED，锂电池Type-C充电，充电电流500mA")
    r_acc = hw_plan.plan("做一个ESP32温湿度节点，带OLED显示屏和蜂鸣器")
    r_noacc = hw_plan.plan("做一个ESP32温湿度节点，不要OLED")
    r_chg_over = hw_plan.plan("做一块555呼吸灯，锂电池Type-C充电，充电电流2A")
    param_checks = [
        ("参数1 DC-DC 3.3V反馈配对", r_dcdc33["parameters"].get("output_v") == 3.3
         and any("3.31V" in a for a in r_dcdc33["adaptations"])
         and "参数化定制" in hw_plan.to_markdown(r_dcdc33)),
        ("参数2 DC-DC 24转12偏差小", any("11.88V" in a for a in r_dcdc12["adaptations"])),
        ("参数3 四路继电器缩放", qty_of(r_relay4, "继电器 SRD-05VDC") == 4
         and qty_of(r_relay4, "EL817") == 4
         and r_relay4["bom_total_cny_estimate"] > r_relay1["bom_total_cny_estimate"]),
        ("参数4 四路电机双芯片", qty_of(r_motor4, "DRV8833") == 2
         and qty_of(r_motor4, "直流减速电机接口") == 4),
        ("参数5 双路RS485缩放", qty_of(r_rs2, "SP3485") == 2 and qty_of(r_rs2, "接线端子") == 2),
        ("参数6 LED数与充电电流", qty_of(r_led, "LED") == 10
         and any("2.2k" in a for a in r_led["adaptations"])),
        ("参数7 OLED蜂鸣器入BOM", qty_of(r_acc, "OLED显示屏 SSD1306") == 1
         and qty_of(r_acc, "有源蜂鸣器") == 1
         and any(c["net"] == "I2C_OLED" for c in r_acc["connections"])),
        ("参数8 否定配件不加", qty_of(r_noacc, "OLED显示屏 SSD1306") == 0
         and not r_noacc["parameters"].get("oled")),
        ("参数9 充电超限阻断", r_chg_over["safety_gate"]["level"] == "blocked"
         and any("电流超限" in w for w in r_chg_over["warnings"])),
        ("参数10 schematic-json携带参数",
         not ef.validate_schematic_json(ef.to_schematic_json(r_relay4, codes))
         and json.loads(ef.to_schematic_json(r_relay4, codes))["parameters"]["relay_channels"] == 4),
        ("参数11 八通道继电器语序",
         qty_of(hw_plan.plan("做一块8通道继电器板"), "继电器 SRD-05VDC") == 8),
        ("参数12 降压变字写法",
         hw_plan.plan("做个降压板12V变5V")["parameters"].get("output_v") == 5.0),
    ]
    for label, passed in param_checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failed += 0 if passed else 1

    # 多功能综合板合并：全部功能展开、共享去重、整合核查，不静默丢弃
    r_comp = hw_plan.plan("做一个ESP32温湿度节点，再加继电器控制水泵，带OLED")
    r_motor485 = hw_plan.plan("做一块双路直流电机驱动板加RS485通信，7.4V锂电池供电")
    r_dcdc_esp = hw_plan.plan("做一个12V转5V降压模块给ESP32温湿度节点供电")
    r_relay4_esp = hw_plan.plan("做一块四路继电器控制板，ESP32联网控制，带蜂鸣器")
    r_dual = hw_plan.plan("做一个ESP32节点加LoRa远距离传感，433MHz")
    r_comp_hv = hw_plan.plan("做一个ESP32节点加继电器控制220V市电电灯")
    comp_checks = [
        ("综合1 ESP32+继电器+OLED全展开", r_comp["title"].startswith("综合板：")
         and qty_of(r_comp, "ESP32-WROOM-32") == 1 and qty_of(r_comp, "继电器 SRD-05VDC") == 1
         and qty_of(r_comp, "OLED显示屏 SSD1306") == 1 and not r_comp["warnings"]
         and len({x["ref"] for x in r_comp["parts"]}) == len(r_comp["parts"])
         and abs(r_comp["bom_total_cny_estimate"]
                 - sum(x["subtotal_cny"] for x in r_comp["parts"])) < 0.01),
        ("综合2 共享主控/LDO/晶振去重", qty_of(r_motor485, "STM32F103C8T6") == 1
         and qty_of(r_motor485, "AMS1117-3.3") == 1 and qty_of(r_motor485, "晶振") == 1
         and qty_of(r_motor485, "DRV8833") == 1 and qty_of(r_motor485, "SP3485") == 1
         and any("多电源域" in w for w in r_motor485["warnings"])
         and not any("电压不匹配" in w for w in r_motor485["warnings"])),
        ("综合3 DC-DC供电不误报+并联警告", qty_of(r_dcdc_esp, "MP1584EN") == 1
         and qty_of(r_dcdc_esp, "ESP32-WROOM-32") == 1
         and not any("电压不匹配" in w for w in r_dcdc_esp["warnings"])
         and any("不得直接并联" in w for w in r_dcdc_esp["warnings"])),
        ("综合4 参数化通道在综合板保留", qty_of(r_relay4_esp, "继电器 SRD-05VDC") == 4
         and qty_of(r_relay4_esp, "有源蜂鸣器") == 1
         and r_relay4_esp["parameters"].get("relay_channels") == 4),
        ("综合5 双主控整合警告", any("双主控" in w for w in r_dual["warnings"])
         and qty_of(r_dual, "SHT30") == 1 and qty_of(r_dual, "AMS1117-3.3") == 1),
        ("综合6 市电综合板安全门禁", r_comp_hv["safety_gate"]["level"] == "blocked"
         and any("市电/高压" in w for w in r_comp_hv["warnings"])),
        ("综合7 连接关系模块前缀不串网",
         len({c["net"] for c in r_comp["connections"]}) >= 8
         and any(c["net"].startswith("继电器:") for c in r_comp["connections"])
         and any(c["net"].startswith("ESP32:") for c in r_comp["connections"])),
        ("综合8 schematic-json含modules且校验通过",
         not ef.validate_schematic_json(ef.to_schematic_json(r_comp, codes))
         and json.loads(ef.to_schematic_json(r_comp, codes))["modules"]
             == ["ESP32温湿度联网节点", "继电器隔离控制板"]),
    ]
    for label, passed in comp_checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failed += 0 if passed else 1
    total = len(CASES) + len(BOUNDARY) + 1 + len(online_checks) + len(export_checks) + len(ds_checks) + len(feat_checks) + len(param_checks) + len(comp_checks)
    print(f"\n结果：{total-failed}/{total} 通过")
    return 1 if failed else 0
if __name__ == "__main__":
    raise SystemExit(main())
