#!/usr/bin/env python3
"""许愿式硬件开发助手 v2：需求文本 -> 选型/BOM/电源树/关键计算/布局要点/制造清单。
纯标准库，默认离线运行，价格为数量级估算区间（非实时报价）。
可选 --online-price：低频单次读取立创商城公开商品页的 JSON-LD 价格（无需登录，
不绕验证；遇验证码/登录墙/解析失败自动回退估算区间），下单前仍须人工核价核库存。
不生成 .eprj3 工程；输出可交给嘉立创EDA CLI Skill 继续落图的设计说明。
"""
import argparse, csv, io, json, re, sys, urllib.error, urllib.request
from dataclasses import dataclass, asdict, replace as dc_replace
from datetime import datetime, timedelta, timezone

@dataclass
class Part:
    ref: str; name: str; spec: str; package: str; qty: int
    price_low: float; price_high: float; alt: str; role: str
    supply_v: str = ""; current_ma: float = 0.0
    @property
    def unit_price_cny(self): return round((self.price_low + self.price_high) / 2, 2)
    @property
    def subtotal(self): return round(self.qty * self.unit_price_cny, 2)

def P(ref,name,spec,pkg,qty,lo,hi,alt,role,supply="",ma=0.0):
    return Part(ref,name,spec,pkg,qty,lo,hi,alt,role,supply,ma)

CATALOG = {
 "typec": P("J1","USB Type-C 母座","16P 贴片","SMD",1,0.60,1.10,"TYPE-C-31-M-12","供电/充电输入","5V"),
 "tp4056": P("U1","TP4056","单节锂电线性充电 最高1A 浮充4.2V","ESOP-8(底部散热焊盘)",1,0.40,0.80,"MCP73831(500mA)","单节锂电充电(无过放保护)","输入4.0-8.0V→4.2V",0),
 "protect": P("U3","DW01+8205A","单节锂电保护 过充4.30V/过放2.50V","SOT-23-6+TSSOP-8",1,0.30,0.60,"带保护板电芯(免此件)","过充/过放/过流保护","3.7V",0),
 "battery": P("BT1","锂电池座/焊盘","3.7V 单节","SMD/插件",1,0.30,0.70,"18650电池盒","电池接入","3.7V"),
 "ne555": P("U2","ICM7555","CMOS定时器 供电2-18V","SOP-8",1,0.60,1.20,"TLC555/NE555(仅≥4.5V供电)","呼吸灯振荡","锂电3.0-4.2V",0.1),
 "led": P("D1","LED","0805 任意色 Vf≈2.0V","0805",1,0.05,0.12,"0603 LED","发光指示","",10),
 "mosfet": P("Q1","AO3400","N沟道MOSFET 30V/5.8A@25℃ RDS(on)≤33mΩ@VGS4.5V","SOT-23",1,0.15,0.35,"SI2302","LED/负载驱动开关","VGS≤±12V",0),
 "ch340c": P("U1","CH340C","USB转TTL 内置时钟","SOP-16",1,1.40,2.20,"CH340N(ESSOP-10)/CP2102","串口桥接","4.0-5.3V或3.1-3.6V",7),
 "esp32": P("U1","ESP32-WROOM-32","Wi-Fi/BT模组 4MB Flash(NRND,新设计优先32E)","SMD模组",1,10.0,17.9,"ESP32-WROOM-32E(同封装)/ESP32-C3模组","主控与无线","3.0-3.6V,电源须≥500mA",160),
 "ams1117": P("U2","AMS1117-3.3","LDO 3.3V/1A 压差1.1V典型/1.3V最大@0.8A","SOT-223",1,0.11,0.65,"ME6211C33(低压差,电流较小)","3.3V稳压","输入≥4.6V(建议≤12V,极限15V)→3.3V",5),
 "sht30": P("U3","SHT30","温湿度 I2C ±0.2℃典型(0-65℃)/±2%RH典型","DFN-8(2.5x2.5mm)",1,5.0,10.2,"SHT40/AHT20(低成本)","环境感知","2.15-5.5V",0.6),
 "drv8833": P("U1","DRV8833","双路H桥 1.5A RMS/2A峰值每路(VM5V,25℃,散热封装)","HTSSOP-16(PWP,带散热焊盘)",1,2.5,6.1,"TB6612FNG(1.2A/路)","直流电机驱动","VM 2.7-10.8V(极限11.8V)",2),
 "motor": P("M1","直流减速电机接口","XH2.54-2P 引出","插件",2,0.20,0.40,"焊盘直出","电机接入","VM",500),
 "relay": P("K1","继电器 SRD-05VDC","5V线圈 10A/250VAC触点","插件",1,1.8,2.8,"HK4100F-DC5V(小型)","强电负载通断","5V",70),
 "opto": P("U1","EL817","光耦 CTR50-600%@IF5mA Viso5000Vrms(1分钟测试)","DIP-4(贴片版EL817S)",1,0.25,0.45,"PC817","控制端与负载隔离","IF≤60mA,IC≤50mA",5),
 "diode": P("D1","SS14","肖特基二极管 1A/40V","SMA",1,0.08,0.15,"1N4007(慢速)","继电器线圈续流","",0),
 "sp3485": P("U1","SP3485","RS485收发器 半双工 最高10Mbps","SOP-8",1,0.65,1.60,"MAX3485/SN65HVD75","RS485差分通信","3.3V±5%",1),
 "tvs485": P("D1","SMBJ6.5CA","双向TVS 截止6.5V(仅同地短总线,见说明)","SMB",1,0.30,0.55,"SM712(RS485专用非对称TVS)","RS485总线浪涌防护","",0),
 "terminal": P("J2","接线端子","KF301-3P 5.08mm","插件",1,0.35,0.60,"XH2.54-3P","A/B/GND引出","",0),
 "ra02": P("U2","Ra-02 (SX1278)","LoRa 410-525MHz模组 SPI 发射最高+18dBm IPEX天线座","SMD-16模组",1,18.0,26.0,"E32-433T20D(串口LoRa)","远距离无线通信","2.7-3.6V,峰值供电>200mA",93),
 "stm32": P("U1","STM32F103C8T6","ARM Cortex-M3 72MHz","LQFP-48",1,5.5,9.0,"GD32F103C8T6/APM32F103","主控","3.3V",40),
 "mp1584": P("U1","MP1584EN","非同步降压 3A 输入4.5-28V(NRND原厂价已大涨,新设计见替代料)","SOIC-8E(散热焊盘)",1,1.2,14.4,"MP2338(MPS推荐,非引脚兼容)/TPS54331","DC-DC降压","4.5-28V→0.8-25V可调",0.1),
 "inductor": P("L1","功率电感","15uH 饱和电流≥4A 屏蔽","SMD",1,0.40,0.70,"CDRH74系列(核对Isat)","降压储能","",0),
 "schottky": P("D1","SS34","肖特基 3A/40V","SMA",1,0.15,0.30,"SS54(5A)","续流二极管","",0),
 "resistor": P("R","电阻","0805 1%","0805",8,0.01,0.03,"0603电阻","限流/分压/上拉","",0),
 "capacitor": P("C","电容","0805 X7R","0805",8,0.03,0.08,"0603电容","去耦/滤波","",0),
 "ecap": P("C10","电解电容","470uF/16V","SMD/插件",2,0.25,0.45,"固态电容","电源滤波储能","",0),
 "button": P("SW1","轻触开关","6x6mm","SMD",2,0.10,0.20,"3x6mm侧按","复位/BOOT","",0),
 "header": P("J2","排针","2.54mm","插件",1,0.15,0.30,"XH2.54座","信号引出","",0),
 "fuse": P("F1","自恢复保险丝","500mA","1206",1,0.20,0.40,"贴片保险丝","过流保护","",0),
 "tvs": P("D2","ESD/TVS二极管","USB口防护","SOD-323",1,0.15,0.30,"USBLC6-2","静电防护","",0),
 "crystal": P("Y1","晶振","8MHz ±20ppm","SMD 3225",1,0.30,0.55,"有源晶振","主控时钟","",0),
 "antenna": P("ANT1","433MHz天线","IPEX转接线+SMA/胶棒天线(Ra-02为IPEX座)","外置",1,1.00,2.00,"IPEX转弹簧天线","LoRa天线","",0),
 "oled": P("OLED1","OLED显示屏 SSD1306","0.96寸 128x64 I2C","模块/排针",1,8.0,13.0,"SH1106(驱动不同,注意兼容)","本地显示","3.3V",15),
 "buzzer": P("BZ1","有源蜂鸣器","3.3V/5V 直流有源(通电即响)","插件",1,0.80,1.60,"无源蜂鸣器(须PWM驱动)","声音提示","3.3V",30),
}

# 在线核价映射（人工核对过的立创商城公开商品页，2026-12-22 首批3件；
# 2026-12-23 扩至9件并实测核价，价格区间已按克隆料-原厂料实测跨度校准）。
# 只映射型号/封装与模板器件明确对应的关键器件；通用件（电阻电容等）规格不唯一，不核价。
# 官方开放平台（open.jlc.com）元器件 API 需企业审核与 appid/accesskey，不在本工具范围内。
ONLINE_SOURCES = {
 "TP4056": dict(model="TP4056", lcsc_code="C382139",
                url="https://item.szlcsc.com/354934.html"),
 "CH340C": dict(model="CH340C", lcsc_code="C84681",
                url="https://item.szlcsc.com/85852.html"),
 # 模板规格为 4MB Flash，对应立创型号 ESP32-WROOM-32-N4（N4=4MB）
 "ESP32-WROOM-32": dict(model="ESP32-WROOM-32-N4", lcsc_code="C82899",
                        url="https://item.szlcsc.com/84060.html"),
 "AMS1117-3.3": dict(model="AMS1117-3.3", lcsc_code="C6186",
                     url="https://item.szlcsc.com/6652.html"),
 "STM32F103C8T6": dict(model="STM32F103C8T6", lcsc_code="C8734",
                       url="https://item.szlcsc.com/9243.html"),
 # 模板 SHT30 对应 Sensirion SHT30-DIS-B2.5KS（DFN-8-EP 2.5x2.5）
 "SHT30": dict(model="SHT30-DIS-B2.5KS", lcsc_code="C77361",
               url="https://item.szlcsc.com/78489.html"),
 # 模板 HTSSOP-16(PWP) 对应 TI DRV8833PWPR
 "DRV8833": dict(model="DRV8833PWPR", lcsc_code="C50506",
                 url="https://item.szlcsc.com/51516.html"),
 "SP3485": dict(model="SP3485EN-L/TR", lcsc_code="C8963",
                url="https://item.szlcsc.com/9482.html"),
 "MP1584EN": dict(model="MP1584EN-LF-Z", lcsc_code="C15051",
                  url="https://item.szlcsc.com/15724.html"),
}
_BLOCK_MARKERS = ("acw_sc__v2", "人机验证", "滑动验证", "请输入验证码", "请完成验证")

def parse_online_price(html: str, source: dict) -> dict:
    """从公开商品页 HTML 的 JSON-LD 解析价格；任何不一致都抛 ValueError 触发回退。"""
    if any(m in html for m in _BLOCK_MARKERS):
        raise ValueError("页面要求人机验证，已停止（不绕验证）")
    for block in re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
                            html, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except (ValueError, TypeError):
            continue
        nodes = data if isinstance(data, list) else data.get("@graph", [data])
        for node in nodes:
            if not isinstance(node, dict) or node.get("@type") != "Product":
                continue
            offers = node.get("offers") or {}
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            price, currency = offers.get("price"), offers.get("priceCurrency")
            name = str(node.get("name", ""))
            if currency != "CNY" or price is None:
                continue
            price = float(price)
            if price <= 0:
                continue
            # 防串货：页面须同时出现预期型号与立创编号
            if source["model"] not in html or source["lcsc_code"] not in html:
                raise ValueError(f"页面型号/编号与映射不一致（期望 {source['model']}/{source['lcsc_code']}）")
            return {"price_cny": price, "product_name": name,
                    "availability": str(offers.get("availability", "")).rsplit("/", 1)[-1]}
    raise ValueError("公开页未找到 JSON-LD 价格（页面结构可能已变更）")

def fetch_online_price(source: dict, timeout: float = 8.0) -> dict:
    """单次 GET 公开商品页（诚实 UA、无登录、无重试）；失败抛异常由调用方回退估算。"""
    req = urllib.request.Request(source["url"], headers={
        "User-Agent": "hw-wish-planner/1.0 (contest skill; low-frequency public price check)",
        "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        html = resp.read(2_000_000).decode("utf-8", "replace")
    return parse_online_price(html, source)

def calc_555():
    R1,R2,C = 10_000, 47_000, 10e-6
    f = 1.44/((R1+2*R2)*C); duty = (R1+R2)/(R1+2*R2)*100
    r_led = (3.7-2.0)/0.010
    return [f"555无稳态频率 f=1.44/((R1+2R2)·C)，取R1=10kΩ、R2=47kΩ、C=10uF → f≈{f:.2f}Hz（周期≈{1/f:.1f}s），占空比≈{duty:.0f}%",
            f"LED限流电阻 R=(Vbat-Vf)/I=(3.7-2.0)/10mA≈{r_led:.0f}Ω，取标称180Ω；电池满电4.2V时电流≈{(4.2-2.0)/180*1000:.0f}mA在LED额定内",
            "TP4056充电电流 Ibat≈1100/Rprog(kΩ) mA（手册公式Rprog=1100/Ibat），Rprog=1.2kΩ→约900mA（手册对照表值），须≤电芯允许充电电流（常按≤1C）且线性充电发热=(5-3.7)×0.9≈1.2W，靠ESOP散热焊盘+铺铜并触发热反馈降流",
            "ICM7555供电2-18V可由锂电3.0-4.2V直供；双极型NE555/LM555推荐供电4.5-16V，锂电直供低于规格下限，不可直接替代"]

TEMPLATES = [
 dict(pattern=r"555|呼吸灯|呼吸(?!机)|小夜灯|breathing", title="555呼吸灯板", supply_v=5.0, max_input_v=6.0, priority=80,
  keys=["typec","tp4056","protect","battery","ne555","led","mosfet","resistor","capacitor"],
  power_tree=["Type-C 5V（CC1/CC2各经5.1kΩ下拉到GND，否则Type-C电源不输出5V）→ TP4056（输入4.0-8.0V）→ 单节锂电池（浮充4.2V）","锂电池经DW01+8205A保护（TP4056只有充电管理、无过放保护）→ ICM7555 + AO3400 + LED（无稳态振荡驱动）"],
  notes=["ICM7555接成无稳态振荡（2/6脚接定时电容、7脚接R1/R2节点、5脚经10nF接地、4脚RESET接VDD），输出经AO3400驱动LED；AO3400栅极串100Ω并下拉10kΩ防悬空误导通","TP4056：PROG电阻设定充电电流，TEMP不用温度检测时接地，CE接高使能，CHRG/STDBY为开漏输出接LED须串限流电阻，BAT/VCC各就近放10uF电容","调节定时电阻/电容改变呼吸周期"],
  calcs=calc_555,
  layout=["TP4056散热焊盘铺铜并打散热过孔，充电时芯片温升明显","定时电容靠近555的2/6脚，走线短以免周期漂移","电池焊盘远离发热器件，丝印标清正负极"]),
 dict(pattern=r"ttl|ch340|usb\s*转|串口(小板|模块|转换|调试|下载|转)|serial", title="USB转TTL串口小板", supply_v=5.0, max_input_v=5.5, priority=70,
  keys=["typec","ch340c","resistor","capacitor","header","fuse","tvs"],
  power_tree=["USB 5V（CC1/CC2各经5.1kΩ下拉到GND）→ 自恢复保险丝 → CH340C VCC（5V模式供电范围4.0-5.3V，TXD为5V电平，接3.3V单片机RX前须确认其耐5V或改3.3V模式）","CH340C的V3脚：5V供电时经0.1uF电容接地；3.3V供电（范围3.1-3.6V）时V3与VCC相连并接3.3V，此时串口为3.3V电平；两种模式之间3.6-4.0V无规格保证"],
  notes=["Type-C D+/D-直连CH340C UD+/UD-（芯片内置USB上拉，无需串联电阻），TXD/RXD交叉引出到排针","CH340C的NC空脚必须悬空，VCC就近0.1uF去耦","USB口加ESD防护；DTR#/RTS#可引出做单片机自动下载控制"],
  calcs=lambda:["USB 2.0差分线D+/D-目标阻抗90Ω，板内走线等长、少过孔，长度差控制在5mm内",
                "CH340C工作电流典型7mA@5V（最大20mA）；自恢复保险丝500mA为目标板供电限流，USB 2.0单口枚举电流预算500mA，目标板大电流负载须另行供电"],
  layout=["去耦电容紧贴CH340C电源脚","D+/D-包地处理，远离晶振与开关电源区域","排针丝印标清TX/RX/GND/3V3/5V，防接反"]),
 dict(pattern=r"esp32|温湿度|物联网|iot|humidity", title="ESP32温湿度联网节点", supply_v=5.0, max_input_v=6.0, priority=60,
  keys=["typec","esp32","ams1117","sht30","resistor","capacitor","button","header","ecap"],
  power_tree=["Type-C 5V（CC1/CC2各经5.1kΩ下拉到GND）→ AMS1117-3.3 → ESP32（供电3.0-3.6V，电源供电能力须≥500mA）+ SHT30（2.15-5.5V，本板接3.3V）","EN上拉+RC延时与BOOT(GPIO0)按键：复位与下载模式；GPIO2/MTDI等strapping脚上电电平须按模组手册"],
  notes=["SHT30走I2C（SCL/SDA上拉4.7kΩ到3.3V）接ESP32 GPIO22/21，ADDR接地=地址0x44（不可悬空），ALERT不用悬空，R脚接VSS，nRESET不用悬空","ESP32模组天线区域PCB禁止铺铜与走线；GPIO34-39仅输入且无内部上拉","AMS1117输出端按手册放22uF电容保稳定（低ESR纯陶瓷可能振荡，克隆料差异大须实测），输入端10uF"],
  calcs=lambda:["ESP32平均电流约80mA，Wi-Fi发射平均约240mA、峰值约380mA（802.11b满功率），手册要求电源能供≥500mA是供电能力而非持续电流；AMS1117压差1.7V，发射期功耗≈1.7×0.24≈0.41W，SOT-223须大面积铺铜，持续大电流改DC-DC降压",
                "AMS1117压差典型1.1V/最大1.3V@0.8A：3.3V输出要求输入≥4.6V（最坏），USB 5V下限4.75V余量小，长线压降大时先查输入电压",
                "3.3V轨在模组旁放470uF电解+100nF陶瓷并联，扛Wi-Fi发射瞬时电流跌落防掉电复位",
                "I2C上拉4.7kΩ：3.3V下灌电流约0.7mA，在开漏输出能力内"],
  layout=["天线伸出板边或净空区≥15mm，周围无金属件","SHT30远离AMS1117等热源并开通风槽，减小测温偏差","模组地焊盘多打过孔，保证射频地完整"]),
 dict(pattern=r"电机|马达|小车|驱动.*轮|motor", title="直流电机驱动板", supply_v=7.4, max_input_v=10.8, priority=50,
  keys=["drv8833","motor","stm32","ams1117","crystal","resistor","capacitor","ecap","button","header","terminal"],
  power_tree=["电池/适配器 VM(2.7-10.8V，极限11.8V，不可接12V系统) → DRV8833电机电源","VM → AMS1117-3.3 → STM32主控（7.4V输入、主控约40mA时LDO功耗≈0.16W；VM接近10.8V时≈0.30W须铺铜，AMS1117输入建议≤12V、极限15V）"],
  notes=["DRV8833双路H桥可驱动2个直流电机，xIN1/xIN2定方向（00滑行/11刹车），一路PWM调速","必备外围：VM就近≥10uF陶瓷、VCP经10nF/16V电容接VM（不是接地）、VINT经2.2uF电容接地且不外接负载","nSLEEP接GPIO或经电阻拉高使能，nFAULT为开漏输出须上拉后接GPIO做故障检测"],
  calcs=lambda:["DRV8833单路1.5A RMS/2A峰值仅限带散热焊盘的HTSSOP(PWP)/WQFN封装且VM=5V、25℃条件（普通TSSOP PW封装仅0.5A RMS）；双路并联3A RMS只驱动1个电机；电机堵转电流须用ISEN限流压到额定内",
                "限流斩波 Ichop=0.2V/RISEN（AISEN/BISEN各一颗，如0.2Ω→1.0A，Vtrip容差160-240mV即±20%），不用限流时AISEN/BISEN直接接地；检测电阻功耗I²R须留余量（如1A/0.2Ω=0.2W选≥0.5W）",
                "导通损耗：RDS(on)高低边合计约360mΩ@VM5V，每路1A时芯片发热≈0.36W，双路满载须散热焊盘铺铜+过孔",
                "VM端470uF电解+10uF陶瓷吸收刹车/换向回灌能量，防VM冲过11.8V极限；外部PWM取20kHz左右避开可听噪声（芯片内部斩波固定约50kHz）"],
  layout=["电机大电流走线≥1mm宽（1oz铜厚约1A/mm），与信号线分开走","驱动芯片散热焊盘铺铜+过孔阵列","电机接口加TVS/电容抑制电刷火花干扰"]),
 dict(pattern=r"继电器|开关.*灯|控制.*电器|隔离控制|relay", title="继电器隔离控制板", supply_v=5.0, max_input_v=5.5, priority=40,
  keys=["opto","relay","diode","mosfet","resistor","capacitor","terminal","header","led"],
  power_tree=["控制端3.3V/5V → EL817光耦（隔离）","负载端5V → 继电器线圈（AO3400驱动，SS14续流）","触点端接被控负载（与低压区物理隔离）"],
  notes=["光耦隔离控制信号：EL817集电极接负载端5V、发射极接AO3400栅极并经10kΩ下拉（射极跟随同相驱动），继电器触点通断负载","线圈并联续流二极管吸收关断反压，AO3400栅极下拉防悬空误导通","LED指示继电器吸合状态；EL817选CTR分档料（如B/C档）保证低温与老化余量"],
  calcs=lambda:["继电器线圈电流约70mA@5V（以所选继电器手册为准），AO3400的RDS(on)≤33mΩ@VGS=4.5V，压降≈2mV可忽略；其5.8A额定为25℃/VGS10V条件，SOT-23实际载流受功耗与铜皮限制，本板70mA无压力",
                "光耦原边限流：R=(3.3-1.2)/5mA≈420Ω取430Ω得IF≈4.9mA；EL817的CTR最小50%@IF5mA，副边可用IC≥2.4mA，远大于栅极下拉电流约0.45mA；IC极限50mA、普通EL817的VCEO=35V（-G版为80V，下单核对后缀）",
                "Viso=5000Vrms是1分钟耐压测试值而非工作电压，整板隔离能力由PCB爬电/电气间隙与安规决定",
                "触点额定10A/250VAC，感性负载（电机/灯具）按额定1/3降额使用"],
  layout=["强弱电之间开槽隔离，爬电距离≥3mm（市电负载时≥6mm并做安规评估）","触点走线加宽并开窗上锡增强载流","续流二极管紧贴继电器线圈引脚"]),
 dict(pattern=r"485|rs-?485|modbus", title="RS485通信小板", supply_v=5.0, max_input_v=6.0, priority=30,
  keys=["sp3485","tvs485","terminal","resistor","capacitor","header","stm32","crystal","ams1117","button"],
  power_tree=["5V输入 → AMS1117-3.3 → STM32 + SP3485","A/B差分线 → 接线端子（总线侧TVS防护）"],
  notes=["SP3485供电3.3V±5%，DE//RE并接由主控GPIO控制收发方向（RE=1且DE=0持续约>0.6us进入关断，唤醒接收约需1.8us，Modbus应答延时须留余量）","A/B间预留120Ω终端电阻跳线，总线两端各接一个；RO/DI接主控UART，DE/DI/RE逻辑门限2.0V/0.8V可接3.3V或5V逻辑"],
  calcs=lambda:["终端电阻120Ω匹配双绞线特性阻抗，仅总线两端节点焊接，中间节点不焊",
                "A/B上下拉偏置（A上拉、B下拉，330Ω）：总线两端各接120Ω终端时等效负载60Ω，空闲差分电压≈3.3×60/(330+60+330)≈0.28V，高于接收器200mV门限，保证空闲态为逻辑1（仅一端终端时≈0.51V；560Ω在双终端下仅约0.17V不够，10kΩ偏置更不够）",
                "SP3485最高速率10Mbps、接收门限±200mV（无真失效保护，靠上述偏置定空闲态）、共模范围-7~+12V、空载电流典型约0.4-1mA（驱动总线负载时另计）；9600bps下RS485理论距离可达1200m（实际受线材与节点数影响）",
                "SMBJ6.5CA截止电压6.5V：共模电压超过约+6.5V时会导通钳位，与-7~+12V共模范围冲突，仅适合同地短总线；长距离/异地总线改SM712类RS485专用TVS并评估隔离"],
  layout=["A/B差分等长走线，远离电源与晶振","TVS紧贴端子入口，先防护后进芯片","地线与总线地单点连接，预留隔离升级焊盘"]),
 dict(pattern=r"lora|远距离|无线.*传感|433", title="LoRa远距离传感节点", supply_v=5.0, max_input_v=6.0, priority=20,
  keys=["typec","stm32","ra02","antenna","ams1117","crystal","resistor","capacitor","button","header","sht30"],
  power_tree=["Type-C 5V（CC1/CC2各经5.1kΩ下拉到GND）→ AMS1117-3.3 → STM32 + Ra-02（供电2.7-3.6V）+ SHT30","Ra-02发射电流约93mA@433MHz（接收12.15mA），模组规格要求电源峰值供电>200mA，3.3V轨在模组旁放10uF以上储能电容"],
  notes=["Ra-02走SPI接STM32，DIO0中断脚接主控EXTI，RESET接GPIO或按手册处理","Ra-02天线为IPEX座（弹簧天线是Ra-01），经IPEX转接线接433MHz天线，禁止无天线发射","SHT30走I2C（上拉4.7kΩ，ADDR接地=0x44不可悬空）接STM32，采集温湿度后经LoRa上报"],
  calcs=lambda:["链路预算按模组规格（非SX1278芯片指标）：发射最高+18dBm，接收灵敏度约-141dBm(SF12/BW125kHz)，理论链路裕量约159dB，空旷地数公里级（实际受天线与环境影响）",
                "占空比限制：433MHz频段注意当地法规与占空比要求，传感数据低频上报（如1次/分钟）",
                "天线阻抗50Ω，IPEX转接线与天线按433MHz选型并远离金属件"],
  layout=["天线远离电池与金属外壳，净空区不铺铜","射频走线短直，模组地焊盘多过孔","传感器远离稳压器热源"]),
 dict(pattern=r"降压|电源模块|电源板|dc-?dc|稳压.*模块|12v转5v|24v转|buck", title="DC-DC降压电源模块", supply_v=12.0, max_input_v=28.0, priority=10,
  keys=["mp1584","inductor","schottky","ecap","resistor","capacitor","terminal","led","fuse"],
  power_tree=["输入4.5-28V（极限30V）→ MP1584非同步降压（内部高边MOS+外部SS34续流）→ 输出0.8-25V可调（反馈电阻设定）","输入端保险丝+10uF陶瓷就近去耦+电解滤波，输出端22uF陶瓷+电解并联"],
  notes=["反馈分压设定输出电压；EN脚极限6V，输入>6V时不可直连VIN，悬空默认开启或经分压使能（阈值约1.5V）","BST经100nF电容接SW（不是接地），COMP经串联RC接地补偿（5V输出手册参考100kΩ+150pF），FREQ电阻接地设定开关频率","SS34续流（阴极接SW），功率电感15uH/饱和电流≥4A；LED指示输出电源状态；MP1584为NRND，新设计优先MP2338等在产料"],
  calcs=lambda:["输出电压 Vout=0.8×(1+R1/R2)（FB基准0.8V±3%）：要5V取R2=10kΩ、R1=52.5kΩ（取51kΩ得约4.9V）",
                "开关频率由FREQ电阻设定（100kHz-1.5MHz，RFREQ(kΩ)≈180000/f(kHz)^1.1）：取200kΩ≈500kHz；此时12V→5V、L=15uH纹波ΔIL=(12-5)×(5/12)/(15uH×500kHz)≈0.39A，电感峰值电流=负载+0.2A，饱和电流须留余量；高输入低输出时最小导通时间100ns限制最高频率",
                "续流二极管平均电流≈Iout×(1-D)：5V/2A输出时约1.17A，SS34(3A)可用但SMA封装发热明显，满载3A时约1.75A建议SS54/SMB封装或改同步降压；整机效率随输入/负载变化，满载须实测温升与纹波，不预设90%"],
  layout=["输入电容-芯片-电感-输出电容构成的功率环路面积最小","反馈走线远离电感与SW节点，单点接地","SW节点铜皮够用即可，过大增加EMI"]),
 dict(pattern=r"stm32|最小系统|单片机开发板|单片机最小", title="STM32最小系统板", supply_v=5.0, max_input_v=6.0, priority=85,
  keys=["typec","fuse","ams1117","stm32","crystal","button","header","resistor","capacitor","led"],
  power_tree=["Type-C 5V（CC1/CC2各经5.1kΩ下拉到GND）→ 自恢复保险丝 → AMS1117-3.3 → STM32 VDD/VDDA（供电2.0-3.6V）","SWD排针引出3V3/GND/SWDIO(PA13)/SWCLK(PA14)/NRST；GPIO排针引出常用引脚，5V容忍脚以数据手册引脚表为准"],
  notes=["HSE 8MHz晶振接OSC_IN/OSC_OUT，负载电容按晶振CL选12-22pF并靠近芯片；不用外部晶振时可改内部HSI但USB等外设精度受限","NRST经10kΩ上拉+100nF接地+复位按键；BOOT0经10kΩ下拉（跳线可拉高进串口下载），BOOT1(PB2)下拉，BOOT0=0从Flash启动","每个VDD脚就近100nF去耦，VDDA经磁珠/0Ω与3V3相连并加1uF+100nF；PC13 LED限流后指示，PC13驱动能力弱仅作指示"],
  calcs=lambda:["AMS1117压差约1.7V，主控典型电流约40mA时LDO功耗≈1.7×0.04≈0.07W，外接负载电流另计并核算温升",
                "晶振负载电容 CL=(C1×C2)/(C1+C2)+Cstray：CL=20pF、Cstray约5pF时C1=C2≈30pF为理论值，实际按晶振手册推荐值（常见12-22pF）选并预留调试",
                "BOOT模式：BOOT0=0从主Flash启动；BOOT0=1、BOOT1=0从系统存储器（串口下载）；BOOT0=1、BOOT1=1从内置SRAM"],
  layout=["晶振紧贴OSC引脚，下方不走高速线，负载电容地就近回主地","去耦电容贴近每个VDD脚，电源走线先电容后芯片","SWD与Type-C靠板边，丝印标清引脚名防接反"]),
]

# 连接关系（落图核对用）：描述性端点（器件+引脚名/功能），供 Agent/CLI Skill
# 在嘉立创EDA中连线时逐条核对；不是引脚级网表，落图时仍须回读库符号引脚核对。
CONNECTIONS = {
 "555呼吸灯板": [
  ("VBUS_5V", ["Type-C VBUS", "TP4056 VCC", "TP4056 CE"], "CC1/CC2各经5.1kΩ下拉到GND"),
  ("VBAT", ["TP4056 BAT", "锂电池正极", "DW01 VCC(经470Ω)", "负载正极"], "TP4056无过放保护，靠DW01+8205A"),
  ("BAT_NEG", ["锂电池负极", "8205A S1", "DW01 GND"], "电芯负极侧"),
  ("GND", ["Type-C GND/屏蔽", "TP4056 GND", "8205A S2", "ICM7555 GND", "AO3400源极"], "系统地（P-侧）"),
  ("PROG", ["TP4056 PROG", "1.2kΩ电阻到GND"], "设定充电电流约0.92A"),
  ("TIMING", ["ICM7555 2脚/6脚", "定时电容到GND", "47kΩ到7脚"], "7脚经10kΩ到VBAT"),
  ("OUT", ["ICM7555 3脚", "100Ω栅极电阻", "AO3400栅极"], "栅极另经10kΩ下拉到GND"),
  ("LED", ["VBAT", "限流电阻180Ω", "LED阳极", "LED阴极", "AO3400漏极"], "方波亮/灭闪烁，非渐变呼吸"),
 ],
 "USB转TTL串口小板": [
  ("VBUS", ["Type-C VBUS", "自恢复保险丝", "ESD VBUS脚"], "CC1/CC2各经5.1kΩ下拉到GND"),
  ("5V", ["保险丝输出", "CH340C VCC", "排针5V", "去耦电容到GND"], "5V模式TXD为5V电平"),
  ("USB_DP", ["Type-C DP1/DP2", "CH340C UD+", "ESD IO"], "正反插并接"),
  ("USB_DN", ["Type-C DN1/DN2", "CH340C UD-", "ESD IO"], "内置上拉，无串联电阻"),
  ("V3", ["CH340C V3", "0.1uF电容到GND"], "5V供电模式接法；3.3V模式改为V3与VCC相连"),
  ("TXD/RXD", ["CH340C TXD/RXD", "排针TXD/RXD"], "与目标板交叉连接"),
  ("DTR/RTS", ["CH340C DTR#/RTS#", "排针"], "自动下载控制，目标板侧需复位/BOOT电路"),
  ("GND", ["Type-C GND/屏蔽", "CH340C GND", "排针GND"], "NC空脚悬空"),
 ],
 "ESP32温湿度联网节点": [
  ("5V", ["Type-C VBUS", "AMS1117输入", "输入电容到GND"], "CC1/CC2各经5.1kΩ下拉到GND"),
  ("3V3", ["AMS1117输出", "ESP32 3V3", "SHT30 VDD", "I2C上拉电阻"], "模组旁470uF+100nF储能去耦"),
  ("I2C_SCL/SDA", ["ESP32 GPIO22/21", "SHT30 SCL/SDA"], "各经4.7kΩ上拉到3V3；SHT30 ADDR接地=0x44"),
  ("EN/BOOT", ["ESP32 EN(上拉+RC)", "复位按键", "GPIO0(BOOT按键)"], "strapping脚上电电平按模组手册"),
  ("GND", ["Type-C GND", "AMS1117 GND", "ESP32 GND", "SHT30 VSS/R脚"], "天线净空区禁铺铜走线"),
 ],
 "直流电机驱动板": [
  ("VM", ["电池/适配器正极", "DRV8833 VM", "AMS1117输入", "VM电解+陶瓷电容到GND"], "VM 2.7-10.8V，不可接12V系统"),
  ("3V3", ["AMS1117输出", "STM32 VDD/VDDA"], "每VDD脚就近100nF去耦"),
  ("MOTOR_A/B", ["DRV8833 AOUT1/AOUT2", "电机接口1", "BOUT1/BOUT2", "电机接口2"], "大电流走线≥1mm"),
  ("CTRL", ["STM32 GPIO", "DRV8833 xIN1/xIN2", "nSLEEP"], "一路PWM调速；nFAULT上拉后接GPIO"),
  ("VCP/VINT", ["DRV8833 VCP经10nF接VM", "VINT经2.2uF接地"], "VCP不是接地；VINT不外接负载"),
  ("ISEN", ["DRV8833 AISEN/BISEN", "检测电阻到GND"], "不用限流时直接接地"),
  ("GND", ["电池负极", "DRV8833 GND/散热焊盘", "STM32 GND"], "散热焊盘铺铜+过孔"),
 ],
 "继电器隔离控制板": [
  ("CTRL_IN", ["控制端信号", "限流电阻430Ω", "EL817原边阳极"], "原边阴极接控制端地"),
  ("GATE", ["EL817集电极接负载端5V", "发射极", "AO3400栅极", "10kΩ下拉到负载端地"], "射极跟随同相驱动"),
  ("COIL", ["负载端5V", "继电器线圈", "AO3400漏极", "SS14并联线圈"], "SS14阴极接5V侧续流"),
  ("CONTACT", ["继电器触点COM/NO", "接线端子", "被控负载"], "与低压区开槽隔离，爬电距离按负载电压"),
  ("GND_LOAD", ["负载端地", "AO3400源极", "LED指示支路"], "控制端地与负载端地隔离不共地"),
 ],
 "RS485通信小板": [
  ("5V/3V3", ["5V输入", "AMS1117输入", "3V3输出", "STM32 VDD", "SP3485 VCC"], "SP3485供电3.3V±5%"),
  ("UART", ["STM32 TX/RX", "SP3485 DI/RO"], "DE//RE并接由GPIO控制方向"),
  ("RS485_A", ["SP3485 A", "端子A", "330Ω上拉到3V3", "TVS"], "偏置定空闲态"),
  ("RS485_B", ["SP3485 B", "端子B", "330Ω下拉到GND", "TVS"], "A/B间预留120Ω终端跳线"),
  ("GND", ["端子GND", "SP3485 GND", "STM32 GND"], "长距离/异地总线评估隔离"),
 ],
 "LoRa远距离传感节点": [
  ("5V/3V3", ["Type-C VBUS", "AMS1117输入", "3V3输出", "STM32 VDD", "Ra-02 VCC", "SHT30 VDD"], "CC下拉5.1kΩ；3V3在模组旁储能"),
  ("SPI", ["STM32 SPI(SCK/MISO/MOSI/CS)", "Ra-02 SPI"], "DIO0接主控EXTI，RESET接GPIO"),
  ("I2C", ["STM32 I2C", "SHT30 SCL/SDA"], "4.7kΩ上拉；ADDR接地=0x44"),
  ("ANT", ["Ra-02 IPEX座", "433MHz天线"], "禁止无天线发射"),
  ("GND", ["Type-C GND", "STM32/Ra-02/SHT30 GND"], "天线净空不铺铜"),
 ],
 "DC-DC降压电源模块": [
  ("VIN", ["输入端子正极", "保险丝", "MP1584 VIN", "输入电容到GND"], "输入4.5-28V，极限30V"),
  ("SW", ["MP1584 SW", "SS34阴极", "功率电感一端", "BST电容100nF另一端"], "BST经100nF接SW不是接地"),
  ("VOUT", ["电感另一端", "输出端子正极", "输出电容到GND", "反馈分压R1", "LED指示支路"], "Vout=0.8×(1+R1/R2)"),
  ("FB", ["反馈分压R1/R2节点", "MP1584 FB"], "R2下端接地；走线远离SW/电感"),
  ("COMP/FREQ", ["MP1584 COMP经100kΩ+150pF串联接地", "FREQ经200kΩ接地"], "5V输出手册参考补偿"),
  ("EN", ["MP1584 EN", "悬空默认开启或分压使能网络"], "EN极限6V，输入>6V不可直连VIN"),
  ("GND", ["输入/输出端子负极", "SS34阳极", "MP1584 GND/散热焊盘"], "功率环路面积最小"),
 ],
 "STM32最小系统板": [
  ("5V/3V3", ["Type-C VBUS", "保险丝", "AMS1117输入", "3V3输出", "STM32 VDD/VDDA", "排针3V3"], "CC1/CC2各经5.1kΩ下拉到GND"),
  ("HSE", ["STM32 OSC_IN/OSC_OUT", "8MHz晶振", "负载电容各到GND"], "负载电容按晶振CL选12-22pF"),
  ("NRST", ["STM32 NRST", "10kΩ上拉到3V3", "100nF到GND", "复位按键到GND"], "RC延时防误复位"),
  ("BOOT", ["STM32 BOOT0经10kΩ下拉到GND(可跳线拉高)", "BOOT1(PB2)下拉"], "BOOT0=0从Flash启动"),
  ("SWD", ["STM32 PA13/SWDIO", "PA14/SWCLK", "排针SWD"], "另引出3V3/GND/NRST"),
  ("GND", ["Type-C GND", "STM32 VSS/VSSA", "AMS1117 GND", "排针GND"], "每VDD脚就近100nF去耦"),
 ],
}


CLARIFY = ["供电方式？（Type-C 5V / 锂电池 / 12V适配器 / 其他）",
           "主控或核心功能？（无主控纯电路 / ESP32 / STM32 / 其他）",
           "接口与负载？（传感器、电机、继电器、通信接口等）",
           "尺寸与成本约束？（板子大小、目标BOM预算）",
           "使用环境？（室内/户外、是否市电相关——市电须专业安规设计）"]

def _assign_refs(parts):
    """位号唯一化：同前缀按数量分配区间，如 U1/U2、R1-R8、C1-C8、C9-C10。"""
    counters, out = {}, []
    for part in parts:
        prefix = re.match(r"[A-Za-z]+", part.ref).group(0)
        start = counters.get(prefix, 0) + 1
        end = start + part.qty - 1
        counters[prefix] = end
        ref = f"{prefix}{start}" if part.qty == 1 else f"{prefix}{start}-{prefix}{end}"
        out.append(dc_replace(part, ref=ref))
    return out

_CN_DIGITS = {"零":0,"一":1,"二":2,"两":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9}
def _parse_cn_number(s: str):
    """中文数字（千以内）-> 数值，如 九/十八/二十四/三百八十/一千；无法解析返回 None。"""
    if not s or any(c not in _CN_DIGITS and c not in "十百千" for c in s):
        return None
    total, num = 0, 0
    for c in s:
        if c in _CN_DIGITS:
            num = _CN_DIGITS[c]
        else:
            unit = {"十":10,"百":100,"千":1000}[c]
            total += (num or 1) * unit
            num = 0
    return total + num

def _cn_values(req: str, unit: str) -> list:
    """中文数字+单位，含小数写法：二十四伏 / 三点三伏 / 一点五安。"""
    out = []
    for m in re.finditer(r"([零一二两三四五六七八九十百千]+)(?:点([零一二三四五六七八九]+))?\s*" + unit, req):
        whole = _parse_cn_number(m.group(1))
        if whole is None:
            continue
        if m.group(2):
            frac = "".join(str(_CN_DIGITS[c]) for c in m.group(2))
            out.append(float(f"{whole}.{frac}"))
        else:
            out.append(whole)
    return out

def _range_values(req: str, unit_pattern: str) -> list:
    """区间写法两端都取：9-24V / 9~24伏 / 9至24V，最大值参与超限判定。"""
    out = []
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:[-~～—–]|至|到)\s*(\d+(?:\.\d+)?)\s*" + unit_pattern, req, re.I):
        out += [float(m.group(1)), float(m.group(2))]
    return out

_NEG_BEFORE = re.compile(
    r"(?:千万不要|千万别|请不要|请勿|不要|不用|无需|无须|不需|不需要|不含|不做|不想要|不想用|"
    r"不打算用|没打算用|不考虑|不用考虑|不使用|不采用|不加|别用|别加|不带|没有|没必要|禁止|"
    r"避免|去掉|排除|跳过|省略|省去|取消|拒绝|勿|别|非|"
    r"without(?:\s+(?:using|a|an|the))?|skip(?:\s+(?:the|a|an))?|"
    r"omit(?:\s+(?:the|a|an))?|exclude(?:\s+(?:the|a|an))?|no|not)"
    r"\s*(?:用到|使用|用|带|加|做|要|考虑)?\s*$", re.I)
_NEG_AFTER = re.compile(
    r"^\s*(?:这块|这个|这一块|该功能|功能|模块)?\s*(?:就|先)?\s*"
    r"(?:免了吧|免了|免谈|不用了|不要了|就别要了|别要了|别要|就先不加了|先不加了|不加了|"
    r"去掉吧|去掉|不需要|不用考虑|可以省略|省略掉|省略|算了|"
    r"不要(?=$|[，。；,.;\s了啦])|不用(?=$|[，。；,.;\s了啦])|别用|不行|pass|skip|omit|"
    r"is\s+not\s+(?:needed|required)|isn'?t\s+(?:needed|required)|not\s+(?:needed|required))",
    re.I)

# 高危警告分类：制造类导出（bom-csv/netlist/schematic-json）默认阻断，
# 须用户显式 --acknowledge-safety-warnings 后才导出，并生成醒目警告文件。
_CRITICAL_MARKERS = (
    "市电/高压", "市电电器", "磷酸铁锂不适用", "串联锂电池",
    "电压不匹配", "低压输入", "功耗超限", "电流超限", "频段不匹配",
    "升压需求不适用", "涉及锂电池", "禁止直接套用",
)

def safety_gate(warnings: list) -> dict:
    critical = [w for w in warnings if any(m in w for m in _CRITICAL_MARKERS)]
    level = "blocked" if critical else ("caution" if warnings else "none")
    return {
        "level": level,
        "critical_warnings": critical,
        "manufacturing_export": (
            "默认阻断：须显式加 --acknowledge-safety-warnings 确认已阅读警告后才导出，"
            "且导出文件内嵌警告、旁置 SAFETY-WARNING 醒目警告文件"
            if critical else "允许导出（警告仍内嵌导出文件）"),
    }

def safety_warning_text(r: dict) -> str:
    gate = r.get("safety_gate") or safety_gate(r.get("warnings", []))
    bar = "!" * 72
    lines = [bar, "!!  安全警告 / SAFETY WARNING — 导出前必须阅读  !!", bar, "",
             f"需求：{r.get('requirement', '')}",
             f"规划标题：{r.get('title', '')}",
             f"安全等级：{gate['level']}",
             f"制造类导出策略：{gate['manufacturing_export']}", "",
             "警告明细："]
    lines += [f"  - {w}" for w in r.get("warnings", [])] or ["  - （无）"]
    lines += ["",
              "处置要求：",
              "  1. 高压/市电部分不得按本规划直接打板，须专业人员设计与安规评估。",
              "  2. 锂电充电/保护与电芯化学体系、串并联方式不符时禁止套用模板。",
              "  3. 电压/电流/功耗超限须先改选型与热设计，再重新规划导出。",
              "  4. 本文件须与导出文件一同保存/传递，不得只转发 BOM/网表而丢弃警告。",
              "", bar]
    return "\n".join(lines) + "\n"

def _template_matches(tpl: dict, text: str) -> bool:
    """模板命中且未被紧邻否定词否定：「不用继电器」「继电器不要」「without relay」
    不选继电器模板；否定只作用于紧邻的命中，不吞掉同句其余功能
    （「不用继电器的ESP32节点」仍选 ESP32）。"""
    for m in re.finditer(tpl["pattern"], text, re.I):
        if _NEG_BEFORE.search(text[:m.start()]) or _NEG_AFTER.search(text[m.end():]):
            continue
        return True
    return False

_E24_BASE = [1.0,1.1,1.2,1.3,1.5,1.6,1.8,2.0,2.2,2.4,2.7,3.0,
             3.3,3.6,3.9,4.3,4.7,5.1,5.6,6.2,6.8,7.5,8.2,9.1]
def _nearest_e24(value: float) -> float:
    """就近取 E24 标称阻值（与目标的相对误差最小）。"""
    cands = [b * 10**k for k in range(-2, 8) for b in _E24_BASE]
    return min(cands, key=lambda c: abs(c - value) / value)

def _count_before(req: str, suffix: str):
    """解析「四路/双路/单路/10个LED/十个LED」类数量，未指定返回 None。"""
    m = re.search(r"(单|双|两|\d+|[零一二两三四五六七八九十]+)\s*" + suffix, req, re.I)
    if not m:
        return None
    token = m.group(1)
    if token == "单":
        return 1
    if token in ("双", "两"):
        return 2
    if token.isdigit():
        return int(token)
    return _parse_cn_number(token)

def _feedback_pair(vout: float):
    """反馈分压 E24 配对搜索：R1/R2 都取标称值、R2 在 3.3k-22k 内，
    以输出偏差最小为准（只固定 R2=10k 时 12V 输出偏差可达 6.7%）。"""
    best = None
    for r2 in [b * 10**k for k in (3, 4) for b in _E24_BASE if 3300 <= b * 10**k <= 22000]:
        for r1 in [b * 10**k for k in (3, 4, 5) for b in _E24_BASE]:
            actual = 0.8 * (1 + r1 / r2)
            err = abs(actual - vout) / vout + 0.0005 * abs(r2 - 10000) / 10000
            if best is None or err < best[0]:
                best = (err, r1, r2, actual)
    return best[1], best[2], best[3]

def _count_any(req: str, suffix: str, after_prefix: str, unit: str):
    """数量两种语序都认：「四路继电器」与「继电器4路」。"""
    n = _count_before(req, suffix)
    if n:
        return n
    m = re.search(after_prefix + r"\s*(单|双|两|\d+|[零一二两三四五六七八九十]+)\s*" + unit, req, re.I)
    if not m:
        return None
    token = m.group(1)
    return 1 if token == "单" else 2 if token in ("双", "两") else \
        int(token) if token.isdigit() else _parse_cn_number(token)

def _mentioned(req: str, pattern: str) -> bool:
    """配件提及判定（带紧邻否定过滤：「不要OLED」不加屏）。"""
    return _template_matches({"pattern": pattern}, req)

def _apply_online(part_dicts, online_price, fetcher):
    """在线核价（单模板与综合板共用）：只读公开页，失败回退估算，不重试不绕验证。"""
    online = {"attempted": bool(online_price), "checked_at": None,
              "source": "立创商城公开商品页 JSON-LD（item.szlcsc.com，无需登录）",
              "ok_count": 0, "fallback_count": 0, "bom_total_mixed_cny": None,
              "note": "未启用在线核价：价格为估算区间（--online-price 可选核价）"}
    if online_price:
        fetch = fetcher or fetch_online_price
        checked_at = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
        online["checked_at"] = checked_at
        mixed = 0.0
        for pd in part_dicts:
            src = ONLINE_SOURCES.get(pd["name"])
            if not src:
                pd["online_price_status"] = "未映射公开商品页，保留估算"
                mixed += pd["subtotal_cny"]
                continue
            pd.update(online_model=src["model"], online_lcsc_code=src["lcsc_code"],
                      online_price_url=src["url"], online_price_checked_at=checked_at)
            try:
                got = fetch(src)
                pd.update(online_price_cny=got["price_cny"],
                          online_availability=got.get("availability", ""),
                          online_price_status="ok（立创商城公开页价"
                          + (f"，库存状态:{got['availability']}" if got.get("availability") else "")
                          + "，下单前仍须人工核库存/阶梯价）")
                online["ok_count"] += 1
                mixed += round(pd["qty"] * got["price_cny"], 2)
            except Exception as e:  # 网络/验证/解析失败一律回退，不重试、不绕验证
                pd["online_price_status"] = f"核价失败已回退估算：{type(e).__name__}: {e}"
                online["fallback_count"] += 1
                mixed += pd["subtotal_cny"]
        online["bom_total_mixed_cny"] = round(mixed, 2)
        online["note"] = (f"在线核价 {online['ok_count']} 件成功、{online['fallback_count']} 件回退估算；"
                          "混合总价=已核价器件公开页价+其余器件估算中值，非整单报价")
    return online

def plan(requirement: str, online_price: bool = False, fetcher=None, boards: int = 1,
         _force_title: str = None) -> dict:
    """fetcher(source)->dict 仅供离线测试注入；默认用 fetch_online_price 真实请求。
    _force_title 仅供综合板合并时逐模板展开，外部勿用。"""
    warnings, questions = [], []
    # 全角数字/字母归一（２４Ｖ -> 24V，只动字母数字不动中文标点）；
    # 截断先于一切解析，模板/电压/警告口径一致，requirement 回显同为截断后文本，
    # 不出现「警告来自已截掉的尾巴」。
    req = (requirement or "").translate(str.maketrans(
        "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
        "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"))
    if len(req) > 2000:
        warnings.append("需求文本过长：已截取前2000字解析，请精简需求后重新规划")
        req = req[:2000]
    req_num = re.sub(r"(?<=\d),(?=\d)", "", req)  # 5,000mA -> 5000mA
    match_text = req
    matched = [t for t in sorted(TEMPLATES, key=lambda t: t["priority"])
               if _template_matches(t, match_text)]
    # LoRa传感节点自带温湿度采集：仅因"温湿度"命中的ESP32模板不算多功能冲突
    if any(t["title"].startswith("LoRa") for t in matched):
        matched = [t for t in matched if not (t["title"].startswith("ESP32")
                   and not re.search(r"esp32|物联网|iot", match_text, re.I))]
    # STM32最小系统仅因提及主控型号命中、且已有具体功能模板时不算多功能冲突
    if len(matched) > 1:
        matched = [t for t in matched if not (t["title"].startswith("STM32")
                   and not re.search(r"最小系统|开发板", match_text, re.I))]
    if _force_title is not None:
        matched = [t for t in TEMPLATES if t["title"] == _force_title]
    elif len(matched) > 1:
        # 多功能需求做综合板合并（共享器件去重、电源/引脚整合核查），
        # 不再只展开第一个模板、静默丢弃其余功能。
        return _compose(requirement, matched, online_price, fetcher, boards)
    tpl = matched[0] if matched else None
    if tpl:
        title, parts = tpl["title"], [CATALOG[k] for k in tpl["keys"]]
        notes, power_tree, layout, calcs = tpl["notes"], tpl["power_tree"], tpl["layout"], tpl["calcs"]()
    else:
        title = "通用小板（需求未匹配模板）"
        parts = [CATALOG[k] for k in ["typec","resistor","capacitor","header"]]
        notes = ["未匹配到内置模板：以下仅通用占位，不可直接打板"]
        power_tree, layout, calcs = ["待需求明确后规划"], ["待需求明确后规划"], []
        questions = CLARIFY
    # 参数化定制：需求里明确写了的参数（电压变换/通道数/LED数/充电电流/配件）
    # 必须落实到选型数量、计算与 BOM，禁止静默套用模板默认值。
    parts = [dc_replace(p) for p in parts]
    notes, power_tree, layout, calcs = list(notes), list(power_tree), list(layout), list(calcs)
    parameters, adaptations, extra_connections = {}, [], []
    def _part(name):
        return next((p for p in parts if p.name == name), None)
    def _scale(name, qty):
        p = _part(name)
        if p:
            p.qty = qty
    if tpl and title.startswith("DC-DC"):
        pair = re.search(r"(\d+(?:\.\d+)?)\s*[vV伏]?\s*(?:转|变|降到|降至|降|→|->)\s*"
                         r"(\d+(?:\.\d+)?)\s*[vV伏]", req_num)
        if not pair:
            vin_m = re.search(r"输入\s*(\d+(?:\.\d+)?)\s*[vV伏]", req_num)
            vout_m = re.search(r"输出\s*(\d+(?:\.\d+)?)\s*[vV伏]", req_num)
            if vin_m and vout_m:
                pair = type("M", (), {"group": lambda self, i, a=vin_m, b=vout_m:
                                      a.group(1) if i == 1 else b.group(1)})()
        iout_m = re.search(r"(?:输出|负载)?\s*(\d+(?:\.\d+)?)\s*[aA](?![a-zA-Z])", req_num)
        if pair:
            vin, vout = float(pair.group(1)), float(pair.group(2))
            parameters.update(input_v=vin, output_v=vout)
            if vout >= vin:
                adaptations.append(f"需求为{vin:g}V转{vout:g}V（升压），降压模板反馈计算不适用，已警告改拓扑")
            elif not 0.8 <= vout <= 25:
                warnings.append(f"电压不匹配风险：输出{vout:g}V超出MP1584可调范围0.8-25V，须换拓扑/器件")
                adaptations.append(f"输出{vout:g}V超出模板范围，未套用5V反馈计算")
            else:
                r1, r2, actual = _feedback_pair(vout)
                duty = vout / vin
                ripple = (vin - vout) * duty / (15e-6 * 500e3)
                calcs[0] = (f"按需求{vin:g}V转{vout:g}V定制：Vout=0.8×(1+R1/R2)，取"
                            f"R1={r1/1000:g}kΩ/R2={r2/1000:g}kΩ（E24配对）→ 实际输出约{actual:.2f}V"
                            f"（与目标偏差{abs(actual-vout)/vout*100:.1f}%，FB基准0.8V±3%另计）")
                calcs[1] = (f"开关频率取200kΩ≈500kHz；{vin:g}V→{vout:g}V、L=15uH时电感纹波"
                            f"ΔIL=({vin:g}-{vout:g})×({vout:g}/{vin:g})/(15uH×500kHz)≈{ripple:.2f}A，"
                            "电感峰值电流=负载电流+纹波/2，饱和电流须留余量")
                power_tree[0] = (f"输入{vin:g}V → MP1584非同步降压（内部高边MOS+外部SS34续流）"
                                 f"→ 输出约{actual:.2f}V（反馈R1={r1/1000:g}kΩ/R2={r2/1000:g}kΩ设定）")
                adaptations.append(f"电压变换{vin:g}V→{vout:g}V：反馈电阻按E24配对选R1={r1/1000:g}kΩ/R2={r2/1000:g}kΩ，"
                                   f"实际输出约{actual:.2f}V，纹波与电源树同步重算")
                if iout_m:
                    iout = float(iout_m.group(1))
                    parameters["output_a"] = iout
                    diode_avg = iout * (1 - duty)
                    calcs.append(f"按需求输出{iout:g}A定制：续流二极管平均电流≈{iout:g}×(1-{duty:.2f})"
                                 f"≈{diode_avg:.2f}A，SS34(3A/SMA)须核算温升，接近满载改SS54/SMB或同步降压；"
                                 f"输入电流按效率85%粗估约{vout*iout/(vin*0.85):.2f}A（仅选保险丝量级，效率须实测）")
                    adaptations.append(f"输出电流{iout:g}A：续流二极管与输入保险丝按实际电流核算")
    if tpl and title.startswith("继电器"):
        n = _count_any(req, r"(?:路|通道)\s*(?:继电器|隔离控制|控制板|输出)", r"继电器", r"(?:路|通道)")
        if n:
            if n > 16:
                warnings.append(f"电流超限风险：{n}路继电器超出模板范围（上限16路），已按16路规划，更多路须分组供电与驱动")
                n = 16
            parameters["relay_channels"] = n
            if n != 1:
                for name in ("继电器 SRD-05VDC", "EL817", "SS14", "AO3400", "LED", "接线端子"):
                    _scale(name, n)
                r = _part("电阻")
                if r: r.qty = 4 + 4 * n
                notes.append(f"按{n}路定制：每路独立光耦+MOSFET+续流二极管+指示LED，"
                             f"线圈总电流约{70*n}mA@5V，5V电源须按此加余量选型，触点侧各路隔离间距逐路核对")
                adaptations.append(f"继电器{n}路：继电器/光耦/续流/MOSFET/LED/端子数量与BOM按{n}路缩放，"
                                   f"线圈总电流约{70*n}mA")
    if tpl and title.startswith("直流电机"):
        n = _count_any(req, r"路\s*(?:直流)?(?:电机|马达|驱动)", r"(?:电机|马达)", r"路")
        if n:
            if n > 8:
                warnings.append(f"电流超限风险：{n}路电机超出模板范围（上限8路），已按8路规划")
                n = 8
            parameters["motor_channels"] = n
            chips = (n + 1) // 2
            _scale("DRV8833", chips)
            _scale("直流减速电机接口", n)
            if n == 1:
                notes.append("单路定制：DRV8833双路可并联驱动1个电机（约3A RMS，须按手册并联接法与限流），或只用一路、另一路输入接地")
                adaptations.append("电机单路：接口数量改1，并注明双路并联选项")
            elif n != 2:
                notes.append(f"按{n}路定制：需{chips}颗DRV8833（每颗双路），主控PWM/GPIO数量与电源载流逐路核算，堵转电流叠加须限流")
                adaptations.append(f"电机{n}路：DRV8833数量改{chips}颗、接口{n}个，BOM同步缩放")
    if tpl and title.startswith("RS485"):
        n = _count_any(req, r"路\s*(?:RS485|485|modbus)", r"(?:RS485|485)", r"路")
        if n and n != 1:
            if n > 8:
                warnings.append(f"电流超限风险：{n}路RS485超出模板范围（上限8路），已按8路规划")
                n = 8
            parameters["rs485_channels"] = n
            for name in ("SP3485", "SMBJ6.5CA", "接线端子"):
                _scale(name, n)
            notes.append(f"按{n}路定制：每路独立SP3485+TVS+端子，偏置330Ω与120Ω终端逐路独立（终端仅总线两端焊）；"
                         f"主控需{n}组UART与方向控制GPIO，不足时加串口扩展并核算波特率")
            adaptations.append(f"RS485 {n}路：收发器/TVS/端子数量与BOM按{n}路缩放")
    if tpl and title.startswith("555"):
        n = _count_any(req, r"(?:个|颗|只)\s*(?:LED|灯珠)", r"(?:LED|灯珠)", r"(?:个|颗|只)")
        if n:
            if n > 100:
                warnings.append(f"电流超限风险：{n}个LED超出模板范围（上限100个），已按100个规划")
                n = 100
            parameters["led_count"] = n
            if n != 1:
                _scale("LED", n)
                r = _part("电阻")
                if r: r.qty = max(r.qty, n + 4)
                calcs.append(f"按{n}个LED定制：每颗LED独立串180Ω限流后并联（禁止多颗共用一颗限流电阻，均流差），"
                             f"总电流约{10*n}mA@3.7V，AO3400与电池放电能力按此核算；串联接法须升压，不在本模板内")
                adaptations.append(f"LED {n}颗：数量/限流电阻/总电流（约{10*n}mA）同步缩放")
        chg = (re.search(r"充电电流\s*(\d+(?:\.\d+)?)\s*(mA|A)(?![a-zA-Z])", req_num)
               or re.search(r"(\d+(?:\.\d+)?)\s*(mA|A)(?![a-zA-Z])\s*充电", req_num))
        if chg:
            ma = float(chg.group(1)) * (1000 if chg.group(2) == "A" else 1)
            parameters["charge_current_ma"] = ma
            if ma > 1000:
                warnings.append(f"电流超限风险：充电电流{ma:.0f}mA超过TP4056上限1A，须换充电芯片或降流")
                adaptations.append(f"充电电流{ma:.0f}mA超TP4056上限，未套用默认1.2kΩ，已警告")
            elif ma > 0:
                rprog = _nearest_e24(1100 / ma)  # kΩ
                actual_ma = 1100 / rprog
                calcs.append(f"按需求充电电流{ma:.0f}mA定制：Rprog=1100/Ibat≈{1100/ma:.2f}kΩ，"
                             f"取E24标称{rprog:g}kΩ → 实际约{actual_ma:.0f}mA（须≤电芯允许充电电流，常按≤1C）")
                adaptations.append(f"充电电流{ma:.0f}mA：PROG电阻改{rprog:g}kΩ（实际约{actual_ma:.0f}mA）")
    if tpl and _mentioned(req, r"oled|显示屏|液晶屏|lcd"):
        if "stm32" in tpl["keys"] or "esp32" in tpl["keys"]:
            parts.append(dc_replace(CATALOG["oled"]))
            parameters["oled"] = True
            notes.append("OLED(SSD1306)走I2C（地址0x3C，与SHT30的0x44不冲突），SCL/SDA与传感器共用总线时上拉只保留一组4.7kΩ；模块排针丝印VCC/GND顺序各家不一，下单前核对")
            extra_connections.append({"net": "I2C_OLED", "endpoints": ["主控I2C SCL/SDA", "OLED SCL/SDA"],
                                      "note": "地址0x3C；上拉只保留一组"})
            adaptations.append("配件OLED显示屏：已加入BOM（SSD1306 I2C）与连接关系")
        else:
            warnings.append("需求含显示屏但本模板无主控：OLED须主控驱动，已警告未加入BOM，请改带主控模板")
    if tpl and _mentioned(req, r"蜂鸣器|buzzer"):
        if "stm32" in tpl["keys"] or "esp32" in tpl["keys"]:
            parts.append(dc_replace(CATALOG["buzzer"]))
            parts.append(dc_replace(CATALOG["mosfet"]))
            parts.append(dc_replace(CATALOG["diode"]))
            parameters["buzzer"] = True
            notes.append("有源蜂鸣器经AO3400低边驱动（GPIO不直驱，电流约30mA），蜂鸣器两端并联SS14续流，栅极串100Ω并下拉防误响")
            extra_connections.append({"net": "BUZZER", "endpoints": ["主控GPIO", "100Ω栅极电阻", "AO3400栅极"],
                                      "note": "蜂鸣器接3V3与AO3400漏极之间，SS14并联续流"})
            adaptations.append("配件蜂鸣器：已加入BOM（蜂鸣器+AO3400驱动+SS14续流）与连接关系")
        else:
            warnings.append("需求含蜂鸣器但本模板无主控驱动：已警告未加入BOM，请确认驱动方式")
    parts = _assign_refs(parts)
    if len(req.strip()) < 8:
        questions = questions or CLARIFY
        warnings.append("需求描述过于简略：请先回答追问清单再规划，避免选错器件")
    if re.search(r"锂|lithium|li-?ion|18650|21700", req, re.I) and (
            not re.search(r"充电|type-?c|charg", req, re.I)
            or not (tpl and "tp4056" in tpl["keys"])):
        warnings.append("涉及锂电池：须确认充电管理与保护电路（本模板未含充电/保护时须另行设计）")
    volts_pre = ([float(m.group(1)) for m in re.finditer(
                      r"(\d+(?:\.\d+)?)\s*(?:[vV](?:DC|AC)?(?![a-zA-Z])|伏特|伏)(?!\s*AC)", req_num)]
                 + [float(m.group(1)) * 1000 for m in re.finditer(r"(\d+(?:\.\d+)?)\s*[kK][vV]", req_num)]
                 + [float(m.group(1)) / 1000 for m in re.finditer(r"(\d+(?:\.\d+)?)\s*m[vV](?![a-zA-Z])", req_num)]
                 + _range_values(req_num, r"(?:[vV](?![a-zA-Z])|伏特|伏)")
                 + _cn_values(req, r"(?:伏特|伏)"))
    if re.search(r"220|380|市电|高压|强电|家用电|插座|墙插|电网|mains|high voltage|\d+(?:\.\d+)?\s*V\s*AC|"
                 r"\bAC\s*\d+(?:\.\d+)?\s*V?\b|\d+(?:\.\d+)?\s*(?:伏特|伏)\s*交流|交流电", req, re.I) \
            or (volts_pre and max(volts_pre) > 60):
        warnings.append("涉及市电/高压：本工具不做高压设计，须由专业人员设计并做安规评估")
    elif tpl and tpl["title"].startswith("继电器") and re.search(
            r"电灯|台灯|吊灯|吸顶灯|灯具|插座|家电|空调|热水器|电饭煲|电饭锅|电热水壶|热水壶|"
            r"微波炉|电暖器|取暖器|洗衣机|冰箱|油烟机|电磁炉|电动车|烤箱|洗碗机|净水器|"
            r"电动门|卷帘门", req):
        warnings.append("被控负载可能是市电电器：请确认负载电压与电流，市电侧须做隔离与安规评估，触点按感性负载降额")
    # 电压数值：排除 250VAC 这类触点额定（由高压警告覆盖，不算供电电压）
    volts = volts_pre
    if tpl and volts and max(volts) > tpl["max_input_v"]:
        warnings.append(f"电压不匹配风险：需求提到{max(volts):.0f}V，本模板按最高约{tpl['max_input_v']:.0f}V输入设计，须确认降压/隔离方案后再打板")
    watts = ([float(w) for w in re.findall(r"(\d+(?:\.\d+)?)\s*(?:[wW](?![a-zA-Z])|瓦特|瓦)", req_num)]
             + [float(w) * 1000 for w in re.findall(
                 r"(\d+(?:\.\d+)?)\s*(?:[kK][wW]|千瓦)", req_num)]
             + _cn_values(req, r"(?:瓦特|瓦)")
             + [v * 1000 for v in _cn_values(req, r"千瓦")])
    # 安时/mAh 是容量不是电流，不得误报电流超限
    amps = [float(a) for a in re.findall(
        r"(\d+(?:\.\d+)?)\s*(?:[aA](?![a-zA-Z])|安培|安(?!时))", req_num)]
    amps += [float(a)/1000 for a in re.findall(r"(\d+(?:\.\d+)?)\s*(?:mA(?![hH])|毫安(?!时))", req_num)]
    amps += _range_values(req_num, r"(?:[aA](?![a-zA-Z])|安培|安(?!时))")
    amps += _cn_values(req, r"(?:安培|安(?!时))")
    est_ma = sum(p.current_ma * p.qty for p in parts)
    if watts and max(watts) > 30:
        warnings.append(f"功耗超限风险：需求功率{max(watts):.0f}W超出小板模板范围，须做热设计与载流核算")
    if amps and max(amps) > 3 and "触点" not in req:
        warnings.append(f"电流超限风险：需求电流{max(amps):.1f}A超出模板器件额定（驱动/降压多为≤3A），须换大功率器件并加宽走线")
    # 模板参数盲区：选型与需求参数不符时必须警告，不能静默套用
    if re.search(r"磷酸铁锂|铁锂|lifepo4|\blfp\b", req, re.I):
        warnings.append("磷酸铁锂不适用本模板充电/保护：TP4056浮充4.2V、DW01过充保护4.30V，"
                        "而磷酸铁锂满充约3.65V，禁止直接套用，须换磷酸铁锂专用充电与保护电路")
    _serial_li = re.search(
        r"(?:两节|二节|三节|四节|\d+\s*节|两串|三串|四串|\d+\s*串|\d+\s*[sS](?![a-zA-Z])|串联)"
        r".{0,8}(?:锂|18650|21700)|(?:锂|18650|21700).{0,8}(?:串联|\d+\s*串|\d+\s*[sS](?![a-zA-Z]))",
        req, re.I)
    if tpl and "tp4056" in tpl["keys"] and _serial_li:
        warnings.append("串联锂电池不适用TP4056：TP4056仅单节充电，串联电芯须均衡充电与串联保护，禁止直接套用")
    elif _serial_li:
        warnings.append("串联锂电池风险：串联电芯须均衡充电、串联保护与按串联电压核算供电范围，"
                        "不得按单节锂电模板直接套用")
    if tpl and tpl["title"].startswith("LoRa"):
        freqs = ([float(f) for f in re.findall(r"(\d+(?:\.\d+)?)\s*(?:MHz|兆赫兹|兆赫|兆)", req_num, re.I)]
                 + [float(f) * 1000 for f in re.findall(r"(\d+(?:\.\d+)?)\s*GHz", req_num, re.I)]
                 + [float(f) for f in re.findall(r"(\d+(?:\.\d+)?)\s*M(?![a-zA-Z])", req_num)
                    if 300 <= float(f) <= 3000]  # 868M/433M 简写（LoRa语境）
                 + _cn_values(req, r"(?:兆赫兹|兆赫|兆)"))
        for f in freqs:
            if f < 410 or f > 525:
                warnings.append(f"频段不匹配风险：需求{f:.0f}MHz超出Ra-02(SX1278)410-525MHz范围，"
                                "须换对应频段模组（如868/915MHz用SX1276类）与天线，并核对当地法规")
            elif abs(f - 433) > 1:  # 433.92MHz 等433频段标称写法不误报
                warnings.append(f"频段参数风险：需求{f:.0f}MHz在Ra-02范围内，但模板天线为433MHz，"
                                "须按实际频段选天线并核对当地法规与占空比")
    _boost_pair = re.search(r"(\d+(?:\.\d+)?)\s*[vV伏]?\s*(?:转|变|升到|升至|升)\s*(\d+(?:\.\d+)?)\s*[vV伏]", req_num)
    if (tpl is None or tpl["title"].startswith("DC-DC")) and (
            re.search(r"升压|boost", req, re.I)
            or (_boost_pair and float(_boost_pair.group(2)) > float(_boost_pair.group(1)))):
        warnings.append("升压需求不适用降压模板：MP1584为降压拓扑不能升压，须改升压（Boost）拓扑重新选型")
    if tpl and "ams1117" in tpl["keys"]:
        low_in = ([float(m.group(1)) for m in re.finditer(
            r"(\d+(?:\.\d+)?)\s*(?:[vV](?:DC|AC)?|伏特|伏)\s*(?:供电|输入|电源)", req_num)]
            + [float(m.group(1)) / 1000 for m in re.finditer(
                r"(\d+(?:\.\d+)?)\s*m[vV]\s*(?:供电|输入|电源)", req_num)]
            + _cn_values(req, r"(?:伏特|伏)\s*(?:供电|输入|电源)"))
        if low_in and max(low_in) <= 3.6:
            warnings.append(f"低压输入风险：需求以{max(low_in):.1f}V供电，但AMS1117-3.3要求输入≥4.6V，"
                            "须绕过LDO直供3.3V轨并确认电源供电能力（ESP32须≥500mA）")
    total = round(sum(p.subtotal for p in parts), 2)
    total_lo = round(sum(p.qty*p.price_low for p in parts), 2)
    total_hi = round(sum(p.qty*p.price_high for p in parts), 2)
    part_dicts = [asdict(p) | {"unit_price_cny": p.unit_price_cny, "subtotal_cny": p.subtotal}
                  for p in parts]
    online = _apply_online(part_dicts, online_price, fetcher)
    if not isinstance(boards, int) or isinstance(boards, bool) or not 1 <= boards <= 10000:
        raise ValueError("boards 须为 1-10000 的整数（打样/批量块数）")
    connections = [{"net": n, "endpoints": e, "note": note}
                   for n, e, note in CONNECTIONS.get(title, [])] + extra_connections
    return {"requirement": req, "title": title, "boards": boards,
            "bom_total_boards_cny_estimate": round(total * boards, 2),
            "bom_total_boards_range_cny": [round(total_lo * boards, 2),
                                            round(total_hi * boards, 2)],
            "connections": connections,
            "parameters": parameters, "adaptations": adaptations,
            "parts": part_dicts, "online_price": online,
            "bom_total_cny_estimate": total, "bom_total_range_cny": [total_lo, total_hi],
            "estimated_current_ma": est_ma,
            "power_tree": power_tree, "schematic_notes": notes, "key_calculations": calcs,
            "pcb_layout_notes": layout,
            "manufacturing_checklist": [
              "原理图 ERC 无报错，网络命名一致（GND/电源网络完整）",
              "PCB DRC 通过：线宽/间距满足嘉立创工艺能力，板边距≥0.3mm",
              "丝印不压焊盘，极性器件（LED/电解/二极管）方向标注清晰",
              "导出 Gerber + 钻孔文件，BOM 与坐标文件（SMT 时）齐全",
              "下单前在立创商城核对器件库存与实时价格（本估算非报价）",
              "首版建议打样 5 片验证，再决定批量"],
            "clarifying_questions": questions, "warnings": warnings,
            "safety_gate": safety_gate(warnings),
            "limitations": ["不生成 .eprj3 工程文件；可导出 bom-csv/netlist(仅元件段)/schematic-json(nets为空) 交给嘉立创EDA CLI Skill 与桌面客户端落图连线",
                            "价格为数量级估算区间，非实时报价",
                            "关键器件参数已按公开datasheet核对（见docs/器件参数核对表.md），但克隆料/分档料参数有差异，下单前核对具体料号手册；量产前须实测温升、纹波与EMC"]}

# 综合板合并：多功能需求（如 ESP32+继电器+OLED）逐模板展开后合并，
# 共享器件去重、通用件数量相加、电源域与引脚整合核查，不丢弃任何功能。
_COMPOSE_RANK = {"ESP32": 0, "STM32": 1, "LoRa": 2, "直流电机": 3, "RS485": 4,
                 "继电器": 5, "555": 6, "USB": 7, "DC-DC": 8}
_SUM_QTY = {"电阻", "电容", "排针", "LED", "AO3400", "SS14", "接线端子",
            "轻触开关", "电解电容", "自恢复保险丝", "ESD/TVS二极管"}
_SHARED_NETS = {"GND", "3V3", "5V", "VBUS", "5V/3V3", "GND_LOAD"}

def _compose(requirement, matched, online_price, fetcher, boards):
    if not isinstance(boards, int) or isinstance(boards, bool) or not 1 <= boards <= 10000:
        raise ValueError("boards 须为 1-10000 的整数（打样/批量块数）")
    ordered = sorted(matched, key=lambda t: next(
        (v for k, v in _COMPOSE_RANK.items() if t["title"].startswith(k)), 9))
    subs = [plan(requirement, boards=1, _force_title=t["title"]) for t in ordered]
    titles = [s["title"] for s in subs]
    # 器件合并：同名同规格合并；共享件（主控/LDO/Type-C/晶振/配件）取最大数量，
    # 通用件与各路独立件数量相加。去重记录如实写入 adaptations。
    merged, deduped = {}, []
    for s in subs:
        for pd in s["parts"]:
            key = (pd["name"], pd["spec"], pd["package"])
            if key not in merged:
                merged[key] = Part(pd["ref"], pd["name"], pd["spec"], pd["package"],
                                   pd["qty"], pd["price_low"], pd["price_high"],
                                   pd["alt"], pd["role"], pd.get("supply_v", ""),
                                   pd.get("current_ma", 0.0))
            elif pd["name"] in _SUM_QTY:
                merged[key].qty += pd["qty"]
            else:
                if pd["qty"] <= merged[key].qty:
                    deduped.append(pd["name"])
                merged[key].qty = max(merged[key].qty, pd["qty"])
    parts = _assign_refs(list(merged.values()))
    total = round(sum(p.subtotal for p in parts), 2)
    total_lo = round(sum(p.qty * p.price_low for p in parts), 2)
    total_hi = round(sum(p.qty * p.price_high for p in parts), 2)
    part_dicts = [asdict(p) | {"unit_price_cny": p.unit_price_cny,
                               "subtotal_cny": p.subtotal} for p in parts]
    online = _apply_online(part_dicts, online_price, fetcher)
    def _merge(field):
        out = []
        for s in subs:
            for x in s[field]:
                tagged = f"[{s['title']}] {x}"
                if tagged not in out:
                    out.append(tagged)
        return out
    parameters, adaptations = {}, []
    for s in subs:
        parameters.update(s["parameters"])
        adaptations += [a for a in s["adaptations"] if a not in adaptations]
    shared = "、".join(sorted(set(deduped)))
    adaptations.insert(0, f"多功能综合板：合并{' + '.join(titles)}，全部功能均已展开；"
                          + (f"共享器件去重（{shared}只保留一份），" if shared else "无共享器件，")
                          + "通用件数量相加，BOM按合并后重算")
    # 警告合并与整合过滤：配件已在带主控子规划加入时，无主控子规划的
    # 「未加入BOM」警告不再成立；DC-DC 子规划供电时其余模块的输入电压
    # 按降压输出核对，不按原始输入误报不匹配。
    acc_added = {k for s in subs for k in ("oled", "buzzer") if s["parameters"].get(k)}
    dcdc = next((s for s in subs if s["title"].startswith("DC-DC")), None)
    dcdc_out = dcdc["parameters"].get("output_v", 5.0) if dcdc else None
    warnings = []
    for s in subs:
        for w in s["warnings"]:
            if "显示屏但本模板无主控" in w and "oled" in acc_added:
                continue
            if "蜂鸣器但本模板无主控" in w and "buzzer" in acc_added:
                continue
            _vm = re.search(r"需求提到(\d+(?:\.\d+)?)V", w)
            if _vm and w.startswith("电压不匹配") and any(
                    t["title"] != s["title"] and float(_vm.group(1)) <= t["max_input_v"]
                    for t in ordered) and "ams1117" in next(
                    t["keys"] for t in ordered if t["title"] == s["title"]):
                continue  # 该电压是另一模块的电源域，共享LDO输入范围已覆盖，整合风险另行警告
            if dcdc and not s["title"].startswith("DC-DC") \
                    and w.startswith("电压不匹配") and dcdc_out is not None \
                    and dcdc_out <= next(t["max_input_v"] for t in ordered
                                         if t["title"] == s["title"]):
                continue
            if w not in warnings:
                warnings.append(w)
    # 整合核查：电源域、双主控、3.3V轨负载
    supplies = {t["title"]: t["supply_v"] for t in ordered}
    if len(set(supplies.values())) > 1 and not dcdc:
        desc = "、".join(f"{k}约{v:g}V" for k, v in supplies.items())
        warnings.append(f"多电源域整合风险：各模块供电不同（{desc}），须确认电源架构"
                        "（一路输入经稳压分发还是多路供电）、共地方式与上电时序后再打板")
    mcus = [n for n in ("ESP32-WROOM-32", "STM32F103C8T6")
            if any(p.name == n for p in parts)]
    if len(mcus) > 1:
        warnings.append(f"双主控整合风险：综合板同时含{'与'.join(mcus)}，须确认分工与"
                        "通信方式（UART/SPI/I2C），或只保留一个主控以免成本与引脚浪费")
    logic_ma = sum(p.current_ma * p.qty for p in parts if p.name in
                   ("ESP32-WROOM-32", "STM32F103C8T6", "Ra-02 (SX1278)", "SHT30",
                    "OLED显示屏 SSD1306", "SP3485", "CH340C"))
    if any(p.name == "AMS1117-3.3" for p in parts) and logic_ma > 600:
        warnings.append(f"电流超限风险：3.3V轨逻辑负载典型电流约{logic_ma:.0f}mA，"
                        "接近AMS1117-3.3额定与热限，须改DC-DC降压或分轨供电并核算温升")
    if dcdc and any(p.name == "USB Type-C 母座" for p in parts):
        warnings.append("多电源域整合风险：DC-DC输出与Type-C 5V不得直接并联供电，"
                        "须二选一或加电源切换/防倒灌电路，确认输入来源后再打板")
    notes = _merge("schematic_notes") + [
        "[综合板整合] 引脚分配逐项核对：I2C/SPI/UART/PWM/中断不得复用冲突，"
        "strapping脚（ESP32 GPIO0/2/12/15、STM32 BOOT0/1）上电电平不得被外设拉偏",
        "[综合板整合] 各模块地平面完整共地（继电器触点侧与光耦隔离侧除外），"
        "大电流/开关节点（电机、继电器线圈、DC-DC SW）远离传感器与射频前端"]
    connections, seen_conn = [], set()
    for s in subs:
        tag = next((k for k in _COMPOSE_RANK if s["title"].startswith(k)), s["title"])
        for c in s["connections"]:
            net = c["net"] if c["net"] in _SHARED_NETS else f"{tag}:{c['net']}"
            key = (net, tuple(c["endpoints"]))
            if key in seen_conn:
                continue
            seen_conn.add(key)
            connections.append({"net": net, "endpoints": c["endpoints"],
                                "note": f"[{s['title']}] {c['note']}"})
    questions = []
    for s in subs:
        questions += [q for q in s["clarifying_questions"] if q not in questions]
    return {"requirement": subs[0]["requirement"],
            "title": "综合板：" + " + ".join(titles), "boards": boards,
            "modules": titles,
            "bom_total_boards_cny_estimate": round(total * boards, 2),
            "bom_total_boards_range_cny": [round(total_lo * boards, 2),
                                           round(total_hi * boards, 2)],
            "connections": connections,
            "parameters": parameters, "adaptations": adaptations,
            "parts": part_dicts, "online_price": online,
            "bom_total_cny_estimate": total, "bom_total_range_cny": [total_lo, total_hi],
            "estimated_current_ma": sum(p.current_ma * p.qty for p in parts),
            "power_tree": _merge("power_tree"), "schematic_notes": notes,
            "key_calculations": _merge("key_calculations"),
            "pcb_layout_notes": _merge("pcb_layout_notes"),
            "manufacturing_checklist": subs[0]["manufacturing_checklist"],
            "clarifying_questions": questions, "warnings": warnings,
            "safety_gate": safety_gate(warnings),
            "limitations": subs[0]["limitations"] + [
                "综合板为多模板合并规划：模块间引脚分配、电源时序与电磁兼容须在落图时逐项核对，未做整板实物验证"]}

def to_markdown(r: dict) -> str:
    req_echo = " ".join(str(r["requirement"]).split())
    if len(req_echo) > 300:
        req_echo = req_echo[:300] + "…（需求回显已截断，解析口径见警告）"
    lines = [f"# {r['title']}", "", f"需求：{req_echo}", ""]
    gate = r.get("safety_gate") or {}
    if gate.get("level") == "blocked":
        lines += ["> ⛔ **安全阻断：本需求含高危警告，制造类导出默认阻断。**",
                  "> 须先处理下列警告；如确需导出，须显式加 `--acknowledge-safety-warnings`，"
                  "导出文件将内嵌警告并旁置 SAFETY-WARNING 醒目警告文件。"]
        lines += [f"> - ⚠️ {w}" for w in gate.get("critical_warnings", [])]
        lines += [""]
    if r.get("adaptations"):
        lines += ["## 参数化定制（按需求指定参数调整，非模板默认值）", ""]
        lines += [f"- {x}" for x in r["adaptations"]]
        lines += [""]
    lines += ["## 电源树", ""]
    lines += [f"- {x}" for x in r["power_tree"]]
    lines += ["", "## 器件选型与BOM成本估算", "",
             "| 位号 | 器件 | 规格 | 封装 | 数量 | 单价区间(元) | 小计估算(元) | 替代料 | 作用 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for p in r["parts"]:
        lines.append(f"| {p['ref']} | {p['name']} | {p['spec']} | {p['package']} | {p['qty']} | {p['price_low']:.2f}-{p['price_high']:.2f} | {p['subtotal_cny']:.2f} | {p['alt']} | {p['role']} |")
    lo, hi = r["bom_total_range_cny"]
    lines += ["", f"**BOM 总成本估算：{r['bom_total_cny_estimate']:.2f} 元/块（区间 {lo:.2f}-{hi:.2f} 元，不含PCB打样与运费，非实时报价）**"]
    if r.get("boards", 1) > 1:
        blo, bhi = r["bom_total_boards_range_cny"]
        lines += [f"**{r['boards']} 块 BOM 合计估算：{r['bom_total_boards_cny_estimate']:.2f} 元（区间 {blo:.2f}-{bhi:.2f} 元；未计阶梯价/损耗/备件，下单前按实际采购量核价）**"]
    lines += [
              f"整板典型工作电流估算：约 {r['estimated_current_ma']:.0f} mA（含板载器件与典型负载，不含堵转/发射峰值）"]
    op = r.get("online_price") or {}
    if op.get("attempted"):
        lines += ["", "## 在线核价（立创商城公开商品页）", "",
                  f"来源：{op['source']}；核价时间：{op['checked_at']}。{op['note']}。",
                  "", "| 器件 | 立创型号/编号 | 公开页价(元) | 状态 | 链接 |",
                  "|---|---|---|---|---|"]
        for p in r["parts"]:
            if "online_price_url" in p:
                price = f"{p['online_price_cny']:.4f}" if "online_price_cny" in p else "—（回退估算）"
                lines.append(f"| {p['name']} | {p['online_model']} / {p['online_lcsc_code']} | {price} | {p['online_price_status']} | {p['online_price_url']} |")
        lines += ["", f"**混合总价：{op['bom_total_mixed_cny']:.2f} 元（已核价器件用公开页价，其余仍为估算中值；不含运费/阶梯价，非整单报价）**"]
    lines += ["", "## 原理图设计说明", ""] + [f"- {n}" for n in r["schematic_notes"]]
    if r.get("connections"):
        lines += ["", "## 连接关系（落图逐条核对，描述性端点非引脚级网表）", "",
                  "| 网络 | 端点 | 备注 |", "|---|---|---|"]
        lines += [f"| {c['net']} | {' ↔ '.join(c['endpoints'])} | {c['note']} |"
                  for c in r["connections"]]
    if r["key_calculations"]:
        lines += ["", "## 关键计算", ""] + [f"- {c}" for c in r["key_calculations"]]
    lines += ["", "## PCB布局要点", ""] + [f"- {x}" for x in r["pcb_layout_notes"]]
    lines += ["", "## 制造文件检查清单", ""] + [f"- [ ] {c}" for c in r["manufacturing_checklist"]]
    if r["clarifying_questions"]:
        lines += ["", "## 追问清单（请先确认）", ""] + [f"- {q}" for q in r["clarifying_questions"]]
    if r["warnings"]:
        lines += ["", "## 警告", ""] + [f"- ⚠️ {w}" for w in r["warnings"]]
    lines += ["", "## 限制", ""] + [f"- {x}" for x in r["limitations"]]
    return "\n".join(lines) + "\n"

def to_csv(r: dict) -> str:
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["ref","name","spec","package","qty","price_low_cny","price_high_cny","subtotal_cny","alt","role",
                "online_price_cny","online_lcsc_code","online_price_status","online_price_url","online_price_checked_at",
                "safety_level","warnings"])
    warn_text = "；".join(r.get("warnings", []))
    for p in r["parts"]:
        w.writerow([p["ref"],p["name"],p["spec"],p["package"],p["qty"],p["price_low"],p["price_high"],p["subtotal_cny"],p["alt"],p["role"],
                    p.get("online_price_cny",""),p.get("online_lcsc_code",""),p.get("online_price_status",""),
                    p.get("online_price_url",""),p.get("online_price_checked_at",""),
                    (r.get("safety_gate") or {}).get("level", ""), warn_text])
    return buf.getvalue()

def main(argv=None):
    ap = argparse.ArgumentParser(description="一句话需求→选型/BOM/电源树/关键计算/布局要点/制造清单")
    ap.add_argument("requirement", help="例如：做一块锂电池供电的555呼吸灯板，要能Type-C充电")
    ap.add_argument("--format", choices=["md","json","csv","bom-csv","netlist","schematic-json"], default="md",
                    help="bom-csv=嘉立创推荐列序BOM；netlist=Protel2(.net)元件段骨架(无网络)；"
                         "schematic-json=交接用原理图JSON(nets为空待落图)")
    ap.add_argument("--online-price", action="store_true",
                    help="可选在线核价：低频单次读立创商城公开商品页价（关键器件），失败回退估算")
    ap.add_argument("--boards", type=int, default=1,
                    help="打样/批量块数（1-10000），BOM 合计按块数缩放（未计阶梯价/损耗）")
    ap.add_argument("-o","--output", help="输出文件路径，缺省打印到标准输出")
    ap.add_argument("--acknowledge-safety-warnings", action="store_true",
                    help="确认已阅读高危安全警告，允许制造类导出（bom-csv/netlist/schematic-json）；"
                         "导出仍内嵌警告，写文件时旁置 .SAFETY-WARNING.txt 醒目警告文件")
    a = ap.parse_args(argv)
    if not 1 <= a.boards <= 10000:
        ap.error("--boards 须为 1-10000 的整数")
    if a.format in ("bom-csv", "netlist", "schematic-json", "csv") \
            and not a.acknowledge_safety_warnings:
        pre = plan(a.requirement, boards=a.boards)  # 先离线过安全门禁，阻断时不做在线核价请求
        if pre["safety_gate"]["level"] == "blocked":
            print(safety_warning_text(pre), file=sys.stderr)
            print("已阻断制造类导出：先处理高危警告；如确需导出，加 "
                  "--acknowledge-safety-warnings 显式确认（警告仍内嵌并旁置警告文件）。",
                  file=sys.stderr)
            return 3
    r = plan(a.requirement, online_price=a.online_price, boards=a.boards)
    gate = r["safety_gate"]
    manufacturing = a.format in ("bom-csv", "netlist", "schematic-json", "csv")  # csv亦为BOM类导出
    if manufacturing and gate["level"] == "blocked" and not a.acknowledge_safety_warnings:
        print(safety_warning_text(r), file=sys.stderr)
        print("已阻断制造类导出：先处理高危警告；如确需导出，加 "
              "--acknowledge-safety-warnings 显式确认（警告仍内嵌并旁置警告文件）。",
              file=sys.stderr)
        return 3
    if a.format in ("bom-csv", "netlist", "schematic-json"):
        import os
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import export_formats as ef
        codes = {name: s["lcsc_code"] for name, s in ONLINE_SOURCES.items()}
        out = {"bom-csv": lambda x: ef.to_bom_csv(x, codes),
               "netlist": ef.to_netlist,
               "schematic-json": lambda x: ef.to_schematic_json(x, codes)}[a.format](r)
        if a.format == "netlist":
            print("注意：netlist仅含元件段、无网络段（规划层无引脚连接数据），"
                  "导入嘉立创EDA专业版PCB后须补原理图连线，禁止直接打板。", file=sys.stderr)
        if r["warnings"]:
            print("警告已内嵌导出文件；写文件时另旁置 .SAFETY-WARNING.txt。", file=sys.stderr)
    else:
        out = {"md": to_markdown, "csv": to_csv}.get(a.format, lambda x: json.dumps(x, ensure_ascii=False, indent=2))(r)
    if a.output:
        warn_path = a.output + ".SAFETY-WARNING.txt" if r["warnings"] else None
        try:
            # 先写醒目警告文件再写导出，避免导出落盘而警告丢失
            if warn_path:
                with open(warn_path, "w", encoding="utf-8") as fh:
                    fh.write(safety_warning_text(r))
            with open(a.output,"w",encoding="utf-8") as fh: fh.write(out)
        except OSError as e:
            print(f"写入失败：{e}", file=sys.stderr); return 2
        print(f"已写入 {a.output}")
        if warn_path:
            print(f"⚠️ 安全警告文件已旁置：{warn_path}（须与导出文件一同保存/传递）")
    else:
        if r["warnings"]:
            print(safety_warning_text(r), file=sys.stderr)
        sys.stdout.write(out)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
