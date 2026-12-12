"""InfraSight AI packaged Agent entry point.

Loads the protected agent.env file named by INFRASIGHT_AGENT_ENV, then starts
the endpoint collector. No secrets are accepted on the command line.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path


def load_agent_environment() -> Path:
    env_file = os.environ.get("INFRASIGHT_AGENT_ENV", "").strip()
    if not env_file:
        raise RuntimeError("INFRASIGHT_AGENT_ENV is not set. Start the Agent using Start-InfraSightAgent.ps1.")

    path = Path(env_file)
    if not path.is_file():
        raise RuntimeError(f"Agent configuration file was not found: {path}")

    # Small strict KEY=VALUE parser; values written by Initialize-Agent.ps1 contain no
    # quoting/expansion syntax. Existing process environment takes precedence.
    values: dict[str, str] = {}
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise RuntimeError(f"Invalid Agent configuration line {line_number}.")
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or not key.replace("_", "").isalnum():
            raise RuntimeError(f"Invalid Agent configuration key on line {line_number}.")
        values[key] = value.strip()

    allowed = {
        "INFRASIGHT_SERVER_URL",
        "INFRASIGHT_ENROLLMENT_TOKEN",
        "INFRASIGHT_INTERVAL_SECONDS",
        "INFRASIGHT_AGENT_STATE_FILE",
    }
    unknown = set(values) - allowed
    if unknown:
        raise RuntimeError("Agent configuration contains unsupported setting names: " + ", ".join(sorted(unknown)))

    for key, value in values.items():
        os.environ[key] = value

    os.environ["INFRASIGHT_AGENT_ENV"] = str(path)
    return path


def configure_logging() -> None:
    log_dir = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "InfraSightAI-Commercial" / "Agent" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_dir / "agent.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )


def main() -> int:
    try:
        load_agent_environment()
        configure_logging()
        logging.getLogger("infrasight.agent.entry").info("Starting InfraSight AI Agent.")
        from agent.endpoint_agent import main as run_agent
        run_agent()
        return 0
    except Exception as exc:
        # Error messages are deliberately generic; never print environment values or tokens.
        try:
            configure_logging()
            logging.getLogger("infrasight.agent.entry").exception(
                "Agent startup failed (%s).", type(exc).__name__
            )
        except Exception:
            pass
        print(f"InfraSight Agent startup failed: {type(exc).__name__}. Check the Agent log.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
