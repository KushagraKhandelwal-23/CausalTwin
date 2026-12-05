"""Company workspace configuration, multi-asset profiles, ROI math, and shift audit logs."""
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .plant import DATA

COMPANY_FILE = DATA / "company_config.json"
AUDIT_FILE = DATA / "audit_log.json"

_MEM_COMPANY: dict | None = None
_MEM_AUDIT: list[dict] | None = None


def _safe_write(path: Path, content: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        DATA.mkdir(exist_ok=True)
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
    except OSError:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass

DEFAULT_ASSETS = [
    {
        "id": "line-01",
        "name": "Line 01 · Bakery Packaging",
        "unit": "loaves",
        "upstream_label": "Infeed Belt",
        "bottleneck_label": "Bagger Station",
        "symptom_label": "Motor Current (A)",
        "queue": 18.0,
        "speed": 72.0,
        "capacity": 64.0,
        "reduction": 3,
        "target": 0.25,
        "floor": 62.0,
    },
    {
        "id": "line-02",
        "name": "Line 02 · Beverage Bottling",
        "unit": "bottles",
        "upstream_label": "Filler Conveyor",
        "bottleneck_label": "Capper Station",
        "symptom_label": "Drive Current (A)",
        "queue": 21.0,
        "speed": 76.0,
        "capacity": 66.0,
        "reduction": 6,
        "target": 0.20,
        "floor": 63.0,
    },
    {
        "id": "line-03",
        "name": "Line 03 · Parcel Sortation",
        "unit": "parcels",
        "upstream_label": "Induction Belt",
        "bottleneck_label": "Outbound Chute",
        "symptom_label": "Diverter Load (A)",
        "queue": 16.0,
        "speed": 70.0,
        "capacity": 62.0,
        "reduction": 4,
        "target": 0.25,
        "floor": 60.0,
    },
]

DEFAULT_COMPANY = {
    "company_name": "Acme Operations Corp",
    "cost_per_jam": 450.0,
    "unit_margin": 0.35,
    "shift_hours": 8.0,
    "alert_warn_pct": 20,
    "alert_crit_pct": 40,
    "active_asset_id": "line-01",
    "assets": DEFAULT_ASSETS,
}


def _load_company() -> dict:
    global _MEM_COMPANY
    if _MEM_COMPANY is not None:
        return _MEM_COMPANY
    if COMPANY_FILE.exists():
        try:
            raw = COMPANY_FILE.read_text(encoding="utf-8").strip()
            if raw:
                data = json.loads(raw)
                if not data.get("assets"):
                    data["assets"] = DEFAULT_ASSETS
                _MEM_COMPANY = data
                return _MEM_COMPANY
        except (OSError, json.JSONDecodeError):
            pass
    _MEM_COMPANY = json.loads(json.dumps(DEFAULT_COMPANY))
    _safe_write(COMPANY_FILE, json.dumps(_MEM_COMPANY, indent=2))
    return _MEM_COMPANY


def _save_company(data: dict) -> dict:
    global _MEM_COMPANY
    _MEM_COMPANY = data
    _safe_write(COMPANY_FILE, json.dumps(data, indent=2))
    return data


def get_company_state() -> dict:
    return _load_company()


def update_company_settings(patch: dict) -> dict:
    cfg = _load_company()
    for key in ("company_name", "cost_per_jam", "unit_margin", "shift_hours", "alert_warn_pct", "alert_crit_pct", "active_asset_id"):
        if key in patch and patch[key] is not None:
            cfg[key] = patch[key]
    return _save_company(cfg)


def add_company_asset(asset: dict) -> dict:
    cfg = _load_company()
    slug = f"line-{uuid.uuid4().hex[:6]}"
    new_asset = {
        "id": slug,
        "name": asset["name"].strip(),
        "unit": asset.get("unit", "units").strip() or "units",
        "upstream_label": asset.get("upstream_label", "Upstream Feed").strip() or "Upstream Feed",
        "bottleneck_label": asset.get("bottleneck_label", "Bottleneck Station").strip() or "Bottleneck Station",
        "symptom_label": asset.get("symptom_label", "Motor Current (A)").strip() or "Motor Current (A)",
        "queue": float(asset.get("queue", 18.0)),
        "speed": float(asset.get("speed", 72.0)),
        "capacity": float(asset.get("capacity", 64.0)),
        "reduction": int(asset.get("reduction", 5)),
        "target": float(asset.get("target", 0.25)),
        "floor": float(asset.get("floor", 62.0)),
    }
    cfg["assets"].append(new_asset)
    cfg["active_asset_id"] = slug
    _save_company(cfg)
    return {"company": cfg, "asset": new_asset}


def list_audit_logs() -> list[dict]:
    global _MEM_AUDIT
    if _MEM_AUDIT is not None:
        return _MEM_AUDIT
    if AUDIT_FILE.exists():
        try:
            raw = AUDIT_FILE.read_text(encoding="utf-8").strip()
            if raw:
                _MEM_AUDIT = json.loads(raw)
                return _MEM_AUDIT
        except (OSError, json.JSONDecodeError):
            pass
    _MEM_AUDIT = []
    return _MEM_AUDIT


def append_audit_log(entry: dict) -> list[dict]:
    global _MEM_AUDIT
    logs = list(list_audit_logs())
    item = {
        "id": uuid.uuid4().hex[:8],
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "operator": entry.get("operator", "Operator"),
        "asset_name": entry.get("asset_name", "Line 01"),
        "action": entry.get("action", "Approved speed adjustment"),
        "baseline_risk": float(entry.get("baseline_risk", 0.0)),
        "new_risk": float(entry.get("new_risk", 0.0)),
        "throughput": float(entry.get("throughput", 0.0)),
        "estimated_savings_usd": float(entry.get("estimated_savings_usd", 0.0)),
        "notes": entry.get("notes", ""),
    }
    logs.insert(0, item)
    logs = logs[:100]
    _MEM_AUDIT = logs
    _safe_write(AUDIT_FILE, json.dumps(logs, indent=2))
    return logs


def clear_audit_logs() -> list[dict]:
    global _MEM_AUDIT
    _MEM_AUDIT = []
    _safe_write(AUDIT_FILE, "[]")
    return []
