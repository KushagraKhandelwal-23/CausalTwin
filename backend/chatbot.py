"""Causal-engine-backed conversational query solver for CausalTwin."""
import re

from .company import get_company_state, list_audit_logs


def _extract_number(pattern: str, text: str):
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return None
    val = next((g for g in match.groups() if g is not None), None)
    return float(val) if val is not None else None


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _compute_roi_snapshot(company: dict, base_risk: float, fixed_risk: float, throughput: float) -> dict:
    shift_hrs = float(company.get("shift_hours", 8.0))
    cost_per_jam = float(company.get("cost_per_jam", 450.0))
    unit_margin = float(company.get("unit_margin", 0.35))
    risk_drop = max(0.0, base_risk - fixed_risk)
    jam_saved = risk_drop * shift_hrs * 2.0 * cost_per_jam
    output_val = throughput * 60.0 * shift_hrs * unit_margin
    warn = int(company.get("alert_warn_pct", 20))
    crit = int(company.get("alert_crit_pct", 40))
    risk_pct = fixed_risk * 100.0
    policy_state = "CRITICAL" if risk_pct >= crit else ("WARNING" if risk_pct >= warn else "COMPLIANT")
    return {
        "jam_saved": jam_saved,
        "output_val": output_val,
        "net_val": jam_saved + output_val,
        "policy_state": policy_state,
        "shift_hrs": shift_hrs,
        "cost_per_jam": cost_per_jam,
    }


def solve_query(twin, query: str, context: dict) -> dict:
    """Answer user questions using live causal inference, counterfactuals, ROI, and attribution."""
    q = (query or "").strip()
    low = q.lower()

    batch = int(context.get("batch", 90))
    if batch not in (30, 60, 90):
        batch = 90
    queue = float(context.get("queue", 18.0))
    speed = float(context.get("speed", 72.0))
    capacity = float(context.get("capacity", 64.0))
    reduction = int(context.get("reduction", 10))
    target = float(context.get("target", 0.25))
    floor = float(context.get("floor", 62.0))

    # Parse optional parameter overrides from natural language
    parsed_overrides = {}
    cut_val = _extract_number(
        r"(?:(?:cut|reduce|reduction|slow(?:\s+down)?)(?:\s+(?:infeed|speed|rate))*\s*(?:by|to|=)?\s*(\d+(?:\.\d+)?)\s*%?|(\d+(?:\.\d+)?)\s*%\s*(?:cut|reduction|slowdown))",
        q,
    )
    if cut_val is not None:
        reduction = int(_clamp(round(cut_val), 0, 20))
        parsed_overrides["reduction"] = reduction

    spd_val = _extract_number(r"(?:infeed|speed)\s*(?:is|to|at|=)?\s*(\d+(?:\.\d+)?)", q)
    if spd_val is not None and 40 <= spd_val <= 100:
        speed = _clamp(spd_val, 50.0, 90.0)
        parsed_overrides["speed"] = speed

    cap_val = _extract_number(r"(?:capacity|bagger(?:\s+cap(?:acity)?)?)\s*(?:is|to|at|=)?\s*(\d+(?:\.\d+)?)", q)
    if cap_val is not None and 40 <= cap_val <= 100:
        capacity = _clamp(cap_val, 45.0, 85.0)
        parsed_overrides["capacity"] = capacity

    q_val = _extract_number(r"queue\s*(?:is|to|at|=)?\s*(\d+(?:\.\d+)?)", q)
    if q_val is not None and 0 <= q_val <= 100:
        queue = _clamp(q_val, 0.0, 100.0)
        parsed_overrides["queue"] = queue

    run_match = re.search(r"(?:run|episode)\s*#?\s*(\d{1,3})", low)

    graph_data = twin.graph(batch)
    assess_data = twin.assess(batch, queue, speed, capacity, reduction, target, floor)
    company = get_company_state()
    base = assess_data["baseline"]
    sel = assess_data["selected"]
    rec = assess_data["recommendation"]
    diag = assess_data["diagnosis"]

    # 0. Master "Solve All Problems / Auto-Optimize / Fix Everything" handler
    if any(k in low for k in ("solve", "all problem", "fix every", "fix all", "auto fix", "autofix", "optimize", "best fix", "full solution")):
        val = twin.validate(batch)
        if rec:
            opt_cut = rec["reduction"]
            opt_res = rec["result"]
            drop_pp = (base["risk"] - opt_res["risk"]) * 100.0
            roi = _compute_roi_snapshot(company, base["risk"], opt_res["risk"], opt_res["throughput"])
            return {
                "reply": (
                    f"Full Causal Resolution Plan ({company.get('company_name', 'Plant Operations')}):\n"
                    f"1) Root Cause: {diag['root_cause']}\n"
                    f"2) False-Alarm Filter: Motor current correlation is r = {graph_data['motor_jam_correlation']:.2f}, "
                    f"but do(Motor +2.0 A) yields 0.0 pp risk reduction — ignored.\n"
                    f"3) Optimal Fix: Reduce infeed speed by {opt_cut}% → 5-min jam risk drops {base['risk']*100:.1f}% → {opt_res['risk']*100:.1f}% "
                    f"(-{drop_pp:.1f} pp) while holding throughput at {opt_res['throughput']:.1f}/min (meets ≤{target*100:.0f}% risk & ≥{floor:.1f}/min floor).\n"
                    f"4) Financial & Policy Impact: Saves ~${roi['jam_saved']:,.0f}/shift in jam costs (${roi['output_val']:,.0f} output protected) · Policy: {roi['policy_state']}.\n"
                    f"5) Validation: Holdout Risk MAE {val['risk_mae']*100:.1f} pp · Effect MAE {val['effect_mae']*100:.1f} pp."
                ),
                "badges": [
                    f"Optimal Fix: -{opt_cut}%",
                    f"Risk: {base['risk']*100:.1f}% → {opt_res['risk']*100:.1f}%",
                    f"Saves ~${roi['jam_saved']:,.0f}/shift",
                    f"Policy: {roi['policy_state']}",
                ],
                "suggested_controls": {
                    "queue": queue,
                    "speed": speed,
                    "capacity": capacity,
                    "reduction": opt_cut,
                },
                "followups": [
                    "Compare all intervention levers",
                    "Explain Run #92",
                    "Show shift ROI breakdown",
                ],
            }

        comp = twin.compare_interventions(batch, queue, speed, capacity, target, floor)
        cap_row = next((r for r in comp["rows"] if "Capacity" in r["name"]), None)
        roi = _compute_roi_snapshot(company, base["risk"], sel["risk"], sel["throughput"])
        extra_note = (
            f"Increasing bottleneck capacity (+7%) brings risk to {cap_row['risk']*100:.1f}% at {cap_row['throughput']:.1f}/min."
            if cap_row else "Increase bottleneck capacity or lower throughput floor."
        )
        return {
            "reply": (
                f"Full System Diagnosis ({company.get('company_name', 'Plant Operations')}):\n"
                f"1) Root Cause: {diag['root_cause']}\n"
                f"2) Constraint Alert: At Infeed {speed:.1f}/min vs Capacity {capacity:.1f}/min, no 0–20% speed cut satisfies both "
                f"≤{target*100:.0f}% risk and ≥{floor:.1f}/min throughput.\n"
                f"3) Recommended Structural Fix: {extra_note}\n"
                f"4) Current Selection (-{reduction}%): {sel['risk']*100:.1f}% risk, {sel['throughput']:.1f}/min · Policy: {roi['policy_state']}."
            ),
            "badges": [
                f"Baseline: {base['risk']*100:.1f}%",
                "Capacity Bottleneck",
                f"Policy: {roi['policy_state']}",
            ],
            "followups": [
                "Compare all intervention levers",
                "What if capacity is 68?",
                "How accurate is the model?",
            ],
        }

    # 1. Held-out episode root-cause attribution query
    if run_match:
        run_id = int(run_match.group(1))
        if twin.is_custom_dataset or (90 <= run_id <= 119):
            attr = twin.attribute_run(run_id, batch)
            return {
                "reply": (
                    f"{attr['summary']} "
                    f"Initial carryover queue contributed ~{attr['carryover_attribution_pct']:.0f}%. "
                    f"At Minute 5, infeed was {attr['min5_infeed']:.1f}/min vs bagger capacity {attr['min5_capacity']:.1f}/min."
                ),
                "badges": [
                    f"Run #{run_id}",
                    f"Peak Q: {attr['peak_queue']:.1f}",
                    f"Jams: {attr['jam_count']}",
                    f"Counterfactual Fix: -{attr['counterfactual_fix']['reduction']}%",
                ],
                "suggested_controls": {
                    "queue": round(attr["peak_queue"] * 0.45, 1),
                    "speed": round(attr["min5_infeed"], 1),
                    "capacity": round(attr["min5_capacity"], 1),
                    "reduction": attr["counterfactual_fix"]["reduction"],
                },
                "followups": [
                    "Solve all problems",
                    "Compare interventions on this state",
                    "Why does motor current not fix jams?",
                ],
            }
        return {
            "reply": f"Run #{run_id} is outside the 30 held-out test runs (valid range: Run #90 to Run #119). Ask about any run between #90 and #119 to inspect its root-cause attribution.",
            "badges": ["Held-out range: 90–119"],
            "followups": ["Explain Run #92", "Explain Run #105", "Solve all problems"],
        }

    # 2. Company ROI, Cost, Savings, Policy & Audit Log query
    if any(k in low for k in ("roi", "cost", "money", "save", "saving", "dollar", "$", "profit", "margin", "policy", "audit")):
        fixed_res = rec["result"] if rec else sel
        roi = _compute_roi_snapshot(company, base["risk"], fixed_res["risk"], fixed_res["throughput"])
        logs = list_audit_logs()
        return {
            "reply": (
                f"Company Financial & Policy Summary ({company.get('company_name', 'Operations')}):\n"
                f"• Jam Risk Reduction: {base['risk']*100:.1f}% → {fixed_res['risk']*100:.1f}%\n"
                f"• Estimated Jam Cost Avoided / {roi['shift_hrs']:.0f}h Shift: ${roi['jam_saved']:,.0f} (at ${roi['cost_per_jam']:,.0f}/jam)\n"
                f"• Protected Output Value: ${roi['output_val']:,.0f}/shift ({fixed_res['throughput']:.1f} units/min)\n"
                f"• Policy Status: {roi['policy_state']} · Audit Log Entries: {len(logs)}"
            ),
            "badges": [
                f"Saved: ${roi['jam_saved']:,.0f}/shift",
                f"Output: ${roi['output_val']:,.0f}",
                f"Policy: {roi['policy_state']}",
            ],
            "followups": ["Solve all problems", "Compare interventions", "Explain Run #92"],
        }

    # 3. Greeting / Help / Capabilities query
    if low in ("hi", "hello", "hey", "help") or any(k in low for k in ("what can you", "capabilities", "how do i", "guide")):
        return {
            "reply": (
                f"Hi! I'm Twin, your causal copilot for {company.get('company_name', 'your plant')}. I can solve all line problems at once or answer specific questions:\n"
                f"• \"Solve all problems\" — full root cause, gentlest fix & ROI savings\n"
                f"• \"What if I cut speed by 7%?\" or \"What if capacity is 68?\" — live counterfactual simulation\n"
                f"• \"Does motor current cause jams?\" — correlation vs causation proof\n"
                f"• \"Explain Run #92\" — held-out incident attribution\n"
                f"• \"Show shift ROI\" — financial impact & policy compliance"
            ),
            "badges": [f"Live Risk: {sel['risk']*100:.1f}%", f"Cut: -{reduction}%"],
            "followups": ["Solve all problems", "Why is it backing up?", "Show shift ROI", "Explain Run #92"],
        }

    # 4. Correlation vs Causation / Motor current question
    if any(k in low for k in ("motor", "current", "correlat", "symptom", "sensor", "bias", "conventional")):
        r_motor = graph_data["motor_jam_correlation"]
        r_infeed = graph_data["correlations"].get("Infeed rate", 0.0)
        rec_cut = rec["reduction"] if rec else reduction
        rec_drop = (base["risk"] - (rec["result"]["risk"] if rec else sel["risk"])) * 100
        return {
            "reply": (
                f"Motor current has a high observational correlation with jams (r = {r_motor:.2f}), whereas raw Infeed "
                f"correlation is only r = {r_infeed:.2f}. Conventional ML gets fooled by Motor current, but our causal graph "
                f"places Motor current downstream of Queue (Queue → Motor current, weight +{graph_data['edges'][3]['weight']:.2f}). "
                f"Intervening on Motor current (+2.0 A) yields 0.0 pp risk change, while cutting Infeed by {rec_cut}% lowers jam risk by {rec_drop:.1f} pp."
            ),
            "badges": [
                f"Motor r = {r_motor:.2f}",
                "do(Motor) = 0.0 pp",
                f"do(Infeed -{rec_cut}%) = -{rec_drop:.1f} pp",
            ],
            "followups": [
                "Solve all problems",
                "Compare all intervention levers",
                "How accurate is the causal model?",
            ],
        }

    # 5. Compare levers / parameter X vs parameter Z
    if any(k in low for k in ("compare", "lever", "which parameter", "versus", "vs", "options", "alternative")):
        comp = twin.compare_interventions(batch, queue, speed, capacity, target, floor)
        lines = [
            f"• {r['name']}: {r['risk'] * 100:.1f}% risk ({r['risk_delta_pp']:+.1f} pp), {r['throughput']:.1f}/min — {r['note']}"
            for r in comp["rows"]
        ]
        return {
            "reply": "Causal comparison across candidate interventions on your current operating point:\n" + "\n".join(lines),
            "badges": [f"Baseline: {base['risk'] * 100:.1f}%", f"Cap: {capacity:.1f}/min"],
            "followups": [
                "Solve all problems",
                "Why is the system failing?",
                "Explain Run #92",
            ],
        }

    # 6. Model validation / confidence / bootstrap interval
    if any(k in low for k in ("accura", "valid", "confiden", "mae", "error", "trust", "bootstrap", "interval")):
        val = twin.validate(batch)
        ci_low, ci_high = assess_data["risk_reduction_interval"]
        return {
            "reply": (
                f"Evaluated on {val['holdout_runs']} unseen plant runs (using {graph_data['runs']} training runs): "
                f"Baseline jam risk MAE is {val['risk_mae'] * 100:.1f} pp, and causal effect MAE for a {val['intervention']}% "
                f"speed reduction is {val['effect_mae'] * 100:.1f} pp. For your current {reduction}% cut, the 90% bootstrap "
                f"confidence interval for risk reduction is {ci_low * 100:.1f} pp to {ci_high * 100:.1f} pp."
            ),
            "badges": [
                f"Risk MAE: {val['risk_mae'] * 100:.1f} pp",
                f"Effect MAE: {val['effect_mae'] * 100:.1f} pp",
                f"90% CI: {ci_low * 100:.1f}–{ci_high * 100:.1f} pp",
            ],
            "followups": [
                "Solve all problems",
                "What is the smallest fix?",
                "Compare interventions",
            ],
        }

    # 7. What-if simulation with parsed parameters
    if parsed_overrides or any(k in low for k in ("what if", "what-if", "simulat", "predict", "happen")):
        drop_pp = (base["risk"] - sel["risk"]) * 100
        ci_low, ci_high = assess_data["risk_reduction_interval"]
        meets = sel["risk"] <= target and sel["throughput"] >= floor
        rec_note = (
            f" Minimum feasible fix for your targets (≤{target * 100:.0f}% risk, ≥{floor:.1f}/min) is {rec['reduction']}%."
            if rec else " No 0–20% speed cut meets both targets from this state."
        )
        return {
            "reply": (
                f"Under Queue={queue:.1f}, Infeed={speed:.1f}/min, Capacity={capacity:.1f}/min with a {reduction}% speed cut: "
                f"minute-5 jam risk moves from {base['risk'] * 100:.1f}% → {sel['risk'] * 100:.1f}% ({drop_pp:+.1f} pp change, "
                f"90% CI: {ci_low * 100:.1f}–{ci_high * 100:.1f} pp) at {sel['throughput']:.1f} loaves/min throughput. "
                f"Status: {'Meets targets' if meets else 'Misses targets'}.{rec_note}"
            ),
            "badges": [
                f"Risk: {sel['risk'] * 100:.1f}%",
                f"Drop: {drop_pp:.1f} pp",
                f"Throughput: {sel['throughput']:.1f}/m",
            ],
            "suggested_controls": {
                "queue": queue,
                "speed": speed,
                "capacity": capacity,
                "reduction": reduction,
            },
            "followups": [
                "Solve all problems",
                "Compare all intervention levers",
                "How accurate is this prediction?",
            ],
        }

    # 8. Default: Root Cause ("Why is it failing?") & Smallest Fix Recommendation
    if rec:
        rec_cut = rec["reduction"]
        rec_res = rec["result"]
        rec_drop = (base["risk"] - rec_res["risk"]) * 100
        roi = _compute_roi_snapshot(company, base["risk"], rec_res["risk"], rec_res["throughput"])
        reply = (
            f"Here's what's driving the backup: {diag['root_cause']} "
            f"My gentlest recommendation is to slow the infeed belt by {rec_cut}% — that drops minute-5 jam risk by {rec_drop:.1f} pp "
            f"({base['risk'] * 100:.1f}% → {rec_res['risk'] * 100:.1f}%) while keeping output at {rec_res['throughput']:.1f} loaves/min "
            f"and saving ~${roi['jam_saved']:,.0f}/shift. By contrast, nudging downstream Motor current (+2.0 A) gives 0.0 pp improvement."
        )
        suggested = {"queue": queue, "speed": speed, "capacity": capacity, "reduction": rec_cut}
        badges = [
            f"Smallest Fix: -{rec_cut}%",
            f"Risk: {base['risk'] * 100:.1f}% → {rec_res['risk'] * 100:.1f}%",
            f"Saved: ~${roi['jam_saved']:,.0f}/shift",
        ]
    else:
        reply = (
            f"Root cause: {diag['root_cause']} "
            f"At {speed:.1f}/min infeed vs {capacity:.1f}/min bagger capacity, no 0–20% speed cut satisfies both "
            f"≤{target * 100:.0f}% jam risk and ≥{floor:.1f}/min throughput. Increasing bagger capacity or lowering the throughput floor is required."
        )
        suggested = None
        badges = [f"Baseline Risk: {base['risk'] * 100:.1f}%", "No 0–20% cut meets both targets"]

    return {
        "reply": reply,
        "badges": badges,
        "suggested_controls": suggested,
        "followups": [
            "Solve all problems",
            "What if I cut speed by 7%?",
            "Show shift ROI",
            "Explain Run #92",
        ],
    }
