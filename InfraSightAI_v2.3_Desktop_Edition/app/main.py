import os, json, sqlite3, hmac, csv, io, re, uuid, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime, timezone
from fastapi import FastAPI, Header, HTTPException, Query
from contextlib import asynccontextmanager
from fastapi.responses import HTMLResponse, StreamingResponse
from app.monitor import get_inventory, get_live_metrics, discover_known_devices, scan_local_subnet
from dotenv import load_dotenv
from ai_engine.troubleshooting import build_prompt
from ai_engine.gemini_client import generate_text, get_model_name
from app.network_discovery import run_discovery
from app.notifications import smtp_configured, send_email, send_alert_notification, start_report_worker
from app.agent_security import authenticate_agent

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Configuration may be loaded from the portable project folder; persistent data is kept separately.
load_dotenv(PROJECT_ROOT / ".env", override=False)
DATA_DIR = Path(os.environ.get("INFRASIGHT_DATA_DIR", str(PROJECT_ROOT))).expanduser()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "infrasight.db"

@asynccontextmanager
async def lifespan(application):
    # Initialise schema before workers begin; start the report scheduler exactly once per process.
    con = db()
    con.close()
    start_report_worker()
    yield
    from app.notifications import stop_report_worker
    stop_report_worker()

app = FastAPI(title="InfraSight AI", description="Hybrid infrastructure operations platform", version="2.5.0", lifespan=lifespan)
from app.agent_security import router as agent_security_router

app.include_router(agent_security_router)
# Discovery runs outside the request thread. Only one scan may run at a time to protect
# desktop responsiveness and avoid spawning large bursts of network probes.
_discovery_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="infrasight-discovery")
_discovery_lock = threading.Lock()
_discovery_jobs: dict[str, dict] = {}
_active_discovery_job: str | None = None

def _run_discovery_job(job_id: str) -> None:
    global _active_discovery_job
    try:
        result = run_discovery()
        if result.get("status") == "completed":
            con = db()
            try:
                for device in result.get("devices", []):
                    con.execute("""INSERT INTO discovered_devices(
                        ip,hostname,mac,manufacturer,category,confidence,status,discovery_methods,
                        services,last_seen,agent_managed,payload) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(ip) DO UPDATE SET hostname=excluded.hostname,mac=excluded.mac,
                        manufacturer=excluded.manufacturer,category=excluded.category,confidence=excluded.confidence,
                        status=excluded.status,discovery_methods=excluded.discovery_methods,services=excluded.services,
                        last_seen=excluded.last_seen,agent_managed=excluded.agent_managed,payload=excluded.payload""",
                        (device["ip"],device.get("hostname"),device.get("mac"),device.get("manufacturer"),
                         device.get("category"),device.get("confidence"),device.get("status"),
                         json.dumps(device.get("discovery_methods",[])),json.dumps(device.get("services",[])),
                         device["last_seen"],0,json.dumps(device)))
                con.commit()
            finally:
                con.close()
        with _discovery_lock:
            _discovery_jobs[job_id] = {"job_id": job_id, **result}
    except Exception as exc:
        with _discovery_lock:
            _discovery_jobs[job_id] = {"job_id": job_id, "status": "error", "message": str(exc)}
    finally:
        with _discovery_lock:
            _active_discovery_job = None

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS agents (
        agent_id TEXT PRIMARY KEY, hostname TEXT NOT NULL, received_at TEXT NOT NULL,
        payload TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS agent_credentials (
        agent_id TEXT PRIMARY KEY,
        credential_hash TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','revoked')),
        created_at TEXT NOT NULL,
        last_used_at TEXT,
        FOREIGN KEY(agent_id) REFERENCES agents(agent_id)
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS agent_enrollment_tokens (
        token_hash TEXT PRIMARY KEY,
        expires_at INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        used_at TEXT,
        used_by_agent_id TEXT,
        FOREIGN KEY(used_by_agent_id) REFERENCES agents(agent_id)
    )""")
    con.execute("CREATE INDEX IF NOT EXISTS idx_agent_credentials_status ON agent_credentials(status)")
    con.execute("""CREATE TABLE IF NOT EXISTS metric_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_id TEXT NOT NULL,
        recorded_at TEXT NOT NULL,
        cpu_percent REAL,
        memory_percent REAL,
        memory_available_gb REAL,
        network_bytes_sent INTEGER,
        network_bytes_received INTEGER,
        network_packets_sent INTEGER,
        network_packets_received INTEGER,
        FOREIGN KEY(agent_id) REFERENCES agents(agent_id))""")
    con.execute("CREATE INDEX IF NOT EXISTS idx_metric_history_agent_time ON metric_history(agent_id, recorded_at)")
    con.execute("""CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_id TEXT NOT NULL,
        hostname TEXT NOT NULL,
        metric TEXT NOT NULL,
        severity TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        message TEXT NOT NULL,
        threshold REAL NOT NULL,
        current_value REAL,
        opened_at TEXT NOT NULL,
        last_seen TEXT NOT NULL,
        resolved_at TEXT
    )""")
    con.execute("CREATE INDEX IF NOT EXISTS idx_alerts_status_agent ON alerts(status, agent_id)")
    con.execute("""CREATE TABLE IF NOT EXISTS ai_analyses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_id TEXT NOT NULL,
        model TEXT NOT NULL,
        generated_at TEXT NOT NULL,
        analysis TEXT NOT NULL
    )""")
    con.execute("CREATE INDEX IF NOT EXISTS idx_ai_analyses_agent_time ON ai_analyses(agent_id, generated_at)")
    con.execute("""CREATE TABLE IF NOT EXISTS discovered_devices (
        ip TEXT PRIMARY KEY, hostname TEXT, mac TEXT, manufacturer TEXT, category TEXT,
        confidence TEXT, status TEXT, discovery_methods TEXT, services TEXT,
        last_seen TEXT NOT NULL, agent_managed INTEGER NOT NULL DEFAULT 0, payload TEXT NOT NULL
    )""")
    con.execute("CREATE INDEX IF NOT EXISTS idx_discovered_devices_category ON discovered_devices(category)")
    con.execute("""CREATE TABLE IF NOT EXISTS report_schedules (id INTEGER PRIMARY KEY AUTOINCREMENT, frequency TEXT NOT NULL CHECK(frequency IN ('daily','weekly','monthly')), recipient TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, last_sent TEXT)""")
    con.commit()
    return con

def _evaluate_alerts(con, agent_id, hostname, inventory, metrics, recorded_at):
    # Conservative MVP rules: a threshold must be exceeded in 3 consecutive reports.
    # Disk utilisation comes from the highest reported mounted-volume usage.
    checks = [
        ("cpu", metrics.get("cpu_percent"), 80.0, 90.0, "%"),
        ("memory", metrics.get("memory_percent", (inventory.get("memory") or {}).get("used_percent")), 85.0, 95.0, "%"),
    ]
    disk_values = [
        float(d.get("used_percent")) for d in (inventory.get("disks") or [])
        if d.get("used_percent") is not None
    ]
    if disk_values:
        checks.append(("disk", max(disk_values), 85.0, 95.0, "%"))

    for metric, raw_value, warning_threshold, critical_threshold, unit in checks:
        if raw_value is None:
            continue
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue

        severity = "critical" if value >= critical_threshold else ("warning" if value >= warning_threshold else None)
        if severity is None:
            # Resolve an active alert for this metric once it has recovered below warning threshold.
            con.execute(
                "UPDATE alerts SET status='resolved', resolved_at=?, last_seen=?, current_value=? "
                "WHERE agent_id=? AND metric=? AND status='open'",
                (recorded_at, recorded_at, value, agent_id, metric)
            )
            continue

        threshold = critical_threshold if severity == "critical" else warning_threshold
        # Require three consecutive high samples at or above the applicable threshold.
        recent = con.execute(
            "SELECT " + ("cpu_percent" if metric == "cpu" else "memory_percent") +
            " AS val FROM metric_history WHERE agent_id=? ORDER BY id DESC LIMIT 3",
            (agent_id,)
        ).fetchall() if metric in ("cpu", "memory") else []
        if metric in ("cpu", "memory"):
            vals = [r["val"] for r in recent]
            sustained = len(vals) == 3 and all(v is not None and float(v) >= threshold for v in vals)
        else:
            # Disk usage is currently part of inventory snapshots, so use the latest three
            # agent payloads retained in the agents table only as a current-state trigger.
            # A later milestone can persist disk history independently.
            payload_row = con.execute("SELECT payload FROM agents WHERE agent_id=?", (agent_id,)).fetchone()
            sustained = value >= threshold

        if not sustained:
            continue

        existing = con.execute(
            "SELECT id,severity FROM alerts WHERE agent_id=? AND metric=? AND status='open' ORDER BY id DESC LIMIT 1",
            (agent_id, metric)
        ).fetchone()
        message = f"{hostname}: {metric.upper()} utilisation is {value:.1f}{unit} (threshold {threshold:.0f}{unit})."
        if existing:
            con.execute(
                "UPDATE alerts SET severity=?, message=?, threshold=?, current_value=?, last_seen=? WHERE id=?",
                (severity, message, threshold, value, recorded_at, existing["id"])
            )
        else:
            con.execute(
                """INSERT INTO alerts(agent_id,hostname,metric,severity,status,message,threshold,current_value,opened_at,last_seen)
                   VALUES(?,?,?,?, 'open',?,?,?,?,?)""",
                (agent_id, hostname, metric, severity, message, threshold, value, recorded_at, recorded_at)
            )

def verify_agent(token):
    expected = os.environ.get("INFRASIGHT_AGENT_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Agent ingestion is disabled. Set INFRASIGHT_AGENT_TOKEN on the server.")
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid agent token.")

@app.get("/", response_class=HTMLResponse)
def dashboard():
    return (Path(__file__).parent / "dashboard.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health():
    return {"status": "ok", "application": "InfraSight AI", "version": "2.5.0"}

@app.get("/api/inventory")
def inventory():
    return get_inventory()

@app.get("/api/metrics")
def metrics():
    return get_live_metrics()

@app.get("/api/discovery/arp-cache")
def discovery():
    return discover_known_devices()

@app.post("/api/discovery/scan")
def discovery_scan():
    return scan_local_subnet()

@app.post("/api/discovery/advanced-scan")
def advanced_discovery_scan():
    """Queue a bounded background discovery scan and return immediately."""
    global _active_discovery_job
    with _discovery_lock:
        if _active_discovery_job:
            return {"status": "running", "job_id": _active_discovery_job, "message": "A network scan is already running."}
        job_id = uuid.uuid4().hex
        _active_discovery_job = job_id
        _discovery_jobs[job_id] = {"job_id": job_id, "status": "queued", "message": "Discovery scan queued."}
        _discovery_executor.submit(_run_discovery_job, job_id)
    return {"status": "queued", "job_id": job_id, "message": "Discovery scan started in the background."}

@app.get("/api/discovery/jobs/{job_id}")
def discovery_job_status(job_id: str):
    with _discovery_lock:
        job = _discovery_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Discovery job not found or expired.")
    return job

@app.get("/api/discovery/devices")
def discovered_devices():
    con = db()
    try:
        rows = con.execute("SELECT payload FROM discovered_devices ORDER BY category,ip").fetchall()
    finally:
        con.close()
    devices = [json.loads(r["payload"]) for r in rows]
    return {"count":len(devices),"devices":devices,"note":"Previously discovered devices remain listed; last_seen indicates the last successful observation."}

@app.post("/api/agents/ingest")
def ingest(payload: dict, x_agent_token: str = Header(default="")):
    agent_id = str(payload.get("agent_id", "")).strip()

    if not agent_id or not x_agent_token:
        raise HTTPException(status_code=401, detail="Agent identity or credential missing.")
    inv = payload.get("inventory") or {}
    metrics = payload.get("metrics") or {}
    hostname = str(inv.get("hostname", "")).strip()
    if not agent_id or not hostname:
        raise HTTPException(status_code=400, detail="Payload must include agent_id and inventory.hostname.")
    received = datetime.now(timezone.utc).isoformat()
    recorded = str(metrics.get("timestamp") or received)
    con = db()
    try:
        authenticate_agent(con, agent_id, x_agent_token)
        con.execute(
            "INSERT INTO agents(agent_id,hostname,received_at,payload) VALUES(?,?,?,?) "
            "ON CONFLICT(agent_id) DO UPDATE SET hostname=excluded.hostname, received_at=excluded.received_at, payload=excluded.payload",
            (agent_id, hostname, received, json.dumps(payload))
        )
        con.execute("""INSERT INTO metric_history(
            agent_id, recorded_at, cpu_percent, memory_percent, memory_available_gb,
            network_bytes_sent, network_bytes_received, network_packets_sent, network_packets_received
        ) VALUES(?,?,?,?,?,?,?,?,?)""", (
            agent_id, recorded,
            metrics.get("cpu_percent"), metrics.get("memory_percent"),
            metrics.get("memory_available_gb"), metrics.get("network_bytes_sent"),
            metrics.get("network_bytes_received"), metrics.get("network_packets_sent"),
            metrics.get("network_packets_received")
        ))
        _evaluate_alerts(con, agent_id, hostname, inv, metrics, recorded)
        con.commit()
        new_alert_rows = con.execute("SELECT hostname,metric,severity,current_value,threshold FROM alerts WHERE agent_id=? AND status='open' AND opened_at=?", (agent_id, recorded)).fetchall()
    finally:
        con.close()
    if new_alert_rows:
        try: send_alert_notification([dict(r) for r in new_alert_rows])
        except Exception: pass
    return {"status": "accepted", "agent_id": agent_id, "hostname": hostname, "received_at": received}

@app.get("/api/agents")
def list_agents():
    con = db()
    try:
        rows = con.execute("SELECT agent_id,hostname,received_at,payload FROM agents ORDER BY hostname").fetchall()
    finally:
        con.close()
    result = []
    for row in rows:
        data = json.loads(row["payload"])
        result.append({"agent_id": row["agent_id"], "hostname": row["hostname"],
                       "last_seen": row["received_at"], "inventory": data.get("inventory"),
                       "metrics": data.get("metrics")})
    return {"count": len(result), "agents": result}

@app.get("/api/alerts")
def get_alerts(status: str = Query(default="open", pattern="^(open|resolved|all)$"), limit: int = Query(default=100, ge=1, le=1000)):
    con = db()
    try:
        if status == "all":
            rows = con.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        else:
            rows = con.execute("SELECT * FROM alerts WHERE status=? ORDER BY id DESC LIMIT ?", (status, limit)).fetchall()
    finally:
        con.close()
    return {"count": len(rows), "alerts": [dict(r) for r in rows]}

@app.post("/api/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: int):
    # Acknowledgement is a workflow marker, not a fix. The alert remains open until the
    # measured value falls below its warning threshold.
    con = db()
    try:
        row = con.execute("SELECT id,status FROM alerts WHERE id=?", (alert_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert not found.")
        con.execute("UPDATE alerts SET message=message || ' [Acknowledged]' WHERE id=? AND status='open'", (alert_id,))
        con.commit()
    finally:
        con.close()
    return {"status": "acknowledged", "alert_id": alert_id, "note": "Acknowledgement does not resolve the underlying condition."}



@app.get("/api/copilot/context")
def copilot_context():
    """Return a minimal, non-sensitive live summary for the dashboard assistant."""
    con=db()
    try:
        agents=con.execute("SELECT hostname,received_at,payload FROM agents ORDER BY hostname").fetchall()
        discovered=con.execute("SELECT category,manufacturer,confidence,status,last_seen,payload FROM discovered_devices").fetchall()
        alerts=con.execute("SELECT severity,metric,status,threshold,current_value,last_seen FROM alerts WHERE status='open' ORDER BY id DESC LIMIT 50").fetchall()
    finally: con.close()
    managed=[]
    for row in agents:
        try: payload=json.loads(row["payload"]); metrics=payload.get("metrics") or {}; inv=payload.get("inventory") or {}
        except Exception: metrics={}; inv={}
        managed.append({"device_label":f"Managed endpoint {len(managed)+1}","last_seen":row["received_at"],"os":inv.get("os") or inv.get("os_name"),"cpu_percent":metrics.get("cpu_percent"),"memory_percent":metrics.get("memory_percent")})
    return {"managed_count":len(managed),"managed_devices":managed,"discovered_count":len(discovered),"discovered_devices":[{"category":r["category"],"manufacturer":r["manufacturer"],"confidence":r["confidence"],"status":r["status"],"last_seen":r["last_seen"],"model":(json.loads(r["payload"]).get("model") if r["payload"] else None),"enrichment_status":(json.loads(r["payload"]).get("enrichment_status") if r["payload"] else None)} for r in discovered],"open_alerts":[dict(r) for r in alerts],"privacy":"No IP addresses, MAC addresses, API keys, credentials or raw logs are included."}

@app.post("/api/copilot/chat")
def copilot_chat(payload: dict):
    question=str(payload.get("message") or "").strip()
    if not question: raise HTTPException(status_code=400,detail="Enter a question for InfraSight AI Copilot.")
    if len(question)>3000: raise HTTPException(status_code=413,detail="Please keep each question under 3,000 characters.")
    if not os.getenv("GEMINI_API_KEY","").strip(): raise HTTPException(status_code=503,detail="Gemini is not configured on the server.")
    context=copilot_context()
    selected=str(payload.get("selected_device") or "").strip()[:120]
    if selected:
        context["selected_device_context"]=[x for x in context["managed_devices"] if x.get("hostname")==selected]
        context["selected_device_context"] += [x for x in context["discovered_devices"] if x.get("model")==selected]
    guide={"product_scope":["Overview and managed endpoint monitoring","Agentless network discovery and its protocol/credential limitations","CPU and memory history, alerts, AI troubleshooting, reports, email schedules","Endpoint agent setup and local-first operation"],"response_rules":["You are the built-in InfraSight AI Copilot.","Answer product how-to questions using the supplied product scope and be explicit when a UI step is uncertain.","For infrastructure questions, use only supplied live context; separate observed facts from hypotheses.","Do not invent inventory, device attributes, topology, logs or actions.","Never ask for passwords, API keys or tokens. Never reveal secrets.","You are read-only: do not claim to run scans, change settings, restart devices, create incidents or execute commands.","For agentless devices, explain that hardware/software details depend on SNMP, SSDP/UPnP, mDNS, HTTP banners, vendor APIs and device permissions. Do not promise data the device does not expose.","Keep answers practical, concise and step-by-step."]}
    prompt="INFRA SIGHT AI COPILOT INSTRUCTIONS\n"+json.dumps(guide)+"\nLIVE SANITISED ENVIRONMENT SUMMARY\n"+json.dumps(context,default=str)+"\nUSER QUESTION\n"+question
    try: answer=generate_text(prompt)
    except Exception as exc: raise HTTPException(status_code=502,detail=f"Copilot request failed. Check Gemini availability, quota and server logs. Error type: {type(exc).__name__}")
    return {"answer":answer,"model":get_model_name(),"read_only":True,"context_used":True}

@app.get("/api/ai/status")
def ai_status():
    configured = bool(os.getenv("GEMINI_API_KEY", "").strip())
    return {
        "provider": "Google AI Studio / Gemini Developer API",
        "configured": configured,
        "model": get_model_name(),
        "analysis_mode": "on-demand",
        "api_key_exposed": False,
    }

@app.get("/api/agents/{agent_id}/analysis/latest")
def latest_ai_analysis(agent_id: str):
    con = db()
    try:
        row = con.execute(
            "SELECT id,agent_id,model,generated_at,analysis FROM ai_analyses "
            "WHERE agent_id=? ORDER BY id DESC LIMIT 1",
            (agent_id,)
        ).fetchone()
    finally:
        con.close()
    if not row:
        return {"agent_id": agent_id, "analysis": None}
    return dict(row)

@app.post("/api/agents/{agent_id}/analyze")
def analyze_agent(agent_id: str):
    if not os.getenv("GEMINI_API_KEY", "").strip():
        raise HTTPException(status_code=503, detail="Gemini is not configured. Add GEMINI_API_KEY to the server .env file and restart the server.")

    con = db()
    try:
        agent_row = con.execute(
            "SELECT agent_id,hostname,payload,received_at FROM agents WHERE agent_id=?",
            (agent_id,)
        ).fetchone()
        if not agent_row:
            raise HTTPException(status_code=404, detail="Agent not found.")

        # Simple per-device cooldown to avoid accidental repeated API calls.
        previous = con.execute(
            "SELECT generated_at FROM ai_analyses WHERE agent_id=? ORDER BY id DESC LIMIT 1",
            (agent_id,)
        ).fetchone()
        if previous:
            try:
                last = datetime.fromisoformat(previous["generated_at"].replace("Z", "+00:00"))
                elapsed = (datetime.now(timezone.utc) - last).total_seconds()
                if elapsed < 60:
                    raise HTTPException(status_code=429, detail=f"Please wait {int(60-elapsed)} seconds before requesting another analysis for this device.")
            except ValueError:
                pass

        payload = json.loads(agent_row["payload"])
        inventory = payload.get("inventory") or {}
        latest_metrics = payload.get("metrics") or {}
        history_rows = con.execute(
            """SELECT recorded_at,cpu_percent,memory_percent,memory_available_gb
               FROM metric_history WHERE agent_id=? ORDER BY id DESC LIMIT 20""",
            (agent_id,)
        ).fetchall()
        history = [dict(r) for r in reversed(history_rows)]
        open_alert_rows = con.execute(
            """SELECT metric,severity,status,message,threshold,current_value,opened_at,last_seen
               FROM alerts WHERE agent_id=? AND status='open' ORDER BY id DESC LIMIT 20""",
            (agent_id,)
        ).fetchall()
        open_alerts = [dict(r) for r in open_alert_rows]
        prompt = build_prompt(
            host_label=agent_row["hostname"],
            inventory=inventory,
            latest_metrics=latest_metrics,
            history=history,
            alerts=open_alerts,
        )
    finally:
        con.close()

    try:
        analysis = generate_text(prompt)
    except Exception as exc:
        # Do not return secrets or raw provider exception details to the browser.
        raise HTTPException(status_code=502, detail=f"Gemini analysis failed. Check server logs, API key, model availability and AI Studio quota. Error type: {type(exc).__name__}")

    generated_at = datetime.now(timezone.utc).isoformat()
    model = get_model_name()
    con = db()
    try:
        cur = con.execute(
            "INSERT INTO ai_analyses(agent_id,model,generated_at,analysis) VALUES(?,?,?,?)",
            (agent_id, model, generated_at, analysis)
        )
        analysis_id = cur.lastrowid
        con.commit()
    finally:
        con.close()

    return {
        "id": analysis_id,
        "agent_id": agent_id,
        "model": model,
        "generated_at": generated_at,
        "analysis": analysis,
    }

@app.get("/api/agents/{agent_id}/health")
def agent_health(agent_id: str):
    """Deterministic health score derived from latest CPU, RAM, disk and open alerts."""
    con = db()
    try:
        row = con.execute("SELECT payload,received_at FROM agents WHERE agent_id=?", (agent_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Agent not found.")
        alert_rows = con.execute("SELECT metric,severity FROM alerts WHERE agent_id=? AND status='open'", (agent_id,)).fetchall()
    finally:
        con.close()
    payload = json.loads(row["payload"])
    metrics = payload.get("metrics") or {}
    inv = payload.get("inventory") or {}
    cpu = float(metrics.get("cpu_percent") or 0)
    mem = float(metrics.get("memory_percent", (inv.get("memory") or {}).get("used_percent", 0)) or 0)
    disks = [float(d.get("used_percent")) for d in (inv.get("disks") or []) if d.get("used_percent") is not None]
    disk = max(disks) if disks else 0.0
    # Each dimension contributes equally; clamp inputs to 0..100.
    values = [max(0.0, min(100.0, x)) for x in (cpu, mem, disk)]
    score = round(100 - sum(values) / 3, 1)
    critical = any(r["severity"] == "critical" for r in alert_rows)
    warning = bool(alert_rows)
    status = "critical" if critical else ("warning" if warning or score < 70 else "healthy")
    return {"agent_id": agent_id, "health_score": score, "status": status,
            "signals": {"cpu_percent": cpu, "memory_percent": mem, "max_disk_used_percent": disk},
            "open_alert_count": len(alert_rows), "calculation": "100 minus mean of CPU, memory and max disk utilisation; alert severity can elevate status."}

@app.get("/api/agents/{agent_id}/alert-correlation")
def agent_alert_correlation(agent_id: str):
    """Rule-based grouping of concurrent open alerts; no LLM inference."""
    con = db()
    try:
        exists = con.execute("SELECT 1 FROM agents WHERE agent_id=?", (agent_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Agent not found.")
        rows = con.execute("SELECT metric,severity,message,opened_at,last_seen FROM alerts WHERE agent_id=? AND status='open' ORDER BY opened_at", (agent_id,)).fetchall()
    finally:
        con.close()
    alerts = [dict(r) for r in rows]
    metrics = {a["metric"] for a in alerts}
    patterns = []
    if {"cpu", "memory"}.issubset(metrics):
        patterns.append({"pattern": "Concurrent CPU and memory pressure", "interpretation": "Both compute and memory thresholds are active; investigate workload demand and memory pressure together.", "confidence": "rule-based correlation"})
    if "disk" in metrics and len(metrics) > 1:
        patterns.append({"pattern": "Disk pressure alongside other alerts", "interpretation": "Disk utilisation is elevated alongside another resource alert; review free space and workload activity.", "confidence": "rule-based correlation"})
    if not patterns and alerts:
        patterns.append({"pattern": "Individual active alerts", "interpretation": "No predefined multi-alert pattern matched.", "confidence": "rule-based correlation"})
    return {"agent_id": agent_id, "open_alert_count": len(alerts), "alerts": alerts, "correlations": patterns}

@app.get("/api/agents/{agent_id}/history")
def agent_history(agent_id: str, limit: int = Query(default=120, ge=1, le=2000)):
    con = db()
    try:
        exists = con.execute("SELECT 1 FROM agents WHERE agent_id=?", (agent_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Agent not found.")
        rows = con.execute("""SELECT recorded_at,cpu_percent,memory_percent,memory_available_gb,
            network_bytes_sent,network_bytes_received,network_packets_sent,network_packets_received
            FROM metric_history WHERE agent_id=? ORDER BY id DESC LIMIT ?""", (agent_id, limit)).fetchall()
    finally:
        con.close()
    points = [dict(row) for row in reversed(rows)]
    return {"agent_id": agent_id, "count": len(points), "points": points}


@app.get("/api/reports/export.csv")
def export_report_csv(
    start: str = Query(default="", max_length=40),
    end: str = Query(default="", max_length=40),
    agent_id: str = Query(default="", max_length=200),
    include: str = Query(default="metrics,alerts", pattern="^(metrics|alerts|metrics,alerts|alerts,metrics)$"),
):
    """Export raw historical metric samples and/or alert records as CSV.

    Dates are inclusive calendar dates in YYYY-MM-DD. Export is read-only.
    Empty dates mean no lower/upper bound. Empty agent_id means all managed agents.
    """
    from datetime import date
    try:
        if start: date.fromisoformat(start)
        if end: date.fromisoformat(end)
        if start and end and start > end:
            raise ValueError("start must be on or before end")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date range: {exc}. Use YYYY-MM-DD.")

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    con = db()
    try:
        if "metrics" in include:
            query = """SELECT h.recorded_at, h.agent_id, a.hostname, h.cpu_percent,
                       h.memory_percent, h.memory_available_gb, h.network_bytes_sent,
                       h.network_bytes_received, h.network_packets_sent, h.network_packets_received
                       FROM metric_history h LEFT JOIN agents a ON a.agent_id=h.agent_id WHERE 1=1"""
            params = []
            if start: query += " AND date(h.recorded_at)>=date(?)"; params.append(start)
            if end: query += " AND date(h.recorded_at)<=date(?)"; params.append(end)
            if agent_id: query += " AND h.agent_id=?"; params.append(agent_id)
            query += " ORDER BY h.recorded_at, h.agent_id"
            writer.writerow(["record_type","recorded_at","agent_id","device","metric","value","unit","memory_available_gb","network_bytes_sent","network_bytes_received","network_packets_sent","network_packets_received","severity","status","message"])
            for r in con.execute(query, params):
                for metric, value in (("cpu",r["cpu_percent"]),("memory",r["memory_percent"])):
                    writer.writerow(["metric",r["recorded_at"],r["agent_id"],r["hostname"],metric,value,"percent",r["memory_available_gb"],r["network_bytes_sent"],r["network_bytes_received"],r["network_packets_sent"],r["network_packets_received"],"","",""])
        if "alerts" in include:
            if "metrics" not in include:
                writer.writerow(["record_type","recorded_at","agent_id","device","metric","value","unit","memory_available_gb","network_bytes_sent","network_bytes_received","network_packets_sent","network_packets_received","severity","status","message"])
            query = """SELECT al.opened_at,al.agent_id,COALESCE(a.hostname,al.hostname) hostname,
                       al.metric,al.current_value,al.severity,al.status,al.message
                       FROM alerts al LEFT JOIN agents a ON a.agent_id=al.agent_id WHERE 1=1"""
            params = []
            if start: query += " AND date(al.opened_at)>=date(?)"; params.append(start)
            if end: query += " AND date(al.opened_at)<=date(?)"; params.append(end)
            if agent_id: query += " AND al.agent_id=?"; params.append(agent_id)
            query += " ORDER BY al.opened_at,al.agent_id"
            for r in con.execute(query, params):
                writer.writerow(["alert",r["opened_at"],r["agent_id"],r["hostname"],r["metric"],r["current_value"],"percent","","","","","",r["severity"],r["status"],r["message"]])
    finally:
        con.close()
    filename = f"infrasight_report_{start or 'all'}_{end or 'all'}.csv"
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/notifications/status")
def notifications_status():
    return {"smtp_configured": smtp_configured(), "alert_recipients_configured": bool(os.getenv("ALERT_EMAIL_TO", "").strip()), "note": "SMTP credentials are never returned by this endpoint."}

@app.post("/api/notifications/test")
def notifications_test():
    if not smtp_configured():
        raise HTTPException(status_code=503, detail="SMTP is not configured. Configure SMTP_HOST, SMTP_FROM and ALERT_EMAIL_TO in .env, then restart.")
    result = send_email("[InfraSight AI] Test notification", "This is a test email from InfraSight AI. SMTP delivery is configured.")
    if not result.get("sent"):
        raise HTTPException(status_code=502, detail="Email delivery failed. Check SMTP settings and server logs. Error type: " + str(result.get("reason")))
    return {"status":"sent", "recipients":result.get("recipients")}

@app.get("/api/reports/schedules")
def list_report_schedules():
    con=db()
    try: rows=con.execute("SELECT id,frequency,recipient,enabled,last_sent FROM report_schedules ORDER BY id DESC").fetchall()
    finally: con.close()
    return {"schedules":[dict(r) for r in rows], "smtp_configured":smtp_configured()}

@app.post("/api/reports/schedules")
def create_report_schedule(payload: dict):
    frequency=str(payload.get("frequency","")).lower()
    recipient=str(payload.get("recipient","")).strip()
    if frequency not in ("daily","weekly","monthly"):
        raise HTTPException(status_code=400, detail="frequency must be daily, weekly or monthly")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",recipient):
        raise HTTPException(status_code=400, detail="A valid recipient email address is required")
    con=db()
    try:
        cur=con.execute("INSERT INTO report_schedules(frequency,recipient,enabled) VALUES(?,?,1)",(frequency,recipient)); con.commit(); sid=cur.lastrowid
    finally: con.close()
    return {"status":"created","schedule_id":sid,"frequency":frequency,"recipient":recipient,"note":"The first report is sent when the scheduler next checks; later reports follow the selected interval."}

@app.delete("/api/reports/schedules/{schedule_id}")
def delete_report_schedule(schedule_id: int):
    con=db()
    try:
        cur=con.execute("DELETE FROM report_schedules WHERE id=?",(schedule_id,)); con.commit()
        if not cur.rowcount: raise HTTPException(status_code=404,detail="Schedule not found")
    finally: con.close()
    return {"status":"deleted","schedule_id":schedule_id}
