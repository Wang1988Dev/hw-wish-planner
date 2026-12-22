#!/usr/bin/env python3
"""可导入嘉立创EDA专业版/嘉立创SMT的中间格式导出（规划层，无引脚级连接数据）。

依据（公开文档，2026-12-22查）：
- 嘉立创EDA专业版「文件-导入-网表」支持 .tel/.enet/.asc/.net，导入到PCB后按
  网表中的封装信息生成元件（prodocs.lceda.cn/en/pcb/file-import-netlist/）。
  本模块生成 Protel2 风格 .net 的元件段（DESIGNATOR/FOOTPRINT/PARTTYPE/
  DESCRIPTION）；规划层没有引脚级连接，故不编造网络段——导入后只有元件、
  无飞线，网络须在桌面客户端原理图中补齐，或由嘉立创EDA CLI Skill 落图。
- 嘉立创BOM推荐列序 Comment,Description,Designator,Footprint,LibRef,Pins,
  Quantity,编号（jlc.com/portal/q7i575.html）；编号=立创商城元件编号，可选，
  填错比不填更糟，故仅填人工核对过的映射，其余留空待核对。
- schematic-json 是本作品的交接格式（非嘉立创官方格式），供 Agent/CLI Skill
  读取器件、电源树与设计说明后在桌面客户端建图；nets 为空且明确标注。
"""
import csv, io, json, re

def expand_ref(ref: str, qty: int) -> list:
    """'R1-R8' -> [R1..R8]；'U1' -> [U1]。与 qty 不符时以区间为准并截断/补齐校验。"""
    m = re.fullmatch(r"([A-Za-z]+)(\d+)(?:-([A-Za-z]+)(\d+))?", ref or "")
    if not m:
        return [ref]
    prefix, start = m.group(1), int(m.group(2))
    end = int(m.group(4)) if m.group(4) else start
    refs = [f"{prefix}{i}" for i in range(start, end + 1)]
    return refs[:qty] if len(refs) >= qty else refs

def _pins(package: str) -> str:
    # SOT-223/TO-220 等后缀是封装系列号而非引脚数，不猜，留空；
    # 组合封装（如 SOT-23-6+TSSOP-8）引脚数不唯一，同样留空
    if "+" in (package or ""):
        return ""
    m = re.search(r"(?:HTSSOP|SOP|SOIC|SSOP|TSSOP|MSOP|QFN|DFN|LQFP|QFP|DIP|ESOP)-?(\d+)", package or "", re.I)
    return m.group(1) if m else ""

def to_bom_csv(r: dict, lcsc_codes: dict | None = None) -> str:
    """嘉立创推荐列序的 BOM CSV（可用于嘉立创SMT/DFM BOM导入与采购匹配）。"""
    lcsc_codes = lcsc_codes or {}
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["Comment", "Description", "Designator", "Footprint",
                "LibRef", "Pins", "Quantity", "编号"])
    for p in r["parts"]:
        refs = expand_ref(p["ref"], p["qty"])
        code = p.get("online_lcsc_code") or lcsc_codes.get(p["name"], "")
        w.writerow([f"{p['name']} {p['spec']}".strip(), p["role"],
                    ",".join(refs), p["package"], p["name"],
                    _pins(p["package"]), len(refs), code])
    return buf.getvalue()

def to_netlist(r: dict) -> str:
    """Protel2 (.net) 元件段骨架：无网络段（规划层无引脚连接，不编造）。

    嘉立创EDA专业版 PCB 中「文件-导入-网表」可选此文件导入元件与封装；
    封装名为规划层标注（如 SMD模组/插件）时须在导入对话框的优先库路径中
    映射到真实库封装。网络/飞线须补原理图后由「从原理图导入变更」同步。
    """
    lines = ["PROTEL NETLIST 2.0"]
    for p in r["parts"]:
        for ref in expand_ref(p["ref"], p["qty"]):
            lines += ["[", "DESIGNATOR", ref,
                      "FOOTPRINT", p["package"],
                      "PARTTYPE", p["name"],
                      "DESCRIPTION", f"{p['spec']} {p['role']}".strip(),
                      "]"]
    return "\n".join(lines) + "\n"

def to_schematic_json(r: dict, lcsc_codes: dict | None = None) -> str:
    """交接用原理图JSON：器件展开到单个位号，nets 明确为空待落图。"""
    lcsc_codes = lcsc_codes or {}
    components = []
    for p in r["parts"]:
        for ref in expand_ref(p["ref"], p["qty"]):
            components.append({
                "designator": ref, "name": p["name"], "spec": p["spec"],
                "footprint": p["package"], "role": p["role"],
                "supply_v": p.get("supply_v", ""), "alt": p["alt"],
                "lcsc_code": p.get("online_lcsc_code") or lcsc_codes.get(p["name"], ""),
                "pins": [],  # 引脚定义须在嘉立创EDA库中选型后确定，不编造
            })
    doc = {
        "schema": "hw-wish-planner/schematic-json",
        "schema_version": 1,
        "title": r["title"], "requirement": r["requirement"],
        "components": components,
        "nets": [],
        "net_status": "未生成：规划层无引脚级连接数据。须在嘉立创EDA专业版桌面客户端"
                      "（或经嘉立创EDA CLI Skill）按 schematic_notes 连线后跑 ERC，"
                      "禁止据本文件直接打板。",
        "power_tree": r["power_tree"],
        "schematic_notes": r["schematic_notes"],
        "key_calculations": r["key_calculations"],
        "pcb_layout_notes": r["pcb_layout_notes"],
        "manufacturing_checklist": r["manufacturing_checklist"],
        "warnings": r["warnings"],
        "import_steps": [
            "安装嘉立创EDA专业版桌面客户端 v4.1.70+（推荐 v4.1.118+；Linux x64/arm64、"
            "Windows、macOS 均有官方包，浏览器版不支持 CLI）",
            "新建工程后按 components 在库中选型放置器件（lcsc_code 非空者可按编号定位，"
            "为空者须人工核对型号/封装/编号）",
            "按 power_tree 与 schematic_notes 连线，跑 ERC；或把本文件交给嘉立创EDA "
            "CLI Skill 在 .eprj3 工程中落图",
            "PCB 中「设计-从原理图导入变更」同步元件与网络，布局布线后跑 DRC",
            "导出 Gerber/钻孔/BOM/坐标，对照 manufacturing_checklist 核对后打样",
        ],
        "limitations": r["limitations"],
    }
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"

# --- 校验（供测试与自检；只验结构，不冒充嘉立创客户端导入结果） ---
def validate_bom_csv(text: str) -> list:
    rows = list(csv.reader(io.StringIO(text)))
    errors = []
    if not rows or rows[0] != ["Comment", "Description", "Designator", "Footprint",
                               "LibRef", "Pins", "Quantity", "编号"]:
        errors.append("BOM表头不是嘉立创推荐列序")
    seen = []
    for row in rows[1:]:
        if len(row) != 8:
            errors.append(f"BOM行列数!=8: {row}"); continue
        refs = [x for x in row[2].split(",") if x]
        try:
            qty_ok = int(row[6]) == len(refs)
        except ValueError:
            qty_ok = False
        if not qty_ok:
            errors.append(f"Quantity与位号数不符: {row[2]}")
        if not row[0] or not row[3]:
            errors.append(f"Comment/Footprint为空: {row}")
        seen += refs
    if len(seen) != len(set(seen)):
        errors.append("BOM位号重复")
    return errors

def validate_netlist(text: str) -> list:
    lines = [x for x in text.splitlines() if x.strip()]
    errors = []
    if not lines or lines[0] != "PROTEL NETLIST 2.0":
        errors.append("网表首行不是 PROTEL NETLIST 2.0")
    refs, i = [], 1
    while i < len(lines):
        if lines[i] == "(":
            errors.append("出现网络段：规划层不应编造引脚连接"); break
        if lines[i] != "[":
            errors.append(f"元件段起始符异常: {lines[i]}"); break
        block = {}
        i += 1
        while i < len(lines) and lines[i] != "]":
            if i + 1 >= len(lines):
                errors.append("元件段字段不完整"); break
            block[lines[i]] = lines[i + 1]; i += 2
        i += 1
        for k in ("DESIGNATOR", "FOOTPRINT", "PARTTYPE"):
            if not block.get(k):
                errors.append(f"元件段缺 {k}: {block}")
        refs.append(block.get("DESIGNATOR", ""))
    if len(refs) != len(set(refs)):
        errors.append("网表位号重复")
    return errors

def validate_schematic_json(text: str) -> list:
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as e:
        return [f"JSON解析失败: {e}"]
    errors = []
    if doc.get("schema") != "hw-wish-planner/schematic-json":
        errors.append("schema标识不符")
    refs = [c.get("designator", "") for c in doc.get("components", [])]
    if not refs or len(refs) != len(set(refs)):
        errors.append("components为空或位号重复")
    if doc.get("nets") != [] or "未生成" not in doc.get("net_status", ""):
        errors.append("nets/net_status未如实标注未生成")
    if not doc.get("import_steps"):
        errors.append("缺import_steps")
    return errors
