"""Pure-Python OpenXML (.pptx) widescreen presentation generator for CausalTwin."""
import io
import zipfile
from xml.sax.saxutils import escape

EMU = 914400
SLIDE_W = 12192000  # 13.333 in (16:9)
SLIDE_H = 6858000   # 7.500 in

# Humanizer color palette (RRGGBB)
C_BG = "FAF9F5"
C_CARD = "FFFFFF"
C_SURFACE = "F2F0E9"
C_BORDER = "E2DFD5"
C_INK = "191825"
C_MUTED = "646175"
C_ACCENT = "5B4DF1"
C_EMERALD = "0E9F6E"
C_CORAL = "E13B52"
C_AMBER = "D97706"
C_BLUE = "2563EB"
C_CORAL_BG = "FDF1F3"
C_EMERALD_BG = "EEF9F5"
C_ACCENT_BG = "F1EFFE"


def _in(inches: float) -> int:
    return int(round(inches * EMU))


def _runs_xml(paragraphs: list[dict]) -> str:
    parts = []
    for p in paragraphs:
        text = escape(str(p.get("text", "")))
        sz = int(p.get("sz", 14) * 100)
        color = p.get("color", C_INK)
        bold = ' b="1"' if p.get("bold") else ""
        align = p.get("align", "l")
        space_after = int(p.get("after", 4) * 100)
        parts.append(
            f'<a:p><a:pPr algn="{align}"><a:spcAft><a:spcPts val="{space_after}"/></a:spcAft></a:pPr>'
            f'<a:r><a:rPr lang="en-US" sz="{sz}"{bold} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            f'<a:latin typeface="Calibri"/>'
            f'</a:rPr><a:t>{text}</a:t></a:r></a:p>'
        )
    return "".join(parts)


def _shape(
    sid: int,
    x: float,
    y: float,
    w: float,
    h: float,
    paragraphs: list[dict] | None = None,
    fill: str | None = None,
    border: str | None = None,
    rounded: bool = True,
    valign: str = "t",
    pad: tuple[float, float, float, float] = (0.14, 0.18, 0.12, 0.18),
) -> str:
    prst = "roundRect" if rounded else "rect"
    av = '<a:avLst><a:gd name="adj" fmla="val 6500"/></a:avLst>' if rounded else "<a:avLst/>"
    fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
    ln_xml = (
        f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{border}"/></a:solidFill></a:ln>'
        if border else '<a:ln><a:noFill/></a:ln>'
    )
    l_ins, r_ins, t_ins, b_ins = (_in(pad[3]), _in(pad[1]), _in(pad[0]), _in(pad[2]))
    body_xml = _runs_xml(paragraphs or [{"text": "", "sz": 12}])
    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{sid}" name="Shape {sid}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{_in(x)}" y="{_in(y)}"/><a:ext cx="{_in(w)}" cy="{_in(h)}"/></a:xfrm>'
        f'<a:prstGeom prst="{prst}">{av}</a:prstGeom>'
        f'{fill_xml}{ln_xml}'
        f'</p:spPr>'
        f'<p:txBody>'
        f'<a:bodyPr wrap="square" anchor="{valign}" lIns="{l_ins}" rIns="{r_ins}" tIns="{t_ins}" bIns="{b_ins}"/>'
        f'<a:lstStyle/>{body_xml}'
        f'</p:txBody>'
        f'</p:sp>'
    )


def _table(
    sid: int,
    x: float,
    y: float,
    w: float,
    h: float,
    col_widths_in: list[float],
    rows: list[list[str]],
    header_fill: str = C_ACCENT,
) -> str:
    cols_xml = "".join(f'<a:gridCol w="{_in(cw)}"/>' for cw in col_widths_in)
    row_h = _in(h / max(1, len(rows)))
    rows_xml = []
    for r_idx, row in enumerate(rows):
        is_hdr = r_idx == 0
        bg = header_fill if is_hdr else (C_CARD if r_idx % 2 == 1 else C_SURFACE)
        fg = "FFFFFF" if is_hdr else C_INK
        bold = ' b="1"' if is_hdr else ""
        sz = 1100 if is_hdr else 1050
        cells_xml = []
        for cell in row:
            cells_xml.append(
                f'<a:tc>'
                f'<a:txBody><a:bodyPr anchor="ctr"/><a:lstStyle/>'
                f'<a:p><a:r><a:rPr lang="en-US" sz="{sz}"{bold} dirty="0">'
                f'<a:solidFill><a:srgbClr val="{fg}"/></a:solidFill>'
                f'<a:latin typeface="Calibri"/>'
                f'</a:rPr><a:t>{escape(str(cell))}</a:t></a:r></a:p>'
                f'</a:txBody>'
                f'<a:tcPr marL="91440" marR="91440" marT="45720" marB="45720" anchor="ctr">'
                f'<a:solidFill><a:srgbClr val="{bg}"/></a:solidFill>'
                f'<a:lnL w="6350"><a:solidFill><a:srgbClr val="{C_BORDER}"/></a:solidFill></a:lnL>'
                f'<a:lnR w="6350"><a:solidFill><a:srgbClr val="{C_BORDER}"/></a:solidFill></a:lnR>'
                f'<a:lnT w="6350"><a:solidFill><a:srgbClr val="{C_BORDER}"/></a:solidFill></a:lnT>'
                f'<a:lnB w="6350"><a:solidFill><a:srgbClr val="{C_BORDER}"/></a:solidFill></a:lnB>'
                f'</a:tcPr>'
                f'</a:tc>'
            )
        rows_xml.append(f'<a:tr h="{row_h}">{"".join(cells_xml)}</a:tr>')
    return (
        f'<p:graphicFrame>'
        f'<p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Table {sid}"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
        f'<p:xfrm><a:off x="{_in(x)}" y="{_in(y)}"/><a:ext cx="{_in(w)}" cy="{_in(h)}"/></p:xfrm>'
        f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
        f'<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>{cols_xml}</a:tblGrid>{"".join(rows_xml)}</a:tbl>'
        f'</a:graphicData></a:graphic>'
        f'</p:graphicFrame>'
    )


def _slide_xml(shapes: list[str], bg_color: str = C_BG) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld>'
        f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg_color}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
        '<p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        + "".join(shapes)
        + '</p:spTree></p:cSld>'
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        '</p:sld>'
    )


def _header(slide_num: int, eyebrow: str, title: str, subtitle: str | None = None) -> list[str]:
    shapes = [
        _shape(2, 0.0, 0.0, 13.333, 0.08, fill=C_ACCENT, rounded=False, pad=(0, 0, 0, 0)),
        _shape(3, 0.7, 0.35, 9.5, 0.32, [{"text": eyebrow.upper(), "sz": 10.5, "bold": True, "color": C_ACCENT}], pad=(0, 0, 0, 0)),
        _shape(4, 11.4, 0.32, 1.25, 0.32, [{"text": f"Slide {slide_num} / 8", "sz": 10.5, "bold": True, "color": C_MUTED, "align": "ctr"}], fill=C_SURFACE, border=C_BORDER, valign="ctr", pad=(0, 0.05, 0, 0.05)),
        _shape(5, 0.7, 0.68, 11.9, 0.62, [{"text": title, "sz": 26, "bold": True, "color": C_INK}], pad=(0, 0, 0, 0)),
        _shape(6, 0.7, 7.05, 11.9, 0.30, [{"text": "CausalTwin · 01SNH-AI-01 · 100% Local FastAPI + NumPy Causal Digital Twin", "sz": 9.5, "color": C_MUTED}], pad=(0, 0, 0, 0)),
    ]
    if subtitle:
        shapes.append(_shape(7, 0.7, 1.32, 11.9, 0.42, [{"text": subtitle, "sz": 13.5, "color": C_MUTED}], pad=(0, 0, 0, 0)))
    return shapes


def build_pptx_bytes(report: dict) -> bytes:
    """Build an 8-slide 16:9 PowerPoint (.pptx) deck hydrated with live CausalTwin data."""
    a = report["assessment"]
    g = report["graph"]
    v = report["validation"]
    attr = report["attribution"]
    comp = report["comparison"]
    conv = report["convergence"]
    company = report.get("company", {})
    rec = a.get("recommendation")
    base = a["baseline"]
    rec_cut = rec["reduction"] if rec else 3
    rec_res = rec["result"] if rec else a["selected"]

    slides_xml: list[str] = []

    # SLIDE 1: Title & Live Headline Metrics
    s1 = [
        _shape(2, 0.0, 0.0, 13.333, 0.10, fill=C_ACCENT, rounded=False, pad=(0, 0, 0, 0)),
        _shape(3, 0.8, 0.65, 6.2, 0.36, [{"text": "01SNH-AI-01 · CAUSAL DIGITAL TWIN PLATFORM", "sz": 11, "bold": True, "color": C_ACCENT, "align": "ctr"}], fill=C_ACCENT_BG, border=C_ACCENT, valign="ctr", pad=(0.04, 0.1, 0.04, 0.1)),
        _shape(4, 0.8, 1.25, 11.7, 1.35, [
            {"text": "Stop Chasing Symptoms.", "sz": 40, "bold": True, "color": C_INK, "after": 2},
            {"text": "Fix the Real Cause.", "sz": 40, "bold": True, "color": C_ACCENT, "after": 8},
        ], pad=(0, 0, 0, 0)),
        _shape(5, 0.8, 2.75, 11.2, 0.95, [
            {"text": "CausalTwin builds a living cause-and-effect digital twin of your production line — filtering out misleading downstream alarms and recommending the gentlest upstream adjustment that prevents jams while protecting output.", "sz": 15.5, "color": C_MUTED},
        ], pad=(0, 0, 0, 0)),
    ]
    kpis = [
        ("Training Corpus", f"{g['runs']} Shifts", "2,880 aligned telemetry rows", C_EMERALD),
        ("Unseen Validation", f"{v['holdout_runs']} Runs", "Held-out shifts (#90–#119)", C_BLUE),
        ("Holdout Risk MAE", f"{v['risk_mae']*100:.1f} pp", "Verified vs plant truth", C_ACCENT),
        ("Gentlest Fix Found", f"-{rec_cut}% Cut", f"Risk {base['risk']*100:.1f}% → {rec_res['risk']*100:.1f}%", C_EMERALD),
    ]
    for i, (lbl, val, sub, col) in enumerate(kpis):
        s1.append(_shape(10 + i, 0.8 + i * 2.98, 4.15, 2.75, 1.95, [
            {"text": lbl, "sz": 11.5, "bold": True, "color": C_MUTED, "after": 6},
            {"text": val, "sz": 28, "bold": True, "color": col, "after": 6},
            {"text": sub, "sz": 11, "color": C_MUTED},
        ], fill=C_CARD, border=C_BORDER))
    s1.append(_shape(15, 0.8, 6.55, 11.7, 0.45, [{"text": f"Company Workspace: {company.get('company_name', 'Operations')}  ·  100% Local FastAPI + NumPy", "sz": 11, "color": C_MUTED}], pad=(0, 0, 0, 0)))
    slides_xml.append(_slide_xml(s1))

    # SLIDE 2: Problem vs Solution
    s2 = _header(2, "01 · The Operational AI Gap", "Prediction Flags Trouble. Causation Fixes It.", "Why standard anomaly detection fails operators on busy multi-variable floors.")
    s2.append(_shape(10, 0.7, 1.95, 5.8, 4.75, [
        {"text": "THE CONVENTIONAL ML TRAP", "sz": 11, "bold": True, "color": C_CORAL, "after": 8},
        {"text": "High Correlation ≠ Control Lever", "sz": 20, "bold": True, "color": C_INK, "after": 10},
        {"text": f"• Motor current spikes sharply before jams (r = {g['motor_jam_correlation']:.2f}).", "sz": 13.5, "color": C_INK, "after": 8},
        {"text": "• Black-box models rank motor current as a top alarm feature.", "sz": 13.5, "color": C_MUTED, "after": 8},
        {"text": "• Tweaking or biasing the motor sensor yields 0.0 pp jam reduction.", "sz": 13.5, "bold": True, "color": C_CORAL, "after": 8},
        {"text": "• Operators suffer alert fatigue or apply overly aggressive cuts that starve output.", "sz": 13.5, "color": C_MUTED},
    ], fill=C_CORAL_BG, border=C_CORAL))
    s2.append(_shape(11, 6.83, 1.95, 5.8, 4.75, [
        {"text": "THE CAUSALTWIN SOLUTION", "sz": 11, "bold": True, "color": C_EMERALD, "after": 8},
        {"text": "Structural Cause + Minimum Fix", "sz": 20, "bold": True, "color": C_INK, "after": 10},
        {"text": "• Models real causal flow: Infeed & Capacity → Queue → Motor & Jam Risk.", "sz": 13.5, "color": C_INK, "after": 8},
        {"text": "• Proves downstream sensors have zero do-calculus effect (0.0 pp).", "sz": 13.5, "color": C_MUTED, "after": 8},
        {"text": "• Simulates paired 5-min rollouts across 0%–20% speed cuts under identical shocks.", "sz": 13.5, "color": C_MUTED, "after": 8},
        {"text": f"• Finds the smallest feasible cut (-{rec_cut}%) preserving ≥ {report['scenario']['floor']:.1f}/min throughput.", "sz": 13.5, "bold": True, "color": C_EMERALD},
    ], fill=C_EMERALD_BG, border=C_EMERALD))
    slides_xml.append(_slide_xml(s2))

    # SLIDE 3: Symptom vs Real Cause Proof
    s3 = _header(3, "02 · Counterfactual Proof", "Symptom Bias (+2.0 A) vs. Upstream Fix (-3%)", f"Operating Point: Queue = {report['scenario']['queue']:.0f}, Infeed = {report['scenario']['speed']:.0f}/m, Bagger Cap = {report['scenario']['capacity']:.0f}/m.")
    proof_cards = [
        ("1. DO NOTHING (0% CUT)", f"{base['risk']*100:.1f}%", "Min-5 Jam Risk (CRITICAL)", f"Output: {base['throughput']:.1f}/m · Motor: {base['motor_current']:.1f} A\n{a['diagnosis']['root_cause']}", C_CORAL_BG, C_CORAL),
        ("2. MOTOR BIAS (+2.0 A)", f"{base['risk']*100:.1f}%", "0.0 pp Risk Change (Ignored)", f"Motor jumps to {base['motor_current']+2:.1f} A, yet jam risk stays identical because Motor current is downstream.", C_SURFACE, C_AMBER),
        (f"3. CAUSALTWIN FIX (-{rec_cut}%)", f"{rec_res['risk']*100:.1f}%", f"-{(base['risk']-rec_res['risk'])*100:.1f} pp Drop (SAFE)", f"Output stays {rec_res['throughput']:.1f}/m (above 62.0/m floor). Protects SLA while clearing queue.", C_EMERALD_BG, C_EMERALD),
    ]
    for i, (tag, big, sub, body, bg, col) in enumerate(proof_cards):
        s3.append(_shape(10 + i, 0.7 + i * 4.05, 2.0, 3.82, 4.55, [
            {"text": tag, "sz": 11, "bold": True, "color": col, "after": 10},
            {"text": big, "sz": 38, "bold": True, "color": col, "after": 4},
            {"text": sub, "sz": 13, "bold": True, "color": C_INK, "after": 14},
            {"text": body, "sz": 12.5, "color": C_MUTED},
        ], fill=bg, border=col))
    slides_xml.append(_slide_xml(s3))

    # SLIDE 4: Architecture & Causal Graph Edges
    s4 = _header(4, "03 · Architecture & Learned Structural Graph", "Four-Stage Local Causal Engine", "Censored queue physics, linear gauge regression, Newton logistic risk, and 20x bootstrap CIs.")
    stages = [
        ("1. Join Feeds", "Aligns minute-by-minute telemetry with trial & jam logs."),
        ("2. Structural Fit", "Fits lagged queue, motor current, and logistic jam probability."),
        ("3. Paired Search", "Evaluates 0–20% cuts across 96 shared shock paths."),
        ("4. Holdout Audit", "Benchmarks Risk MAE & Effect MAE on 30 unseen runs."),
    ]
    for i, (st, sd) in enumerate(stages):
        s4.append(_shape(10 + i, 0.7 + i * 3.04, 1.9, 2.82, 1.45, [
            {"text": st, "sz": 13, "bold": True, "color": C_ACCENT, "after": 4},
            {"text": sd, "sz": 11, "color": C_MUTED},
        ], fill=C_CARD, border=C_BORDER))
    edge_rows = [["Causal Edge", "Point Weight", "90% Bootstrap CI", "Evidence Source"]]
    for e in g["edges"]:
        edge_rows.append([
            f"{e['parent']} → {e['child']}",
            f"{e['weight']:+.3f}",
            f"[{e['interval'][0]:.3f}, {e['interval'][1]:.3f}]",
            e["evidence"],
        ])
    s4.append(_table(20, 0.7, 3.6, 11.9, 3.1, [3.2, 1.7, 3.0, 4.0], edge_rows))
    slides_xml.append(_slide_xml(s4))

    # SLIDE 5: Multi-Lever Comparison & Speed Sweep
    s5 = _header(5, "04 · Counterfactual Optimization", "Comparing All Levers & the 0–20% Speed Sweep", f"Teal cuts meet Risk ≤ {report['scenario']['target']*100:.0f}% and Output ≥ {report['scenario']['floor']:.1f}/min.")
    comp_rows = [["Intervention", "Area", "Nature", "Min-5 Risk", "Delta", "Output", "Status"]]
    for r in comp["rows"]:
        comp_rows.append([
            r["name"],
            r["parameter"],
            "Causal Lever" if r["causal"] else "Symptom Only",
            f"{r['risk']*100:.1f}%",
            f"{r['risk_delta_pp']:+.1f} pp",
            f"{r['throughput']:.1f}/m",
            "Hits Goals" if r["feasible"] else "Misses",
        ])
    s5.append(_table(10, 0.7, 1.95, 11.9, 3.15, [2.4, 1.8, 1.7, 1.4, 1.4, 1.4, 1.8], comp_rows))

    sweep_txt = "  |  ".join(
        f"-{c['reduction']}%: {c['risk']*100:.1f}%{' ★' if c['reduction'] == rec_cut else (' ✓' if c['feasible'] else '')}"
        for c in a["candidates"][:11]
    )
    s5.append(_shape(11, 0.7, 5.35, 11.9, 1.35, [
        {"text": "0%–10% SPEED CUT SWEEP SUMMARY (★ = Gentlest Viable Cut)", "sz": 11, "bold": True, "color": C_ACCENT, "after": 6},
        {"text": sweep_txt, "sz": 12.5, "bold": True, "color": C_INK, "after": 6},
        {"text": f"Notice -2% leaves risk at {a['candidates'][2]['risk']*100:.1f}% (above 25% limit), while -{rec_cut}% achieves {rec_res['risk']*100:.1f}% with zero unnecessary slowdown.", "sz": 11.5, "color": C_MUTED},
    ], fill=C_CARD, border=C_BORDER))
    slides_xml.append(_slide_xml(s5))

    # SLIDE 6: Holdout Validation & Run #92 Attribution
    s6 = _header(6, "05 · Empirical Validation & Attribution", f"30 Unseen Holdout Runs & Run #{attr['run']} Root Cause", "Benchmarked against ground-truth simulator physics on unseen shifts (#90–#119).")
    conv_rows = [["Training Prefix", "Runs", "Holdout Risk MAE", "10% Effect MAE", "Motor r"]]
    for c in conv:
        conv_rows.append([
            f"Batch {c['batch']}",
            str(c["runs"]),
            f"{c['risk_mae']*100:.2f} pp",
            f"{c['effect_mae']*100:.2f} pp",
            f"{c['motor_jam_correlation']:.3f}",
        ])
    s6.append(_table(10, 0.7, 2.0, 6.2, 2.75, [1.5, 0.9, 1.4, 1.4, 1.0], conv_rows))
    ho = report["holdout_overview"]
    s6.append(_shape(11, 0.7, 5.0, 6.2, 1.75, [
        {"text": "UNSEEN FLEET SUMMARY (30 RUNS)", "sz": 11, "bold": True, "color": C_BLUE, "after": 6},
        {"text": f"• {ho['total_jams']} total jam alerts across {ho['runs_with_jams']} of {ho['total_runs']} unseen shifts.", "sz": 12.5, "color": C_INK, "after": 4},
        {"text": f"• Final Risk MAE: {v['risk_mae']*100:.2f} pp  |  10% Effect MAE: {v['effect_mae']*100:.2f} pp.", "sz": 12.5, "bold": True, "color": C_EMERALD},
    ], fill=C_CARD, border=C_BORDER))
    s6.append(_shape(12, 7.2, 2.0, 5.4, 4.75, [
        {"text": f"UNSEEN INCIDENT · RUN #{attr['run']}", "sz": 11, "bold": True, "color": C_CORAL, "after": 8},
        {"text": "Counterfactual Prevention", "sz": 20, "bold": True, "color": C_INK, "after": 10},
        {"text": attr["summary"], "sz": 13, "color": C_INK, "after": 14},
        {"text": f"• Infeed-over-capacity driver: {attr['inflow_attribution_pct']:.0f}%", "sz": 13, "bold": True, "color": C_CORAL, "after": 6},
        {"text": f"• Carryover queue driver: {attr['carryover_attribution_pct']:.0f}%", "sz": 13, "color": C_MUTED, "after": 6},
        {"text": f"• Minute-5 counterfactual (-{attr['counterfactual_fix']['reduction']}% cut): {attr['counterfactual_base_risk']*100:.1f}% → {attr['counterfactual_fix']['risk']*100:.1f}%", "sz": 13, "bold": True, "color": C_EMERALD},
    ], fill=C_CORAL_BG, border=C_CORAL))
    slides_xml.append(_slide_xml(s6))

    # SLIDE 7: Enterprise & Multi-Industry Platform
    s7 = _header(7, "06 · Production & Enterprise Readiness", "Built for Real Company Operations", "Generalizes across Manufacturing, Cloud/SRE, Smart Power Grids, and Fulfillment Warehouses.")
    ent_cards = [
        ("Real Company CSV Upload", "Upload plant telemetry CSVs via UI or POST /api/company/upload_csv. CausalTwin refits all structural equations and 90% CIs immediately.", C_ACCENT),
        ("Multi-Line Asset Switcher", "Switch between Bakery Packaging, Beverage Bottling, Parcel Sortation, or create custom company lines with unit economics.", C_EMERALD),
        ("Shift ROI & Action Audit Log", f"Tracks $/shift jam savings (${company.get('cost_per_jam', 450):.0f}/jam), SLA policy alerts, operator sign-offs, and exports Whole Reports (PDF/MD/JSON).", C_BLUE),
    ]
    for i, (et, ed, ec) in enumerate(ent_cards):
        s7.append(_shape(10 + i, 0.7 + i * 4.05, 1.95, 3.82, 2.45, [
            {"text": et, "sz": 16, "bold": True, "color": ec, "after": 8},
            {"text": ed, "sz": 12.5, "color": C_MUTED},
        ], fill=C_CARD, border=C_BORDER))
    dom_rows = [
        ["Domain", "Upstream Control Lever", "Bottleneck Capacity", "Accumulating State", "Misleading Symptom"],
        ["Bakery Packaging", "Infeed Belt Speed", "Bagger Sealing Pace", "Loaves in Buffer", "Motor Current (A)"],
        ["Cloud & Kubernetes", "Ingress Rate Limit", "DB Worker Throughput", "Queued Requests", "Pod CPU / Latency"],
        ["Smart Power Grids", "Feeder Dispatch Rate", "Transformer Rating", "Backlog Load Buffer", "Winding Temp (°C)"],
        ["Fulfillment Docks", "Induction Lane Pace", "Dock Door Clearance", "Staging Spur Queue", "Scanner Retries"],
    ]
    s7.append(_table(20, 0.7, 4.65, 11.9, 2.15, [2.2, 2.4, 2.4, 2.4, 2.5], dom_rows))
    slides_xml.append(_slide_xml(s7))

    # SLIDE 8: Closing & Live Demo
    s8 = _header(8, "07 · Thank You · Live Demo Ready", "Why CausalTwin Wins", "100% local, zero cloud keys, interactive 4-step live studio tour ready now.")
    s8.append(_shape(10, 0.7, 2.0, 6.2, 4.65, [
        {"text": "KEY TAKEAWAYS", "sz": 11.5, "bold": True, "color": C_EMERALD, "after": 10},
        {"text": "• Separates true causal levers from downstream symptoms (0.0 pp false-alarm proof).", "sz": 14, "color": C_INK, "after": 10},
        {"text": f"• Finds the gentlest viable adjustment (-{rec_cut}%) protecting SLA output ({rec_res['throughput']:.1f}/min).", "sz": 14, "color": C_INK, "after": 10},
        {"text": f"• Empirically validated at {v['risk_mae']*100:.2f} pp Risk MAE on 30 unseen runs.", "sz": 14, "color": C_INK, "after": 10},
        {"text": "• Enterprise-ready: custom CSV upload, multi-line ROI, audit logs, Ask Twin AI, and Whole Report export.", "sz": 14, "color": C_INK},
    ], fill=C_EMERALD_BG, border=C_EMERALD))
    s8.append(_shape(11, 7.2, 2.0, 5.4, 4.65, [
        {"text": "LIVE DEMO ENDPOINTS", "sz": 11.5, "bold": True, "color": C_ACCENT, "after": 12},
        {"text": "Landing Page:  http://127.0.0.1:8000/", "sz": 13.5, "bold": True, "color": C_INK, "after": 8},
        {"text": "Operations Studio:  http://127.0.0.1:8000/app", "sz": 13.5, "bold": True, "color": C_INK, "after": 8},
        {"text": "Interactive Deck:  http://127.0.0.1:8000/pitch", "sz": 13.5, "bold": True, "color": C_INK, "after": 8},
        {"text": "API Docs:  http://127.0.0.1:8000/docs", "sz": 13.5, "bold": True, "color": C_INK, "after": 16},
        {"text": "Try in Studio: 4-Step Judge Tour → Crisis → +2 A Bias → -3% Fix → Run #92 Replay.", "sz": 12.5, "color": C_MUTED},
    ], fill=C_ACCENT_BG, border=C_ACCENT))
    slides_xml.append(_slide_xml(s8))

    # Package standard OpenXML .pptx zip in memory
    n = len(slides_xml)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        slide_overrides = "".join(
            f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            for i in range(1, n + 1)
        )
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
            '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            + slide_overrides
            + '</Types>',
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            '</Relationships>',
        )
        sld_ids = "".join(
            f'<p:sldId id="{256 + i}" r:id="rId{i + 1}"/>'
            for i in range(1, n + 1)
        )
        zf.writestr(
            "ppt/presentation.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            f'<p:sldIdLst>{sld_ids}</p:sldIdLst>'
            f'<p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}"/>'
            '<p:notesSz cx="6858000" cy="9144000"/>'
            '</p:presentation>',
        )
        pres_rels = (
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
            + "".join(
                f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
                for i in range(1, n + 1)
            )
        )
        zf.writestr(
            "ppt/_rels/presentation.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{pres_rels}</Relationships>',
        )
        zf.writestr(
            "ppt/slideMasters/slideMaster1.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:cSld><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            '</p:spTree></p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
            '</p:sldMaster>',
        )
        zf.writestr(
            "ppt/slideMasters/_rels/slideMaster1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
            '</Relationships>',
        )
        zf.writestr(
            "ppt/slideLayouts/slideLayout1.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
            '<p:cSld name="Blank"><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>',
        )
        zf.writestr(
            "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
            '</Relationships>',
        )
        zf.writestr(
            "ppt/theme/theme1.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="CausalTwin">'
            '<a:themeElements><a:clrScheme name="CausalTwin">'
            '<a:dk1><a:srgbClr val="191825"/></a:dk1><a:lt1><a:srgbClr val="FAF9F5"/></a:lt1>'
            '<a:dk2><a:srgbClr val="646175"/></a:dk2><a:lt2><a:srgbClr val="FFFFFF"/></a:lt2>'
            '<a:accent1><a:srgbClr val="5B4DF1"/></a:accent1><a:accent2><a:srgbClr val="0E9F6E"/></a:accent2>'
            '<a:accent3><a:srgbClr val="E13B52"/></a:accent3><a:accent4><a:srgbClr val="D97706"/></a:accent4>'
            '<a:accent5><a:srgbClr val="2563EB"/></a:accent5><a:accent6><a:srgbClr val="818CF8"/></a:accent6>'
            '<a:hlink><a:srgbClr val="5B4DF1"/></a:hlink><a:folHlink><a:srgbClr val="4338CA"/></a:folHlink>'
            '</a:clrScheme>'
            '<a:fontScheme name="CausalTwin"><a:majorFont><a:latin typeface="Calibri"/></a:majorFont><a:minorFont><a:latin typeface="Calibri"/></a:minorFont></a:fontScheme>'
            '<a:fmtScheme name="CausalTwin"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
            '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
            '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
            '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
            '</a:fmtScheme></a:themeElements></a:theme>',
        )
        for i, sxml in enumerate(slides_xml, start=1):
            zf.writestr(f"ppt/slides/slide{i}.xml", sxml)
            zf.writestr(
                f"ppt/slides/_rels/slide{i}.xml.rels",
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                '</Relationships>',
            )
    return buf.getvalue()
