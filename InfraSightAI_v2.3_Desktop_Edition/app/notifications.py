"""SMTP notifications and scheduled CSV report delivery for InfraSight AI."""
import os, smtplib, csv, io, sqlite3, time, threading
from email.message import EmailMessage
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
def _db_path():
    return Path(os.environ.get("INFRASIGHT_DATA_DIR", str(ROOT))).expanduser() / "infrasight.db"

def _settings():
    return {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": int(os.getenv("SMTP_PORT", "587")),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "sender": os.getenv("SMTP_FROM", "").strip(),
        "recipients": [x.strip() for x in os.getenv("ALERT_EMAIL_TO", "").split(",") if x.strip()],
        "starttls": os.getenv("SMTP_STARTTLS", "true").lower() in ("1", "true", "yes"),
    }

def smtp_configured():
    s = _settings()
    return bool(s["host"] and s["sender"] and s["recipients"])

def send_email(subject, body, recipients=None, attachment_name=None, attachment_data=None):
    s = _settings()
    to = recipients or s["recipients"]
    if not (s["host"] and s["sender"] and to):
        return {"sent": False, "reason": "SMTP is not configured. Set SMTP_HOST, SMTP_FROM and ALERT_EMAIL_TO."}
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = s["sender"]
    msg["To"] = ", ".join(to)
    msg.set_content(body)
    if attachment_name and attachment_data is not None:
        msg.add_attachment(attachment_data, maintype="text", subtype="csv", filename=attachment_name)
    try:
        with smtplib.SMTP(s["host"], s["port"], timeout=20) as server:
            server.ehlo()
            if s["starttls"]:
                server.starttls(); server.ehlo()
            if s["user"]:
                server.login(s["user"], s["password"])
            server.send_message(msg)
        return {"sent": True, "recipients": len(to)}
    except Exception as exc:
        # Do not leak SMTP credentials or server response to API clients.
        return {"sent": False, "reason": type(exc).__name__}

def send_alert_notification(alerts):
    if not alerts:
        return {"sent": False, "reason": "No new alerts."}
    lines = ["InfraSight AI detected new infrastructure alert(s):", ""]
    for a in alerts:
        lines.append(f"{a['severity'].upper()} | {a['hostname']} | {a['metric']} | {a['current_value']}% (threshold {a['threshold']}%)")
    lines += ["", "Open the InfraSight AI dashboard to investigate. A notification is not a remediation."]
    return send_email(f"[InfraSight AI] {len(alerts)} new alert(s)", "\n".join(lines))

def _csv_report(con, start, end):
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    w.writerow(["record_type","recorded_at","agent_id","device","metric","value","severity","status"])
    q = """SELECT h.recorded_at,h.agent_id,a.hostname,h.cpu_percent,h.memory_percent FROM metric_history h LEFT JOIN agents a ON a.agent_id=h.agent_id WHERE date(h.recorded_at)>=date(?) AND date(h.recorded_at)<=date(?) ORDER BY h.recorded_at"""
    for r in con.execute(q,(start,end)):
        w.writerow(["metric",r["recorded_at"],r["agent_id"],r["hostname"],"cpu",r["cpu_percent"],"",""])
        w.writerow(["metric",r["recorded_at"],r["agent_id"],r["hostname"],"memory",r["memory_percent"],"",""])
    for r in con.execute("""SELECT opened_at,agent_id,hostname,metric,current_value,severity,status FROM alerts WHERE date(opened_at)>=date(?) AND date(opened_at)<=date(?) ORDER BY opened_at""",(start,end)):
        w.writerow(["alert",r["opened_at"],r["agent_id"],r["hostname"],r["metric"],r["current_value"],r["severity"],r["status"]])
    return buf.getvalue()

def deliver_due_schedules():
    db_path = _db_path()
    if not smtp_configured() or not db_path.exists(): return
    con=sqlite3.connect(db_path); con.row_factory=sqlite3.Row
    try:
        con.execute("CREATE TABLE IF NOT EXISTS report_schedules (id INTEGER PRIMARY KEY AUTOINCREMENT, frequency TEXT NOT NULL, recipient TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, last_sent TEXT)")
        con.commit()
        now=datetime.now(timezone.utc)
        rows=con.execute("SELECT * FROM report_schedules WHERE enabled=1").fetchall()
        for row in rows:
            last=datetime.fromisoformat(row["last_sent"]) if row["last_sent"] else None
            due=False
            if row["frequency"]=="daily": due=last is None or (now-last)>=timedelta(days=1)
            elif row["frequency"]=="weekly": due=last is None or (now-last)>=timedelta(days=7)
            elif row["frequency"]=="monthly": due=last is None or (now-last)>=timedelta(days=30)
            if not due: continue
            days={"daily":1,"weekly":7,"monthly":30}[row["frequency"]]
            start=(now-timedelta(days=days)).date().isoformat(); end=now.date().isoformat()
            data=_csv_report(con,start,end)
            result=send_email(f"[InfraSight AI] {row['frequency'].title()} operations report",f"Attached is your {row['frequency']} infrastructure operations report ({start} to {end}).",[row["recipient"]],f"infrasight_{row['frequency']}_report.csv",data)
            if result.get("sent"):
                con.execute("UPDATE report_schedules SET last_sent=? WHERE id=?",(now.isoformat(),row["id"])); con.commit()
    finally: con.close()

_worker_started=False
_worker_stop=threading.Event()
_worker_lock=threading.Lock()
def start_report_worker():
    global _worker_started, _worker_stop
    with _worker_lock:
        if _worker_started: return
        _worker_stop.clear()
        _worker_started=True
    def loop():
        while not _worker_stop.is_set():
            try:
                deliver_due_schedules()
            except Exception:
                # Keep the service alive; diagnostics are written by the host process logger.
                pass
            _worker_stop.wait(60)
        global _worker_started
        with _worker_lock:
            _worker_started=False
    threading.Thread(target=loop,name="infrasight-report-scheduler",daemon=True).start()

def stop_report_worker():
    _worker_stop.set()
