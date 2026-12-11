"""InfraSight AI Commercial Server entry point."""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Application paths
if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(sys._MEIPASS)
else:
    APP_DIR = Path(__file__).resolve().parent
    BUNDLE_DIR = APP_DIR.parent / "InfraSightAI_v2.3_Desktop_Edition"

# Persistent data directory
DEFAULT_DATA_DIR = (
    Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    / "InfraSightAI-Commercial"
)

DATA_DIR = Path(
    os.environ.get("INFRASIGHT_DATA_DIR", str(DEFAULT_DATA_DIR))
).expanduser().resolve()

DATA_DIR.mkdir(parents=True, exist_ok=True)

# Load persistent configuration FIRST, overriding stale environment values.
ENV_FILE = Path(
    os.environ.get(
        "INFRASIGHT_ENV_FILE",
        str(DATA_DIR / "server.env")
    )
).expanduser().resolve()

if not ENV_FILE.exists():
    raise SystemExit(f"Server configuration not found: {ENV_FILE}")

load_dotenv(ENV_FILE, override=True)

# Ensure persistent paths and configured server settings
os.environ["INFRASIGHT_DATA_DIR"] = str(DATA_DIR)

for folder in ("logs", "backups"):
    (DATA_DIR / folder).mkdir(parents=True, exist_ok=True)

# Validate configuration
if not os.environ.get("INFRASIGHT_AGENT_TOKEN", "").strip():
    raise SystemExit("INFRASIGHT_AGENT_TOKEN is missing from server.env")

if not os.environ.get("GEMINI_API_KEY", "").strip():
    print("WARNING: Gemini API key is not configured.")

# Load application
if str(BUNDLE_DIR) not in sys.path:
    sys.path.insert(0, str(BUNDLE_DIR))

# Server settings
host = os.environ.get("INFRASIGHT_BIND_HOST", "127.0.0.1")
port = int(os.environ.get("INFRASIGHT_PORT", "8010"))

if host not in ("127.0.0.1", "localhost", "::1"):
    if os.environ.get("INFRASIGHT_ALLOW_UNHARDENED_LAN") != "I_ACCEPT_THE_RISK":
        raise SystemExit(
            "LAN binding blocked. Configure authentication and HTTPS "
            "before LAN deployment."
        )

# Start FastAPI
import uvicorn

if __name__ == "__main__":
    print("Starting InfraSight AI Commercial Server")
    print(f"Application directory: {APP_DIR}")
    print(f"Persistent data directory: {DATA_DIR}")
    print(f"Configuration file: {ENV_FILE}")
    print(f"Gemini configured: {bool(os.environ.get('GEMINI_API_KEY'))}")
    print(f"Server address: http://{host}:{port}")

    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        workers=1,
        log_level="info"
    )