"""FastAPI app serving the dashboard and its API from one local address."""
import csv
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .auth import (
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    authenticate,
    demo_user,
    register_user,
    sign_session,
    social_authenticate,
    verify_session,
)
from .chatbot import solve_query
from .company import (
    add_company_asset,
    append_audit_log,
    clear_audit_logs,
    get_company_state,
    list_audit_logs,
    update_company_settings,
)
from .engine import MAX_REDUCTION, Twin
from .plant import DATA
from .pptx_export import build_pptx_bytes

app = FastAPI(title="CausalTwin")
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
app.mount("/assets", StaticFiles(directory=FRONTEND), name="assets")
Batch = Literal[30, 60, 90]


@lru_cache(maxsize=1)
def twin():
    return Twin()


class Scenario(BaseModel):
    batch: Batch = 90
    queue: Annotated[float, Field(ge=0, le=100)] = 18
    speed: Annotated[float, Field(ge=50, le=90)] = 72
    capacity: Annotated[float, Field(ge=45, le=85)] = 64
    reduction: Annotated[int, Field(ge=0, le=MAX_REDUCTION)] = 10
    target: Annotated[float, Field(gt=0, lt=1)] = 0.25
    floor: Annotated[float, Field(ge=0, le=85)] = 62


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=4, max_length=120)


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=4, max_length=120)
    role: str = Field(default="Operations Engineer", max_length=60)


class SocialAuthRequest(BaseModel):
    provider: Literal["google", "facebook", "linkedin"]
    email: str = Field(min_length=3, max_length=120)
    name: str = Field(min_length=2, max_length=80)


def _set_session(response: Response, user: dict) -> dict:
    token = sign_session(user)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"user": user}


@app.get("/")
def landing():
    return FileResponse(FRONTEND / "landing.html")


@app.get("/pitch")
def pitch_deck():
    return FileResponse(FRONTEND / "pitch.html")


@app.get("/login")
def login_page(request: Request):
    if verify_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/app", status_code=302)
    return FileResponse(FRONTEND / "login.html")


@app.get("/app")
def dashboard(request: Request):
    if not verify_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/login?next=/app", status_code=302)
    return FileResponse(FRONTEND / "index.html")


@app.get("/api/auth/me")
def auth_me(request: Request):
    user = verify_session(request.cookies.get(SESSION_COOKIE))
    return {"authenticated": bool(user), "user": user}


@app.post("/api/auth/login")
def auth_login(payload: LoginRequest, response: Response):
    user = authenticate(payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return _set_session(response, user)


@app.post("/api/auth/register")
def auth_register(payload: RegisterRequest, response: Response):
    try:
        user = register_user(payload.name, payload.email, payload.password, payload.role)
    except ValueError as err:
        raise HTTPException(status_code=409, detail=str(err)) from err
    return _set_session(response, user)


@app.post("/api/auth/demo")
def auth_demo(response: Response):
    return _set_session(response, demo_user())


@app.post("/api/auth/social")
def auth_social(payload: SocialAuthRequest, response: Response):
    try:
        user = social_authenticate(payload.provider, payload.email, payload.name)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    return _set_session(response, user)


@app.post("/api/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie(key=SESSION_COOKIE, path="/")
    return {"ok": True}


@app.get("/api/graph")
def graph(batch: Annotated[int, Query()] = 90):
    if batch not in (30, 60, 90):
        raise HTTPException(status_code=422, detail="batch must be 30, 60, or 90")
    return twin().graph(batch)


@app.post("/api/scenario")
def scenario(payload: Scenario):
    return twin().assess(payload.batch, payload.queue, payload.speed, payload.capacity,
                         payload.reduction, payload.target, payload.floor)


@app.get("/api/validation")
def validation(batch: Annotated[int, Query()] = 90):
    if batch not in (30, 60, 90):
        raise HTTPException(status_code=422, detail="batch must be 30, 60, or 90")
    return twin().validate(batch)


@app.get("/api/data/{feed}")
def dataset(feed: Literal["telemetry", "events"]):
    return FileResponse(DATA / f"{feed}.csv", media_type="text/csv",
                        filename=f"{feed}.csv")


@app.get("/api/runs")
def heldout_runs():
    stats = {r: {"run": r, "max_queue": 0.0, "jam_count": 0, "trial": ""} for r in range(90, 120)}
    with (DATA / "telemetry.csv").open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            run = int(row["run"])
            if run in stats:
                stats[run]["max_queue"] = max(stats[run]["max_queue"], float(row["queue"]))
    with (DATA / "events.csv").open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            run = int(row["run"])
            if run in stats:
                if row["event"] == "jam_alert":
                    stats[run]["jam_count"] += 1
                elif row["event"] == "speed_trial":
                    stats[run]["trial"] = row["detail"]
    return {"runs": list(stats.values())}


@app.get("/api/replay")
def replay(run: Annotated[int, Query(ge=0, le=119)] = 90):
    with (DATA / "telemetry.csv").open(newline="", encoding="utf-8") as file:
        readings = [
            {"minute": int(row["minute"]), **{key: float(row[key]) for key in
             ("queue", "infeed", "bagger_capacity", "motor_current")}}
            for row in csv.DictReader(file) if int(row["run"]) == run
        ]
    with (DATA / "events.csv").open(newline="", encoding="utf-8") as file:
        events = [{"minute": int(row["minute"]), "detail": row["detail"]}
                  for row in csv.DictReader(file) if int(row["run"]) == run]
    return {"run": run, "readings": readings, "events": events}


class IngestRequest(BaseModel):
    mode: Literal["fault", "balanced", "custom"] = "fault"
    queue: Annotated[float, Field(ge=0, le=100)] = 20.0
    speed: Annotated[float, Field(ge=50, le=90)] = 74.0
    capacity: Annotated[float, Field(ge=45, le=85)] = 60.0
    motor_bias: Annotated[float, Field(ge=-10, le=10)] = 0.0


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    context: Scenario = Scenario()


@app.post("/api/compare")
def compare(payload: Scenario):
    return twin().compare_interventions(
        payload.batch, payload.queue, payload.speed, payload.capacity,
        payload.target, payload.floor,
    )


@app.get("/api/attribution")
def attribution(run: Annotated[int, Query(ge=90, le=119)] = 92, batch: Annotated[int, Query()] = 90):
    if batch not in (30, 60, 90):
        raise HTTPException(status_code=422, detail="batch must be 30, 60, or 90")
    return twin().attribute_run(run, batch)


@app.post("/api/ingest")
def ingest(payload: IngestRequest):
    custom = payload.model_dump() if payload.mode == "custom" else None
    return twin().ingest_episode(payload.mode, custom)


@app.post("/api/reset_stream")
def reset_stream():
    return twin().reset_stream()


@app.post("/api/chat")
def chat(payload: ChatRequest):
    return solve_query(twin(), payload.query, payload.context.model_dump())


class ReportRequest(BaseModel):
    scenario: Scenario = Scenario()
    run_id: Annotated[int, Field(ge=90, le=119)] = 92


def _build_full_report(scenario_cfg: Scenario, run_id: int) -> dict:
    engine = twin()
    assessment = engine.assess(
        scenario_cfg.batch, scenario_cfg.queue, scenario_cfg.speed, scenario_cfg.capacity,
        scenario_cfg.reduction, scenario_cfg.target, scenario_cfg.floor,
    )
    comparison = engine.compare_interventions(
        scenario_cfg.batch, scenario_cfg.queue, scenario_cfg.speed, scenario_cfg.capacity,
        scenario_cfg.target, scenario_cfg.floor,
    )
    convergence = []
    for b in (30, 60, 90):
        g = engine.graph(b)
        v = engine.validate(b)
        convergence.append({
            "batch": b,
            "runs": g["runs"],
            "risk_mae": v["risk_mae"],
            "effect_mae": v["effect_mae"],
            "motor_jam_correlation": g["motor_jam_correlation"],
            "edges": g["edges"],
        })
    runs_summary = heldout_runs()["runs"]
    top_jam_runs = sorted(runs_summary, key=lambda r: (-r["jam_count"], -r["max_queue"]))[:6]
    return {
        "company": get_company_state(),
        "dataset": {"source": engine.source_label, "is_custom": engine.is_custom_dataset},
        "audit_logs": list_audit_logs()[:15],
        "scenario": scenario_cfg.model_dump(),
        "assessment": assessment,
        "comparison": comparison,
        "graph": engine.graph(scenario_cfg.batch),
        "validation": engine.validate(scenario_cfg.batch),
        "convergence": convergence,
        "attribution": engine.attribute_run(run_id, scenario_cfg.batch),
        "holdout_overview": {
            "total_runs": len(runs_summary),
            "total_jams": sum(r["jam_count"] for r in runs_summary),
            "runs_with_jams": sum(1 for r in runs_summary if r["jam_count"] > 0),
            "top_incident_runs": top_jam_runs,
        },
    }


@app.post("/api/report")
def full_report(payload: ReportRequest):
    return _build_full_report(payload.scenario, payload.run_id)


@app.get("/api/report")
def full_report_default(run_id: Annotated[int, Query(ge=90, le=119)] = 92):
    return _build_full_report(Scenario(), run_id)


@app.get("/api/pitch/pptx")
def download_pitch_pptx(
    queue: Annotated[float, Query(ge=0, le=100)] = 18.0,
    speed: Annotated[float, Query(ge=50, le=90)] = 72.0,
    capacity: Annotated[float, Query(ge=45, le=85)] = 64.0,
    reduction: Annotated[int, Query(ge=0, le=MAX_REDUCTION)] = 10,
    target: Annotated[float, Query(gt=0, lt=1)] = 0.25,
    floor: Annotated[float, Query(ge=0, le=85)] = 62.0,
    run_id: Annotated[int, Query(ge=90, le=119)] = 92,
):
    report = _build_full_report(
        Scenario(batch=90, queue=queue, speed=speed, capacity=capacity, reduction=reduction, target=target, floor=floor),
        run_id,
    )
    pptx_bytes = build_pptx_bytes(report)
    return Response(
        content=pptx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": 'attachment; filename="CausalTwin_Pitch_Deck.pptx"'},
    )


# ---------------- COMPANY OPERATIONS ENDPOINTS ----------------
class CompanySettingsRequest(BaseModel):
    company_name: str | None = Field(default=None, min_length=2, max_length=100)
    cost_per_jam: float | None = Field(default=None, ge=0, le=100000)
    unit_margin: float | None = Field(default=None, ge=0, le=1000)
    shift_hours: float | None = Field(default=None, ge=1, le=24)
    alert_warn_pct: int | None = Field(default=None, ge=1, le=99)
    alert_crit_pct: int | None = Field(default=None, ge=1, le=99)
    active_asset_id: str | None = None


class CompanyAssetRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    unit: str = Field(default="units", max_length=24)
    upstream_label: str = Field(default="Upstream Feed", max_length=40)
    bottleneck_label: str = Field(default="Bottleneck Station", max_length=40)
    symptom_label: str = Field(default="Motor Current (A)", max_length=40)
    queue: Annotated[float, Field(ge=0, le=100)] = 18.0
    speed: Annotated[float, Field(ge=50, le=90)] = 72.0
    capacity: Annotated[float, Field(ge=45, le=85)] = 64.0
    reduction: Annotated[int, Field(ge=0, le=MAX_REDUCTION)] = 5
    target: Annotated[float, Field(gt=0, lt=1)] = 0.25
    floor: Annotated[float, Field(ge=0, le=85)] = 62.0


class CsvUploadRequest(BaseModel):
    filename: str = Field(default="company_telemetry.csv", max_length=120)
    csv_text: str = Field(min_length=20, max_length=2_000_000)


class AuditLogRequest(BaseModel):
    asset_name: str = Field(default="Line 01", max_length=80)
    action: str = Field(min_length=2, max_length=120)
    baseline_risk: float = Field(ge=0, le=1)
    new_risk: float = Field(ge=0, le=1)
    throughput: float = Field(ge=0, le=500)
    estimated_savings_usd: float = 0.0
    notes: str = Field(default="", max_length=300)


@app.get("/api/company")
def company_state():
    engine = twin()
    return {
        "company": get_company_state(),
        "dataset": {"source": engine.source_label, "is_custom": engine.is_custom_dataset},
        "audit_logs": list_audit_logs(),
    }


@app.post("/api/company/settings")
def company_update_settings(payload: CompanySettingsRequest):
    return {"company": update_company_settings(payload.model_dump())}


@app.post("/api/company/assets")
def company_add_asset(payload: CompanyAssetRequest):
    return add_company_asset(payload.model_dump())


@app.post("/api/company/upload_csv")
def company_upload_csv(payload: CsvUploadRequest, request: Request):
    try:
        summary = twin().ingest_custom_csv(payload.csv_text, payload.filename)
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
    user = verify_session(request.cookies.get(SESSION_COOKIE))
    operator = user["name"] if user else "Operator"
    logs = append_audit_log({
        "operator": operator,
        "asset_name": payload.filename,
        "action": f"Uploaded company CSV ({summary['runs']} shifts, {summary['rows']} rows)",
        "baseline_risk": 0.0,
        "new_risk": 0.0,
        "throughput": 0.0,
        "estimated_savings_usd": 0.0,
        "notes": "CausalTwin equations & bootstrap CIs refitted on company data.",
    })
    return {"summary": summary, "audit_logs": logs}


@app.post("/api/company/reset_dataset")
def company_reset_dataset(request: Request):
    summary = twin().reset_dataset()
    user = verify_session(request.cookies.get(SESSION_COOKIE))
    operator = user["name"] if user else "Operator"
    logs = append_audit_log({
        "operator": operator,
        "asset_name": "Dataset",
        "action": "Restored bundled plant telemetry (120 shifts)",
        "baseline_risk": 0.0,
        "new_risk": 0.0,
        "throughput": 0.0,
        "estimated_savings_usd": 0.0,
        "notes": "Reverted from custom company CSV.",
    })
    return {"summary": summary, "audit_logs": logs}


@app.get("/api/template/csv")
def template_csv():
    lines = ["run,minute,queue_before,infeed,bagger_capacity,queue,motor_current,jam"]
    for r in range(1, 5):
        q = 12.0 + r * 2.0
        for m in range(12):
            qb = q
            inf = 74.0 if r % 2 == 1 else 66.0
            cap = 62.0 if m >= 4 else 68.0
            q = max(0.0, round(0.82 * qb + inf - cap, 3))
            cur = round(3.2 + 0.12 * q, 3)
            jam = 1 if q >= 33 else 0
            lines.append(f"{r},{m},{qb:.3f},{inf:.3f},{cap:.3f},{q:.3f},{cur:.3f},{jam}")
    return PlainTextResponse(
        "\n".join(lines),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=company_telemetry_template.csv"},
    )


@app.post("/api/audit")
def company_add_audit(payload: AuditLogRequest, request: Request):
    user = verify_session(request.cookies.get(SESSION_COOKIE))
    operator = f"{user['name']} ({user['role']})" if user else "Operator"
    entry = payload.model_dump()
    entry["operator"] = operator
    logs = append_audit_log(entry)
    return {"audit_logs": logs}


@app.delete("/api/audit")
def company_clear_audit():
    return {"audit_logs": clear_audit_logs()}
