"""Allowlist-based minimisation for data sent to external AI providers."""
import ipaddress
import json
import re
from typing import Any

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_ -]?key|access[_ -]?token|password|passwd|secret|authorization)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"),
]
MAC_RE = re.compile(r"(?i)\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b")
IP_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")

def redact_text(value: Any) -> str:
    text = str(value or "")
    text = MAC_RE.sub("[REDACTED_MAC]", text)
    text = IP_RE.sub("[REDACTED_IP]", text)
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("[REDACTED_SECRET]", text)
    return text

def sanitise_prompt_payload(payload: dict) -> dict:
    """Keep only approved diagnostic fields; do not pass arbitrary source objects."""
    inv = payload.get("inventory") or {}
    cpu = inv.get("cpu") or {}
    mem = inv.get("memory") or {}
    metrics = payload.get("latest_metrics") or {}
    safe = {
        "device_label": "Managed Endpoint",
        "inventory": {
            "os_name": redact_text(inv.get("os_name")),
            "os_release": redact_text(inv.get("os_release")),
            "architecture": redact_text(inv.get("architecture")),
            "cpu": {k: cpu.get(k) for k in ("model", "physical_cores", "logical_cores")},
            "memory": {k: mem.get(k) for k in ("total_gb", "available_gb", "used_percent")},
            "disks": [{"mountpoint": "Local Storage", "filesystem": d.get("filesystem"), "total_gb": d.get("total_gb"), "free_gb": d.get("free_gb"), "used_percent": d.get("used_percent")} for d in (inv.get("disks") or [])],
        },
        "latest_metrics": {k: metrics.get(k) for k in ("timestamp", "cpu_percent", "memory_percent", "memory_available_gb", "network_bytes_sent", "network_bytes_received", "network_packets_sent", "network_packets_received") if k in metrics},
        "recent_history": [{k: p.get(k) for k in ("recorded_at", "cpu_percent", "memory_percent", "memory_available_gb")} for p in (payload.get("recent_history") or [])[-20:]],
        "open_alerts": [{k: a.get(k) for k in ("metric", "severity", "status", "threshold", "current_value", "opened_at", "last_seen")} for a in (payload.get("open_alerts") or [])],
    }
    # Defensive text scan: reject accidental network identifiers/secrets in string values.
    serialised = json.dumps(safe, default=str)
    if MAC_RE.search(serialised) or IP_RE.search(serialised) or any(p.search(serialised) for p in SECRET_PATTERNS):
        raise ValueError("Privacy filter detected a possible sensitive identifier in AI payload")
    return safe
