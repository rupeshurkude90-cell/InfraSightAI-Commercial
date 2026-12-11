"""InfraSight background engine host: loads persistent config, starts API and local endpoint agent."""
import os, sys, logging, traceback, threading, time, secrets
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
from urllib.request import urlopen

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
DATA_DIR = Path(os.environ.get("PROGRAMDATA", str(Path.home()))) / "InfraSightAI"
LOG_DIR = DATA_DIR / "logs"
CONFIG_DIR = DATA_DIR / "config"
LOG_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "backups").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("INFRASIGHT_DATA_DIR", str(DATA_DIR))
os.environ.setdefault("INFRASIGHT_SERVER_URL", "http://127.0.0.1:8000")

# Load the persistent settings before setting defaults. The previous order inserted an
# empty token into os.environ first, which prevented python-dotenv from loading the token.
env_file = CONFIG_DIR / ".env"
if env_file.exists():
    from dotenv import load_dotenv
    load_dotenv(env_file, override=False)

# If no shared token exists yet, create a random local token and persist it. This enables
# the controller's own endpoint agent without asking the user to paste tokens into shells.
token = os.environ.get("INFRASIGHT_AGENT_TOKEN", "").strip()
if not token:
    token = secrets.token_urlsafe(36)
    existing = env_file.read_text(encoding="utf-8") if env_file.exists() else ""
    lines = [line for line in existing.splitlines() if not line.strip().startswith("INFRASIGHT_AGENT_TOKEN=")]
    lines.append(f"INFRASIGHT_AGENT_TOKEN={token}")
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
os.environ["INFRASIGHT_AGENT_TOKEN"] = token

CONSOLE_LOG = LOG_DIR / "engine-console.log"
logging.basicConfig(filename=LOG_DIR / "engine.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s", force=True)
log = logging.getLogger("infrasight.engine")

def already_healthy():
    try:
        with urlopen("http://127.0.0.1:8000/api/health", timeout=1.0) as response:
            return response.status == 200
    except Exception:
        return False

def _start_local_agent_when_ready():
    """Start the local endpoint collector quietly after the API is accepting requests."""
    for _ in range(90):
        if already_healthy():
            try:
                from agent.endpoint_agent import main as run_agent
                log.info("Starting built-in local endpoint agent.")
                run_agent()
            except Exception:
                log.exception("Local endpoint agent stopped unexpectedly.")
            return
        time.sleep(1)
    log.error("Local endpoint agent was not started because the API did not become healthy.")

def main():
    with CONSOLE_LOG.open("a", encoding="utf-8", buffering=1) as output:
        with redirect_stdout(output), redirect_stderr(output):
            try:
                if already_healthy():
                    log.info("Engine already healthy; duplicate startup skipped")
                    print("InfraSight engine already healthy; duplicate startup skipped.")
                    return
                log.info("Starting InfraSight AI engine")
                print("Starting InfraSight AI engine")
                agent_thread = threading.Thread(target=_start_local_agent_when_ready,
                                                name="InfraSightLocalAgent", daemon=True)
                agent_thread.start()
                import uvicorn
                uvicorn.run("app.main:app", host="127.0.0.1", port=8000,
                            workers=1, log_level="info", log_config=None)
            except Exception:
                log.exception("Fatal engine startup/runtime exception")
                traceback.print_exc(file=output)
                raise

if __name__ == "__main__":
    main()
