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
    """'R1-R8' -> [R1..R8]；'U1' -> [U1]。区间与 qty 不符直接报错，
    不静默截断/丢件（导出少件比报错更危险）。"""
    m = re.fullmatch(r"([A-Za-z]+)(\d+)(?:-([A-Za-z]+)(\d+))?", ref or "")
    if not m:
        raise ValueError(f"位号格式无法解析: {ref!r}")
    prefix, start = m.group(1), int(m.group(2))
    if m.group(3) and m.group(3) != prefix:
        raise ValueError(f"位号区间前缀不一致: {ref!r}")
    end = int(m.group(4)) if m.group(4) else start
    refs = [f"{prefix}{i}" for i in range(start, end + 1)]
    if len(refs) != qty:
        raise ValueError(f"位号区间 {ref!r} 共{len(refs)}个与数量{qty}不符")
    return refs

def _warn_prefix(r: dict) -> str:
    """安全警告内嵌导出文件：BOM 的 Description / 网表的 DESCRIPTION 前缀。
    不改嘉立创推荐列序、不加伪元件，导入后在 EDA 里仍可见。"""
    warnings = r.get("warnings") or []
    if not warnings:
        return ""
    blocked = (r.get("safety_gate") or {}).get("level") == "blocked"
    label = "⛔安全阻断警告（已显式确认导出，禁止直接打板）" if blocked else "安全警告"
    return f"【{label}：{'；'.join(warnings)}】"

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
        w.writerow([f"{p['name']} {p['spec']}".strip(), _warn_prefix(r) + p["role"],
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
                      "DESCRIPTION", _warn_prefix(r) + f"{p['spec']} {p['role']}".strip(),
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
        "modules": r.get("modules", [r["title"]]),
        "components": components,
        "nets": [],
        "connections": r.get("connections", []),
        "parameters": r.get("parameters", {}),
        "adaptations": r.get("adaptations", []),
        "net_status": "未生成引脚级网表：connections 为描述性连接关系（网络名+器件/引脚名端点+备注），"
                      "供落图逐条核对；须在嘉立创EDA专业版桌面客户端（或经嘉立创EDA CLI Skill）"
                      "回读库符号引脚后按 connections 与 schematic_notes 连线并跑 ERC，"
                      "禁止据本文件直接打板。",
        "power_tree": r["power_tree"],
        "schematic_notes": r["schematic_notes"],
        "key_calculations": r["key_calculations"],
        "pcb_layout_notes": r["pcb_layout_notes"],
        "manufacturing_checklist": r["manufacturing_checklist"],
        "warnings": r["warnings"],
        "safety_gate": r.get("safety_gate") or {"level": "caution" if r["warnings"] else "none"},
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
def validate_bom_csv(text: str, warnings: list | None = None) -> list:
    rows = list(csv.reader(io.StringIO(text or "")))
    errors = []
    if not rows or rows[0] != ["Comment", "Description", "Designator", "Footprint",
                               "LibRef", "Pins", "Quantity", "编号"]:
        errors.append("BOM表头不是嘉立创推荐列序")
    data_rows = [row for row in rows[1:] if any(c.strip() for c in row)]
    if not data_rows:
        errors.append("BOM无数据行（空BOM不得通过校验）")
    seen = []
    for row in data_rows:
        if len(row) != 8:
            errors.append(f"BOM行列数!=8: {row}"); continue
        refs = [x for x in row[2].split(",") if x]
        try:
            qty = int(row[6]); qty_ok = qty == len(refs) and qty >= 1
        except ValueError:
            qty_ok = False
        if not qty_ok:
            errors.append(f"Quantity与位号数不符或<1: {row[2]}")
        if not refs:
            errors.append(f"Designator为空: {row}")
        if not row[0].strip() or not row[1].strip() or not row[3].strip() or not row[4].strip():
            errors.append(f"Comment/Description/Footprint/LibRef为空: {row}")
        if row[5] and (not row[5].isdigit() or int(row[5]) < 1):
            errors.append(f"Pins不是正整数: {row}")
        if row[7].strip() and not re.fullmatch(r"C\d+", row[7].strip()):
            errors.append(f"立创编号格式非法（须为C+数字或留空）: {row}")
        for w in warnings or []:
            if w not in row[1]:
                errors.append(f"BOM行未内嵌安全警告: {row[2]}")
        seen += refs
    if len(seen) != len(set(seen)):
        errors.append("BOM位号重复")
    return errors

def validate_netlist(text: str, warnings: list | None = None) -> list:
    lines = [x for x in (text or "").splitlines() if x.strip()]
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
        for k in ("DESIGNATOR", "FOOTPRINT", "PARTTYPE", "DESCRIPTION"):
            if not block.get(k):
                errors.append(f"元件段缺 {k}: {block}")
        for w in warnings or []:
            if w not in block.get("DESCRIPTION", ""):
                errors.append(f"网表元件未内嵌安全警告: {block.get('DESIGNATOR', '')}")
        refs.append(block.get("DESIGNATOR", ""))
    if not refs:
        errors.append("网表无元件段（空网表不得通过校验）")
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
    if doc.get("schema_version") != 1:
        errors.append("schema_version缺失或版本不支持")
    if not doc.get("title"):
        errors.append("title为空")
    if not isinstance(doc.get("warnings"), list):
        errors.append("warnings缺失（安全警告不得省略）")
    if not isinstance(doc.get("limitations"), list) or not doc["limitations"]:
        errors.append("limitations缺失（限制标注不得省略）")
    gate = doc.get("safety_gate")
    if not isinstance(gate, dict) or gate.get("level") not in ("none", "caution", "blocked"):
        errors.append("safety_gate缺失或等级非法（安全门禁不得省略）")
    elif gate.get("level") == "blocked" and not gate.get("critical_warnings"):
        errors.append("safety_gate=blocked但critical_warnings为空")
    elif isinstance(doc.get("warnings"), list):
        # warnings 与 safety_gate 须一致：有警告不得标 none，
        # 高危警告不得降级为 caution/none（与 hw_plan._CRITICAL_MARKERS 同口径）
        critical_markers = ("市电/高压", "市电电器", "磷酸铁锂不适用", "串联锂电池",
                            "电压不匹配", "低压输入", "功耗超限", "电流超限",
                            "频段不匹配", "升压需求不适用", "涉及锂电池", "禁止直接套用")
        has_critical = any(any(m in str(w) for m in critical_markers)
                           for w in doc["warnings"])
        if doc["warnings"] and gate.get("level") == "none":
            errors.append("warnings非空但safety_gate.level=none（警告与门禁不一致）")
        if has_critical and gate.get("level") != "blocked":
            errors.append("warnings含高危警告但safety_gate未阻断（门禁被降级）")
        if gate.get("level") == "blocked" and not has_critical:
            errors.append("safety_gate=blocked但warnings无高危警告（不一致）")
    components = doc.get("components", [])
    refs = [c.get("designator", "") for c in components if isinstance(c, dict)]
    if not refs or len(refs) != len(components) or len(refs) != len(set(refs)) or not all(refs):
        errors.append("components为空或位号重复/为空")
    for c in components:
        if isinstance(c, dict) and (not c.get("name") or not c.get("footprint")
                                    or not c.get("spec") or not c.get("role")):
            errors.append(f"component缺name/footprint/spec/role: {c}")
        if isinstance(c, dict) and c.get("lcsc_code") \
                and not re.fullmatch(r"C\d+", str(c["lcsc_code"]).strip()):
            errors.append(f"component立创编号格式非法: {c}")
    if doc.get("nets") != [] or "未生成" not in doc.get("net_status", ""):
        errors.append("nets/net_status未如实标注未生成")
    conns = doc.get("connections", [])
    if not isinstance(conns, list) or any(
            not isinstance(c, dict) or not c.get("net")
            or not isinstance(c.get("endpoints"), list) or len(c["endpoints"]) < 2
            or len(set(map(str, c["endpoints"]))) != len(c["endpoints"])
            or any(not str(e).strip() for e in c["endpoints"])
            for c in conns):
        errors.append("connections结构非法（须为含net与≥2个互不相同非空端点的列表）")
    if not isinstance(doc.get("parameters"), dict) or not isinstance(doc.get("adaptations"), list):
        errors.append("parameters/adaptations缺失（参数化定制记录不得省略）")
    if not doc.get("import_steps"):
        errors.append("缺import_steps")
    return errors
