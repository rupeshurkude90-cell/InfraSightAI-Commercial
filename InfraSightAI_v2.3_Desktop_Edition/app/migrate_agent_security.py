import sqlite3
import os
from pathlib import Path

project = Path(__file__).resolve().parent.parent
data_dir = Path(os.environ.get("INFRASIGHT_DATA_DIR", str(project)))
db_path = data_dir / "infrasight.db"

data_dir.mkdir(parents=True, exist_ok=True)

con = sqlite3.connect(db_path)
try:
    con.execute("PRAGMA foreign_keys=ON")

    con.execute("""
        CREATE TABLE IF NOT EXISTS agent_credentials (
            agent_id TEXT PRIMARY KEY,
            credential_hash TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK(status IN ('active','revoked')),
            created_at TEXT NOT NULL,
            last_used_at TEXT,
            FOREIGN KEY(agent_id) REFERENCES agents(agent_id)
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS agent_enrollment_tokens (
            token_hash TEXT PRIMARY KEY,
            expires_at INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            used_at TEXT,
            used_by_agent_id TEXT,
            FOREIGN KEY(used_by_agent_id) REFERENCES agents(agent_id)
        )
    """)

    con.execute("""
        CREATE INDEX IF NOT EXISTS idx_agent_credentials_status
        ON agent_credentials(status)
    """)

    con.commit()
    print("SUCCESS: Agent security tables created.")
    print("Existing Agent and telemetry tables preserved.")
finally:
    con.close()
