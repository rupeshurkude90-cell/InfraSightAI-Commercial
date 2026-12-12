"""InfraSight AI Commercial Server entry point.

The packaged server may run without an interactive console. Redirect stdout/stderr
before importing Uvicorn so its logging setup never depends on a TTY.
"""
import atexit
import logging
import os
import sys
import traceback
from pathlib import Path
from dotenv import load_dotenv

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
else:
    APP_DIR = Path(__file__).resolve().parent
    BUNDLE_DIR = APP_DIR.parent / "InfraSightAI_v2.3_Desktop_Edition"

DEFAULT_DATA_DIR = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "InfraSightAI-Commercial"
DATA_DIR = Path(os.environ.get("INFRASIGHT_DATA_DIR", str(DEFAULT_DATA_DIR))).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR = DATA_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_LOG = LOG_DIR / "server-output.log"
ERROR_LOG = LOG_DIR / "server-error.log"

# A hidden Windows process can have stdout/stderr=None. Uvicorn's default
# formatter calls isatty(), so establish real file streams before importing it.
_OUTPUT_HANDLE = open(OUTPUT_LOG, "a", encoding="utf-8", buffering=1)
_ERROR_HANDLE = open(ERROR_LOG, "a", encoding="utf-8", buffering=1)
sys.stdout = _OUTPUT_HANDLE
sys.stderr = _ERROR_HANDLE
atexit.register(_OUTPUT_HANDLE.close)
atexit.register(_ERROR_HANDLE.close)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=_OUTPUT_HANDLE, force=True)


def log_fatal_exception():
    try:
        traceback.print_exc(file=_ERROR_HANDLE)
        _ERROR_HANDLE.flush()
    except Exception:
        pass


try:
    ENV_FILE = Path(os.environ.get("INFRASIGHT_ENV_FILE", str(DATA_DIR / "server.env"))).expanduser().resolve()
    if not ENV_FILE.exists():
        raise SystemExit(f"Server configuration not found: {ENV_FILE}")
    load_dotenv(ENV_FILE, override=True)
    os.environ["INFRASIGHT_DATA_DIR"] = str(DATA_DIR)

    for folder in ("logs", "backups"):
        (DATA_DIR / folder).mkdir(parents=True, exist_ok=True)

    if not os.environ.get("INFRASIGHT_AGENT_TOKEN", "").strip():
        raise SystemExit("INFRASIGHT_AGENT_TOKEN is missing from server.env")
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        print("WARNING: Gemini API key is not configured.", flush=True)

    if str(BUNDLE_DIR) not in sys.path:
        sys.path.insert(0, str(BUNDLE_DIR))

    host = os.environ.get("INFRASIGHT_BIND_HOST", "127.0.0.1")
    port = int(os.environ.get("INFRASIGHT_PORT", "8010"))
    if host not in ("127.0.0.1", "localhost", "::1"):
        if os.environ.get("INFRASIGHT_ALLOW_UNHARDENED_LAN") != "I_ACCEPT_THE_RISK":
            raise SystemExit("LAN binding blocked. Configure authentication and HTTPS before LAN deployment.")

    print("Starting InfraSight AI Commercial Server", flush=True)
    print(f"Application directory: {APP_DIR}", flush=True)
    print(f"Persistent data directory: {DATA_DIR}", flush=True)
    print(f"Configuration file: {ENV_FILE}", flush=True)
    print(f"Gemini configured: {bool(os.environ.get('GEMINI_API_KEY'))}", flush=True)
    print(f"Server address: http://{host}:{port}", flush=True)
    print(f"Server output log: {OUTPUT_LOG}", flush=True)
    print(f"Server error log: {ERROR_LOG}", flush=True)

    import uvicorn
    if __name__ == "__main__":
        uvicorn.run("app.main:app", host=host, port=port, workers=1,
                    log_level="info", log_config=None, access_log=True)
except BaseException:
    log_fatal_exception()
    raise
