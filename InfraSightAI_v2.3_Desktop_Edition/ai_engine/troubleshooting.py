import json
from datetime import datetime, timezone
from ai_engine.privacy_filter import sanitise_prompt_payload

SYSTEM_GUIDANCE = """
You are InfraSight AI, an assistant for infrastructure operations engineers.
Analyse only supplied telemetry. Distinguish observed facts from hypotheses and explain uncertainty.
Do not claim to have inspected processes, logs, temperatures, SMART data, drivers or services unless supplied.
Never request credentials, tokens, employee personal data or confidential files. Do not execute commands.
Provide read-only diagnostics first. Any change, restart or remediation requires human review and approval.
Return: executive summary; observed signals and sample window; severity/confidence; ranked possible causes;
read-only diagnostic steps with explanations; remediation options with risks and approval requirements;
additional telemetry needed; concise next-action checklist. Do not invent root causes.
""".strip()

def build_prompt(host_label, inventory, latest_metrics, history, alerts):
    context = sanitise_prompt_payload({
        "inventory": inventory,
        "latest_metrics": latest_metrics,
        "recent_history": history,
        "open_alerts": alerts,
    })
    context["analysis_generated_at"] = datetime.now(timezone.utc).isoformat()
    context["data_limitations"] = [
        "Per-process CPU/memory, disk SMART, temperatures, GPU, Windows Event Logs and service state are not collected.",
        "Network values are cumulative counters, not throughput rates.",
        "Historical samples are limited to the most recent records returned by the API.",
    ]
    return SYSTEM_GUIDANCE + "\n\nAnalyse this sanitised device snapshot:\n" + json.dumps(context, indent=2, default=str)
