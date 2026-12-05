"""Learn a constrained causal graph and simulate interventions on its equations."""
import csv
import io
from dataclasses import dataclass

import numpy as np

from .plant import DATA, jam_probability, truth

FEATURES = ("queue_before", "infeed", "bagger_capacity", "queue", "motor_current")
HORIZON = 5
MAX_REDUCTION = 20
DRAWS = 96


def sigmoid(logits):
    return 1 / (1 + np.exp(-np.clip(logits, -40, 40)))


def load():
    with (DATA / "events.csv").open(newline="", encoding="utf-8") as file:
        events = list(csv.DictReader(file))
    jams = {(row["run"], row["minute"]) for row in events if row["event"] == "jam_alert"}
    with (DATA / "telemetry.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    data = np.array([[*(float(row[key]) for key in FEATURES),
                      float((row["run"], row["minute"]) in jams)] for row in rows])
    runs = np.array([int(row["run"]) for row in rows])
    return data.reshape(len(np.unique(runs)), -1, len(FEATURES) + 1)


@dataclass
class Model:
    queue_weights: np.ndarray
    current_weights: np.ndarray
    risk_weights: np.ndarray
    shock_sd: float
    current_correlation: float
    correlations: dict[str, float]


def _safe_corr(x, y):
    if len(x) < 2 or float(np.std(x)) == 0.0 or float(np.std(y)) == 0.0:
        return 0.0
    val = float(np.corrcoef(x, y)[0, 1])
    return 0.0 if np.isnan(val) else val


def fit(episodes):
    queue_before, infeed, capacity, queue, current, jam = episodes.reshape(-1, 6).T
    design = np.column_stack([np.ones(len(queue)), queue_before, infeed, capacity])
    # Fit a censored transition: observations at zero contribute only when the
    # current linear prediction is above the physical queue floor.
    weights = np.linalg.lstsq(design, queue, rcond=None)[0]
    for _ in range(8):
        active = (queue > 0) | (design @ weights > 0)
        if not np.any(active):
            break
        weights = np.linalg.lstsq(design[active], queue[active], rcond=None)[0]
    residual = queue - np.maximum(0, design @ weights)
    queue_design = np.column_stack([np.ones(len(queue)), queue])
    current_weights = np.linalg.lstsq(queue_design, current, rcond=None)[0]

    # Regularized Newton updates for P(jam event | queue).
    scaled = np.column_stack([np.ones(len(queue)), (queue - 30) / 10])
    coefficients = np.zeros(2)
    penalty = 0.05 * np.eye(2)
    for _ in range(16):
        p = sigmoid(scaled @ coefficients)
        information = scaled.T @ (scaled * (p * (1 - p))[:, None]) + penalty
        coefficients += np.linalg.solve(information, scaled.T @ (jam - p) - penalty @ coefficients)
    correlations = {
        "Previous queue": _safe_corr(queue_before, jam),
        "Infeed rate": _safe_corr(infeed, jam),
        "Bagger capacity": _safe_corr(capacity, jam),
        "Queue": _safe_corr(queue, jam),
        "Motor current": _safe_corr(current, jam),
    }
    return Model(weights, current_weights, coefficients, float(np.std(residual)),
                 correlations["Motor current"], correlations)


def forecast(model, queue, speed, capacity, reduction, shocks):
    """Override the infeed rate, then propagate the queue and risk equations."""
    state = np.full(shocks.shape[0], queue, dtype=float)
    actual_speed = speed * (1 - reduction / 100)
    intercept, lag, upstream, downstream = model.queue_weights
    risk_intercept, risk_slope = model.risk_weights
    risks, queues, throughput = [], [], []
    for noise in shocks.T:
        throughput.append(float(np.minimum(capacity, actual_speed + state).mean()))
        state = np.maximum(0, intercept + lag * state + upstream * actual_speed
                           + downstream * capacity + noise * model.shock_sd)
        risks.append(float(sigmoid(risk_intercept + risk_slope * (state - 30) / 10).mean()))
        queues.append(float(state.mean()))
    return {"risk": risks[-1], "risk_curve": risks, "queue_curve": queues,
            "throughput": float(np.mean(throughput)), "infeed": actual_speed,
            "motor_current": float(model.current_weights[0] + model.current_weights[1] * queues[-1])}


class Twin:
    def __init__(self):
        rng = np.random.default_rng(130)
        self.shocks = rng.normal(size=(DRAWS, HORIZON))
        self.reset_dataset()

    def _init_from_episodes(self, episodes_list, source_label: str, is_custom: bool):
        self.source_label = source_label
        self.is_custom_dataset = is_custom
        self.extra_episodes = []
        if not is_custom and isinstance(episodes_list, np.ndarray):
            self.training, self.holdout = episodes_list[:90], episodes_list[90:]
        else:
            split = max(1, int(len(episodes_list) * 0.75)) if len(episodes_list) >= 4 else len(episodes_list)
            self.training = episodes_list[:split]
            self.holdout = episodes_list[split:] if split < len(episodes_list) else episodes_list[-1:]
        self.snapshots = {}
        for count in (30, 60, 90):
            prefix = self.training[:min(count, len(self.training))]
            self.snapshots[count] = self._build_snapshot(prefix, count)

    def reset_dataset(self):
        data = load()
        self._init_from_episodes(data, "Bundled Plant Telemetry (120 shifts)", False)
        return {
            "source": self.source_label,
            "is_custom": self.is_custom_dataset,
            "training_runs": len(self.training),
            "holdout_runs": len(self.holdout),
        }

    def ingest_custom_csv(self, csv_text: str, filename: str = "company_telemetry.csv"):
        """Parse company telemetry CSV, refit structural equations, and return corpus summary."""
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        required = set(FEATURES) | {"run", "minute"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            missing = sorted(required - set(reader.fieldnames or []))
            raise ValueError(f"CSV missing required columns: {', '.join(missing)}")

        grouped: dict[str, list[tuple[int, list[float]]]] = {}
        total_rows = 0
        for row in reader:
            total_rows += 1
            run_key = str(row["run"]).strip()
            minute_val = int(float(row["minute"]))
            q = float(row["queue"])
            jam_raw = row.get("jam")
            jam_val = float(jam_raw) if jam_raw not in (None, "") else (1.0 if q >= 33.0 else 0.0)
            vec = [*(float(row[k]) for k in FEATURES), 1.0 if jam_val >= 0.5 else 0.0]
            grouped.setdefault(run_key, []).append((minute_val, vec))

        if total_rows < 6 or not grouped:
            raise ValueError("CSV must contain at least 6 telemetry rows.")

        episodes = []
        for run_key in grouped:
            ordered = [vec for _, vec in sorted(grouped[run_key], key=lambda item: item[0])]
            episodes.append(np.array(ordered, dtype=float))

        arr = np.concatenate(episodes, axis=0)
        # Keep episode list as uniform-or-concatenated; _build_snapshot supports list of arrays via np.concatenate
        self._init_from_episodes_list(episodes, f"Company CSV: {filename} ({len(episodes)} shifts)")
        return {
            "source": self.source_label,
            "is_custom": True,
            "rows": total_rows,
            "runs": len(episodes),
            "training_runs": len(self.training),
            "holdout_runs": len(self.holdout),
            "jam_events": int(arr[:, 5].sum()),
        }

    def _init_from_episodes_list(self, episodes_list: list[np.ndarray], source_label: str):
        self.source_label = source_label
        self.is_custom_dataset = True
        self.extra_episodes = []
        n = len(episodes_list)
        split = max(1, int(n * 0.75)) if n >= 4 else n
        self.training = episodes_list[:split]
        self.holdout = episodes_list[split:] if split < n else episodes_list[-1:]
        self.snapshots = {}
        for count in (30, 60, 90):
            prefix = self.training[:min(count, len(self.training))]
            self.snapshots[count] = self._build_snapshot(prefix, count)

    def _build_snapshot(self, batch, seed_offset=0):
        rng = np.random.default_rng(130 + seed_offset)
        n = len(batch)
        if isinstance(batch, np.ndarray):
            models = [fit(batch[rng.integers(0, n, n)]) for _ in range(20)]
            return (fit(batch), models)
        stacked = np.concatenate(batch, axis=0)
        models = [
            fit(np.concatenate([batch[i] for i in rng.integers(0, n, n)], axis=0))
            for _ in range(20)
        ]
        return (fit(stacked), models)

    def ingest_episode(self, mode="fault", custom_row=None):
        """Ingest a new synthetic or custom observation episode and refit the live model."""
        idx = len(self.extra_episodes) + 1
        rng = np.random.default_rng(900 + idx)
        if custom_row is not None:
            # Broadcast or step-simulate 24 minutes starting from custom operating point
            q = float(custom_row["queue"])
            spd = float(custom_row["speed"])
            cap = float(custom_row["capacity"])
            cur_bias = float(custom_row.get("motor_bias", 0.0))
            rows = []
            for m in range(24):
                qb = q
                q = max(0.0, 0.82 * qb + spd - cap + rng.normal(0, 1.2))
                cur = 3.2 + 0.12 * q + cur_bias + rng.normal(0, 0.35)
                jam = 1.0 if rng.random() < jam_probability(q) else 0.0
                rows.append([qb, spd, cap, q, cur, jam])
            ep = np.array(rows, dtype=float)
        else:
            q = float(rng.uniform(10, 22) if mode == "fault" else rng.uniform(2, 10))
            reduction = int(rng.choice([0, 4]) if mode == "fault" else rng.choice([8, 12, 16]))
            spd = float(rng.uniform(72, 76) if mode == "fault" else rng.uniform(68, 72))
            cap = float(rng.uniform(58, 62) if mode == "fault" else rng.uniform(65, 70))
            rows = []
            for m in range(24):
                inf = spd * (1 - reduction / 100) if m >= 8 else spd
                bag = cap if m >= 5 else cap + 8
                qb = q
                q = max(0.0, 0.82 * qb + inf - bag + rng.normal(0, 1.2))
                cur = 3.2 + 0.12 * q + rng.normal(0, 0.38)
                jam = 1.0 if rng.random() < jam_probability(q) else 0.0
                rows.append([qb, inf, bag, q, cur, jam])
            ep = np.array(rows, dtype=float)
        self.extra_episodes.append(ep)
        if isinstance(self.training, np.ndarray):
            extra_arr = np.stack(self.extra_episodes, axis=0)
            full_batch = np.concatenate([self.training, extra_arr], axis=0)
        else:
            full_batch = list(self.training) + list(self.extra_episodes)
        self.snapshots[90] = self._build_snapshot(full_batch, len(full_batch))
        return {"total_runs": len(full_batch), "added_runs": len(self.extra_episodes),
                "mode": mode, "peak_queue": float(ep[:, 3].max()),
                "jam_events": int(ep[:, 5].sum())}

    def reset_stream(self):
        self.extra_episodes = []
        self.snapshots[90] = self._build_snapshot(self.training, 90)
        return {"total_runs": len(self.training), "added_runs": 0}

    def graph(self, count):
        model, bootstrap = self.snapshots[count]
        base_n = min(count, len(self.training))
        effective_runs = base_n + (len(self.extra_episodes) if count == 90 else 0)
        edges = []
        relations = [
            ("Previous queue", "Queue", "queue_weights", 1, "Lagged transition"),
            ("Infeed rate", "Queue", "queue_weights", 2, "Randomized speed trials"),
            ("Bagger capacity", "Queue", "queue_weights", 3, "Process assumption + telemetry"),
            ("Queue", "Motor current", "current_weights", 1, "Process assumption + telemetry"),
            ("Queue", "Jam risk", "risk_weights", 1, "Event model, per 10 loaves"),
        ]
        for parent, child, field, index, evidence in relations:
            estimates = [getattr(item, field)[index] for item in bootstrap]
            low, high = np.quantile(estimates, [0.05, 0.95])
            edges.append({"parent": parent, "child": child,
                          "weight": float(getattr(model, field)[index]),
                          "interval": [float(low), float(high)], "evidence": evidence,
                          "supported": bool(low * high > 0)})
        return {"runs": effective_runs, "edges": edges,
                "motor_jam_correlation": model.current_correlation,
                "correlations": model.correlations}

    def assess(self, count, queue, speed, capacity, reduction, target, floor):
        model, bootstrap = self.snapshots[count]
        def run(action):
            return forecast(model, queue, speed, capacity, action, self.shocks)

        candidates = [run(action) for action in range(MAX_REDUCTION + 1)]
        feasible = [i for i, item in enumerate(candidates)
                    if item["risk"] <= target and item["throughput"] >= floor]
        best = feasible[0] if feasible else None
        selected = candidates[reduction]
        differences = []
        for sample in bootstrap:
            before = forecast(sample, queue, speed, capacity, 0, self.shocks)["risk"]
            after = forecast(sample, queue, speed, capacity, reduction, self.shocks)["risk"]
            differences.append(before - after)

        baseline = candidates[0]
        net_flow = float(speed - capacity)
        capacity_boost = forecast(model, queue, speed, capacity * 1.07, 0, self.shocks)
        infeed_seven = candidates[min(7, MAX_REDUCTION)]
        focus_action = best if best is not None else reduction
        focus_result = candidates[focus_action]
        risk_drop_pp = (baseline["risk"] - focus_result["risk"]) * 100
        status = "critical" if baseline["risk"] > max(target, 0.5) else ("elevated" if baseline["risk"] > target else "nominal")
        if net_flow > 0:
            root_cause = (f"Infeed ({speed:.1f}/min) exceeds bagger capacity ({capacity:.1f}/min) by "
                          f"+{net_flow:.1f} loaves/min, accumulating queue toward {baseline['queue_curve'][-1]:.1f} loaves.")
        else:
            root_cause = (f"Initial queue ({queue:.1f} loaves) decays slowly under lagged persistence "
                          f"({model.queue_weights[1]:.2f}/min) while capacity ({capacity:.1f}/min) absorbs inflow.")
        counterfactual_statement = (
            f"Reducing infeed speed by {focus_action}% lowers jam risk by {risk_drop_pp:.1f} pp "
            f"({baseline['risk'] * 100:.1f}% → {focus_result['risk'] * 100:.1f}%), while changing "
            f"Motor current (+2.0 A) produces 0.0 pp improvement (downstream symptom)."
        )
        candidate_sweep = [
            {"reduction": i, "risk": item["risk"], "throughput": item["throughput"],
             "queue": item["queue_curve"][-1], "feasible": i in feasible}
            for i, item in enumerate(candidates)
        ]
        levers = [
            {"name": "Infeed speed (-7%)", "causal": True,
             "risk_delta": float(infeed_seven["risk"] - baseline["risk"]),
             "note": "Upstream control lever (randomized trial evidence)"},
            {"name": "Bagger capacity (+7%)", "causal": True,
             "risk_delta": float(capacity_boost["risk"] - baseline["risk"]),
             "note": "Downstream bottleneck capacity"},
            {"name": "Motor current (+2 A)", "causal": False,
             "risk_delta": 0.0,
             "note": f"Downstream sensor symptom (r = {model.current_correlation:.2f}, zero do-effect)"},
        ]
        return {"baseline": baseline, "selected": selected,
                "risk_reduction_interval": np.quantile(differences, [0.05, 0.95]).tolist(),
                "recommendation": None if best is None else {
                    "reduction": best, "result": candidates[best],
                    "smaller": candidates[best - 1] if best else None},
                "candidate_count": len(candidates),
                "candidates": candidate_sweep,
                "diagnosis": {
                    "status": status,
                    "net_flow": net_flow,
                    "root_cause": root_cause,
                    "counterfactual_statement": counterfactual_statement,
                    "levers": levers,
                },
                "sensor_bias_test": {"before": selected["motor_current"],
                                     "after": selected["motor_current"] + 2,
                                     "risk": selected["risk"]}}

    def validate(self, count):
        model, _ = self.snapshots[count]
        state_errors, effect_errors = [], []
        for episode in self.holdout:
            pick = min(7, len(episode) - 1)
            _, speed, capacity, queue, _, _ = episode[pick]
            def predict(action):
                return forecast(model, queue, speed, capacity, action, self.shocks)["risk"]

            def reference(action):
                return float(np.mean([truth(queue, speed * (1 - action / 100), capacity, path * 1.2)
                                      for path in self.shocks]))

            before, after = predict(0), predict(10)
            true_before, true_after = reference(0), reference(10)
            state_errors.append(abs(before - true_before))
            effect_errors.append(abs((before - after) - (true_before - true_after)))
        return {"holdout_runs": len(state_errors), "risk_mae": float(np.mean(state_errors)),
                "effect_mae": float(np.mean(effect_errors)), "intervention": 10}

    def compare_interventions(self, count, queue, speed, capacity, target, floor):
        """Compare diverse causal and non-causal do(...) interventions side by side."""
        model, _ = self.snapshots[count]
        base = forecast(model, queue, speed, capacity, 0, self.shocks)
        specs = [
            ("do(Infeed -3%)", "Infeed speed", True, forecast(model, queue, speed, capacity, 3, self.shocks),
             "Minimal upstream slowdown"),
            ("do(Infeed -7%)", "Infeed speed", True, forecast(model, queue, speed, capacity, 7, self.shocks),
             "Moderate upstream slowdown"),
            ("do(Infeed -10%)", "Infeed speed", True, forecast(model, queue, speed, capacity, 10, self.shocks),
             "Strong upstream slowdown"),
            ("do(Bagger cap +7%)", "Bagger capacity", True, forecast(model, queue, speed, capacity * 1.07, 0, self.shocks),
             "Relieves downstream bottleneck"),
            ("do(Clear queue -8)", "Initial buffer", True, forecast(model, max(0.0, queue - 8), speed, capacity, 0, self.shocks),
             "One-time buffer purge (temporary)"),
            ("do(Motor sensor -2 A)", "Motor current", False, base,
             "Downstream symptom — zero causal effect"),
        ]
        rows = []
        for name, param, causal, res, note in specs:
            rows.append({
                "name": name,
                "parameter": param,
                "causal": causal,
                "risk": res["risk"],
                "risk_delta_pp": float((res["risk"] - base["risk"]) * 100),
                "throughput": res["throughput"],
                "feasible": bool(res["risk"] <= target and res["throughput"] >= floor),
                "note": note,
            })
        return {"baseline_risk": base["risk"], "baseline_throughput": base["throughput"], "rows": rows}

    def attribute_run(self, run_id, count=90):
        """Attribute root causes for a held-out run (90..119) and compute counterfactual prevention."""
        model, _ = self.snapshots[count]
        if self.is_custom_dataset:
            idx = min(max(0, run_id - 90), len(self.holdout) - 1)
        else:
            idx = run_id - 90
            if idx < 0 or idx >= len(self.holdout):
                raise ValueError("run must be between 90 and 119")
        ep = self.holdout[idx]
        # columns: queue_before, infeed, bagger_capacity, queue, motor_current, jam
        q_before, inf, cap, q_obs, _, jam = ep.T
        risk_i, risk_s = model.risk_weights
        probs = [float(sigmoid(risk_i + risk_s * (q - 30) / 10)) for q in q_obs]
        peak_min = int(np.argmax(q_obs))
        peak_q = float(q_obs[peak_min])
        peak_risk = probs[peak_min]
        jam_count = int(jam.sum())

        # Decompose queue driver at peak minute into inflow surplus vs carryover vs noise
        net_flows = np.maximum(0.0, inf - cap)
        surplus_share = float(np.sum(net_flows[:peak_min + 1]))
        lag_weight = float(model.queue_weights[1])
        carryover_share = float(q_obs[0] * (lag_weight ** (peak_min + 1)))
        total_driver = max(1e-6, surplus_share + carryover_share)
        inflow_pct = min(100.0, 100.0 * surplus_share / total_driver)

        # Counterfactual: what speed cut at minute 5 would have prevented peak risk > 0.25?
        m_pick = min(5, len(q_obs) - 1)
        q5, s5, c5 = float(q_obs[m_pick]), float(inf[m_pick]), float(cap[m_pick])
        cf_base = forecast(model, q5, s5, c5, 0, self.shocks)
        best_cut = None
        for act in range(MAX_REDUCTION + 1):
            res = forecast(model, q5, s5, c5, act, self.shocks)
            if res["risk"] <= 0.25:
                best_cut = {"reduction": act, "risk": res["risk"], "throughput": res["throughput"]}
                break
        if best_cut is None:
            res = forecast(model, q5, s5, c5, MAX_REDUCTION, self.shocks)
            best_cut = {"reduction": MAX_REDUCTION, "risk": res["risk"], "throughput": res["throughput"]}

        return {
            "run": run_id,
            "peak_minute": peak_min,
            "peak_queue": peak_q,
            "peak_risk": peak_risk,
            "jam_count": jam_count,
            "min5_infeed": s5,
            "min5_capacity": c5,
            "inflow_attribution_pct": inflow_pct,
            "carryover_attribution_pct": 100.0 - inflow_pct,
            "counterfactual_base_risk": cf_base["risk"],
            "counterfactual_fix": best_cut,
            "summary": (
                f"Run #{run_id} peaked at Minute {peak_min} ({peak_q:.1f} loaves, {peak_risk * 100:.1f}% risk, "
                f"{jam_count} jams). Infeed-over-capacity surplus accounted for ~{inflow_pct:.0f}% of buildup. "
                f"A {best_cut['reduction']}% speed cut at Minute 5 drops 5-min risk from "
                f"{cf_base['risk'] * 100:.1f}% → {best_cut['risk'] * 100:.1f}%."
            ),
        }
