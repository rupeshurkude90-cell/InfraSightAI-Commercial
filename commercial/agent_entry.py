"""Standalone InfraSight AI Agent entry point."""

from pathlib import Path
import os
import sys
from dotenv import load_dotenv


# Persistent configuration directory
program_data = Path(
    os.environ.get("PROGRAMDATA", r"C:\ProgramData")
)

default_env = (
    program_data
    / "InfraSightAI-Commercial"
    / "Agent"
    / "agent.env"
)

# Allow an explicitly supplied configuration path
env_file = Path(
    os.environ.get("INFRASIGHT_AGENT_ENV", str(default_env))
)

if env_file.exists():
    load_dotenv(env_file, override=False)


# Locate application source during development
if getattr(sys, "frozen", False):
    bundle_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    project = bundle_dir / "InfraSightAI_v2.3_Desktop_Edition"
else:
    here = Path(__file__).resolve().parent
    project = here.parent / "InfraSightAI_v2.3_Desktop_Edition"

if project.exists() and str(project) not in sys.path:
    sys.path.insert(0, str(project))


from agent.endpoint_agent import main


if __name__ == "__main__":
    main()