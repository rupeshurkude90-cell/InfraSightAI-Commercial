"""InfraSight AI endpoint collector with one-time enrollment and per-agent credentials.

The server must expose:
  POST /api/agents/enroll
      {"enrollment_token": "...", "hostname": "..."}
      -> {"agent_id": "...", "credential": "...", "status": "active"}
  POST /api/agents/ingest
      JSON payload with agent_id, inventory and metrics
      Header: X-Agent-Token: <per-agent credential>

Windows credentials are protected with machine-scope DPAPI. Keep the state
directory ACL restricted to the account running this Agent service.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import platform
import socket
import tempfile
import threading
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import psutil
import requests

log = logging.getLogger("infrasight.endpoint_agent")

DEFAULT_SERVER_URL = "http://127.0.0.1:8010"
SERVER_URL = os.environ.get("INFRASIGHT_SERVER_URL", DEFAULT_SERVER_URL).rstrip("/")
INTERVAL = max(15, int(os.environ.get("INFRASIGHT_INTERVAL_SECONDS", "60")))
ENROLLMENT_TOKEN = os.environ.get("INFRASIGHT_ENROLLMENT_TOKEN", "").strip()
REQUEST_TIMEOUT = (5, 20)
MAX_RESPONSE_BYTES = 64 * 1024


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _state_path() -> Path:
    configured = os.environ.get("INFRASIGHT_AGENT_STATE_FILE", "").strip()
    if configured:
        return Path(configured)
    if os.name == "nt":
        base = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
        return base / "InfraSightAI-Commercial" / "Agent" / "agent-identity.bin"
    return Path.home() / ".local" / "state" / "infrasight-agent" / "identity.json"


def _is_loopback_url(url: str) -> bool:
    from urllib.parse import urlparse
    import ipaddress

    parsed = urlparse(url)
    host = parsed.hostname or ""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _validate_server_url(url: str) -> None:
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("INFRASIGHT_SERVER_URL must be a valid http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("Do not embed credentials in INFRASIGHT_SERVER_URL.")
    if parsed.scheme != "https" and not _is_loopback_url(url):
        raise ValueError(
            "Remote Agent connections require HTTPS. Plain HTTP is permitted only for loopback testing."
        )


def _dpapi_transform(data: bytes, protect: bool) -> bytes:
    """Use Windows DPAPI LocalMachine scope for a machine-bound identity file."""
    if os.name != "nt":
        raise RuntimeError("DPAPI is available only on Windows.")

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    source_buffer = ctypes.create_string_buffer(data)
    source = DATA_BLOB(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_byte)))
    output = DATA_BLOB()
    description = wintypes.LPWSTR("InfraSight AI Agent identity")

    if protect:
        ok = crypt32.CryptProtectData(
            ctypes.byref(source), description, None, None, None, 0x4, ctypes.byref(output)
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(source), None, None, None, None, 0, ctypes.byref(output)
        )

    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel32.LocalFree(output.pbData)


def _encode_identity(identity: dict) -> bytes:
    raw = json.dumps(identity, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    if os.name == "nt":
        return b"ISDP1" + _dpapi_transform(raw, protect=True)
    return raw


def _decode_identity(blob: bytes) -> dict:
    if os.name == "nt":
        if not blob.startswith(b"ISDP1"):
            raise ValueError("Agent identity file is not DPAPI-protected or has an unknown format.")
        raw = _dpapi_transform(blob[5:], protect=False)
    else:
        raw = blob
    obj = json.loads(raw.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("Invalid Agent identity file.")
    if not obj.get("agent_id") or not obj.get("credential"):
        raise ValueError("Agent identity file is incomplete.")
    return obj


def _save_identity(identity: dict) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _encode_identity(identity)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name != "nt":
            os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        if os.name != "nt":
            os.chmod(path, 0o600)
    finally:
        try:
            if os.path.exists(temporary):
                os.unlink(temporary)
        except OSError:
            pass


def _load_identity() -> Optional[dict]:
    path = _state_path()
    if not path.exists():
        return None
    try:
        return _decode_identity(path.read_bytes())
    except Exception as exc:
        raise RuntimeError(
            f"Could not read the saved Agent identity at {path}. "
            "Do not delete or copy this file casually; re-enrollment may be required. "
            f"Error type: {type(exc).__name__}"
        ) from exc


def _request_json(response: requests.Response) -> dict:
    if len(response.content) > MAX_RESPONSE_BYTES:
        raise RuntimeError("Server response exceeded the permitted size.")
    response.raise_for_status()
    try:
        result = response.json()
    except ValueError as exc:
        raise RuntimeError("Server returned an invalid JSON response.") from exc
    if not isinstance(result, dict):
        raise RuntimeError("Server returned an unexpected response.")
    return result


def _enroll(session: requests.Session, server: str, enrollment_token: str) -> dict:
    if not enrollment_token:
        raise RuntimeError(
            "Agent is not enrolled. Set INFRASIGHT_ENROLLMENT_TOKEN to a valid, unused "
            "one-time token, then start the Agent again."
        )

    response = session.post(
        server + "/api/agents/enroll",
        json={"enrollment_token": enrollment_token, "hostname": socket.gethostname()},
        timeout=REQUEST_TIMEOUT,
        allow_redirects=False,
    )
    result = _request_json(response)

    agent_id = str(result.get("agent_id", "")).strip()
    credential = str(result.get("credential", "")).strip()
    if not agent_id or not credential or result.get("status") != "active":
        raise RuntimeError("Enrollment response is missing the required Agent identity fields.")

    identity = {
        "agent_id": agent_id,
        "credential": credential,
        "created_at": _utc_now(),
        "server_url": server,
    }
    _save_identity(identity)
    _remove_enrollment_token_from_env_file()
    log.info("Agent enrollment completed. Assigned Agent ID: %s", agent_id)
    return identity



def _remove_enrollment_token_from_env_file() -> None:
    """Remove the one-time enrollment token after the permanent identity is saved."""
    env_path = os.environ.get("INFRASIGHT_AGENT_ENV", "").strip()
    if not env_path:
        log.warning("Agent enrolled, but INFRASIGHT_AGENT_ENV is not set; temporary token cleanup was skipped.")
        return
    path = Path(env_path)
    if not path.exists():
        return

    try:
        original = path.read_text(encoding="utf-8").splitlines()
        filtered = [
            line for line in original
            if not line.lstrip().startswith("INFRASIGHT_ENROLLMENT_TOKEN=")
        ]
        if filtered != original:
            temporary = path.with_suffix(path.suffix + ".tmp")
            temporary.write_text("\\n".join(filtered) + "\\n", encoding="utf-8")
            os.replace(temporary, path)
        os.environ.pop("INFRASIGHT_ENROLLMENT_TOKEN", None)
        log.info("One-time enrollment token removed from Agent configuration.")
    except Exception as exc:
        # Do not log token contents or the full configuration file.
        log.error("Agent enrolled, but temporary enrollment-token cleanup failed: %s", type(exc).__name__)
        raise RuntimeError("Agent enrolled, but secure cleanup of the temporary enrollment token failed.") from exc

def platform_cpu_name() -> str:
    if platform.system() == "Windows":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except Exception:
            pass
    return platform.processor() or "Unknown"


def inventory() -> dict:
    vm = psutil.virtual_memory()
    disks = []
    interfaces = []

    for partition in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(partition.mountpoint)
            disks.append({
                "device": partition.device,
                "mountpoint": partition.mountpoint,
                "filesystem": partition.fstype,
                "total_gb": round(usage.total / 1024**3, 2),
                "used_gb": round(usage.used / 1024**3, 2),
                "free_gb": round(usage.free / 1024**3, 2),
                "used_percent": usage.percent,
            })
        except (PermissionError, OSError):
            continue

    for name, addresses in psutil.net_if_addrs().items():
        for address in addresses:
            if address.family == socket.AF_INET:
                interfaces.append({
                    "name": name,
                    "ipv4": address.address,
                    "netmask": address.netmask,
                })

    return {
        "collected_at": _utc_now(),
        "hostname": socket.gethostname(),
        "os": platform.platform(),
        "os_name": platform.system(),
        "os_release": platform.release(),
        "architecture": platform.machine(),
        "cpu": {
            "model": platform_cpu_name(),
            "physical_cores": psutil.cpu_count(logical=False),
            "logical_cores": psutil.cpu_count(logical=True),
        },
        "memory": {
            "total_gb": round(vm.total / 1024**3, 2),
            "available_gb": round(vm.available / 1024**3, 2),
            "used_percent": vm.percent,
        },
        "disks": disks,
        "network": {"interfaces": interfaces},
    }


def metrics() -> dict:
    vm = psutil.virtual_memory()
    net = psutil.net_io_counters()
    return {
        "timestamp": _utc_now(),
        "cpu_percent": psutil.cpu_percent(interval=1),
        "memory_percent": vm.percent,
        "memory_available_gb": round(vm.available / 1024**3, 2),
        "network_bytes_sent": net.bytes_sent if net else 0,
        "network_bytes_received": net.bytes_recv if net else 0,
        "network_packets_sent": net.packets_sent if net else 0,
        "network_packets_received": net.packets_recv if net else 0,
    }


def main(stop_event: Optional[threading.Event] = None) -> None:
    server = os.environ.get("INFRASIGHT_SERVER_URL", SERVER_URL).rstrip("/")
    interval = max(15, int(os.environ.get("INFRASIGHT_INTERVAL_SECONDS", str(INTERVAL))))
    enrollment_token = os.environ.get("INFRASIGHT_ENROLLMENT_TOKEN", ENROLLMENT_TOKEN).strip()

    _validate_server_url(server)
    stop_event = stop_event or threading.Event()

    session = requests.Session()
    session.headers.update({"User-Agent": "InfraSightAI-Agent/1.0"})
    # requests verifies HTTPS certificates by default. Do not disable verification.
    try:
        identity = _load_identity()
        if identity and identity.get("server_url") != server:
            raise RuntimeError(
                "The saved Agent identity belongs to a different Server URL. "
                "Use the correct server or provision a fresh enrollment on the intended server."
            )
        if identity is None:
            identity = _enroll(session, server, enrollment_token)

        agent_id = identity["agent_id"]
        credential = identity["credential"]
        log.info("Endpoint Agent started. Agent ID: %s; reporting interval: %s seconds.", agent_id, interval)

        while not stop_event.is_set():
            try:
                payload = {
                    "agent_id": agent_id,
                    "inventory": inventory(),
                    "metrics": metrics(),
                }
                response = session.post(
                    server + "/api/agents/ingest",
                    json=payload,
                    headers={"X-Agent-Token": credential},
                    timeout=REQUEST_TIMEOUT,
                    allow_redirects=False,
                )
                _request_json(response)
                log.info("Telemetry accepted for Agent ID %s.", agent_id)
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else "unknown"
                if status == 401:
                    log.error(
                        "Server rejected this Agent credential (401). The Agent may have been revoked. "
                        "An administrator must review/re-enroll this computer."
                    )
                    break
                log.warning("Telemetry request rejected (HTTP %s); retrying after the interval.", status)
            except (requests.RequestException, RuntimeError) as exc:
                log.warning("Telemetry delivery failed; will retry. Error type: %s", type(exc).__name__)
            except Exception:
                log.exception("Unexpected endpoint Agent error.")

            stop_event.wait(interval)
    finally:
        session.close()
        log.info("Endpoint Agent stopped.")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        main()
    except Exception as exc:
        log.error("Endpoint Agent could not start: %s", exc)
        raise
