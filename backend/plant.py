"""Synthetic plant used to generate training data and independent evaluation runs."""
import csv
import math
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[1] / "data"


def jam_probability(queue):
    return 1 / (1 + math.exp(-(queue - 33) / 5))


def generate():
    """Create separate telemetry and event feeds with randomized speed trials."""
    rng = np.random.default_rng(461)
    telemetry, events = [], []
    for run in range(120):
        queue = float(rng.uniform(0, 20))
        # Random assignment is independent of queue and bagger capacity.
        reduction = int(rng.choice([0, 4, 8, 12, 16]))
        speed = float(rng.uniform(69, 76))
        capacity = float(rng.uniform(59, 69))
        for minute in range(24):
            infeed = speed * (1 - reduction / 100) if minute >= 8 else speed
            bagger = capacity if minute >= 5 else capacity + 8
            queue_before = queue
            queue = max(0.0, 0.82 * queue_before + infeed - bagger + rng.normal(0, 1.2))
            current = 3.2 + 0.12 * queue + rng.normal(0, 0.38)
            telemetry.append({
                "run": run, "minute": minute, "queue_before": round(queue_before, 5),
                "infeed": round(infeed, 5), "bagger_capacity": round(bagger, 5),
                "queue": round(queue, 5), "motor_current": round(current, 5),
            })
            labels = []
            if minute == 5:
                labels.append(("bagger_slowdown", "Bagger capacity reduced"))
            if minute == 8:
                labels.append(("speed_trial", f"Randomized infeed reduction of {reduction}%"))
            if rng.random() < jam_probability(queue):
                labels.append(("jam_alert", "Synthetic jam event"))
            events.extend(dict(run=run, minute=minute, event=kind, detail=detail)
                          for kind, detail in labels)
    DATA.mkdir(exist_ok=True)
    for name, rows in (("telemetry.csv", telemetry), ("events.csv", events)):
        with (DATA / name).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def truth(queue, speed, capacity, noise):
    """Paired holdout rollouts use identical disturbance sequences per action."""
    for shock in noise:
        queue = max(0.0, 0.82 * queue + speed - capacity + shock)
    return jam_probability(queue)


if __name__ == "__main__":
    generate()
