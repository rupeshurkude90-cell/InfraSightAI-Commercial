"""Commercial edition server entry point. Loopback-only by default."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1] / "InfraSightAI_v2.3_Desktop_Edition"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
env_path = Path(os.environ.get("INFRASIGHT_ENV_FILE", ROOT / ".env"))
if env_path.exists():
    load_dotenv(env_path, override=False)

host = os.environ.get("INFRASIGHT_BIND_HOST", "127.0.0.1")
port = int(os.environ.get("INFRASIGHT_PORT", "8000"))

# The current application has no enterprise user login/RBAC/SSO.
# Do not bind to a LAN interface until an authenticated HTTPS gateway is deployed.
if host not in ("127.0.0.1", "localhost", "::1") and os.environ.get("INFRASIGHT_ALLOW_UNHARDENED_LAN", "") != "I_ACCEPT_THE_RISK":
    raise SystemExit(
        "Refusing non-loopback bind: current app has no enterprise user authentication/RBAC. "
        "Keep loopback, or implement and validate the secure gateway before LAN deployment."
    )

import uvicorn
uvicorn.run("app.main:app", host=host, port=port, workers=1, log_level="info")
