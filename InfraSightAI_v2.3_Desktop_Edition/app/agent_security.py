"""InfraSight AI commercial Agent security API."""

import secrets
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.security import (
    generate_agent_id,
    generate_secret,
    hash_secret,
    verify_secret,
)

router = APIRouter(prefix="/api", tags=["Agent Security"])


class EnrollmentRequest(BaseModel):
    enrollment_token: str
    hostname: str = Field(min_length=1, max_length=255)


class EnrollmentTokenRequest(BaseModel):
    expires_minutes: int = Field(default=15, ge=1, le=60)


def admin_check(authorization: str):
    import os

    expected = os.environ.get("INFRASIGHT_ADMIN_TOKEN", "")
    supplied = authorization.removeprefix("Bearer ").strip()

    if not expected or not secrets.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail="Administrator authentication failed."
        )


def authenticate_agent(con, agent_id: str, credential: str):
    row = con.execute(
        """
        SELECT credential_hash, status
        FROM agent_credentials
        WHERE agent_id=?
        """,
        (agent_id,),
    ).fetchone()

    if not row or row["status"] != "active":
        raise HTTPException(status_code=401, detail="Agent is not authorized.")

    if not verify_secret(credential, row["credential_hash"]):
        raise HTTPException(status_code=401, detail="Invalid Agent credential.")

    con.execute(
        "UPDATE agent_credentials SET last_used_at=? WHERE agent_id=?",
        (datetime.now(timezone.utc).isoformat(), agent_id),
    )


@router.post("/admin/enrollment-tokens")
def create_enrollment_token(
    request: EnrollmentTokenRequest,
    authorization: str = Header(default=""),
):
    admin_check(authorization)

    from app.main import db

    token = "enr_" + generate_secret()
    now = datetime.now(timezone.utc).isoformat()
    expiry = int(time.time()) + request.expires_minutes * 60

    con = db()
    try:
        con.execute(
            """
            INSERT INTO agent_enrollment_tokens
            (token_hash, expires_at, created_at)
            VALUES (?, ?, ?)
            """,
            (hash_secret(token), expiry, now),
        )
        con.commit()
    finally:
        con.close()

    return {
        "enrollment_token": token,
        "expires_minutes": request.expires_minutes,
        "warning": "This token is displayed once. Store it securely.",
    }


@router.post("/agents/enroll")
def enroll_agent(request: EnrollmentRequest):
    if not request.enrollment_token.startswith("enr_"):
        raise HTTPException(status_code=400, detail="Invalid enrollment token.")

    from app.main import db

    con = db()
    agent_id = generate_agent_id()
    credential = generate_secret()
    now = datetime.now(timezone.utc).isoformat()

    try:
        # Serialize enrollment attempts to prevent token reuse.
        con.execute("BEGIN IMMEDIATE")

        token_hash = hash_secret(request.enrollment_token)

        result = con.execute(
            """
            UPDATE agent_enrollment_tokens
            SET used_at=?, used_by_agent_id=?
            WHERE token_hash=?
              AND used_at IS NULL
              AND expires_at>?
            """,
            (now, agent_id, token_hash, int(time.time())),
        )

        if result.rowcount != 1:
            raise HTTPException(
                status_code=401,
                detail="Enrollment token invalid, expired or already used.",
            )

        con.execute(
            """
            INSERT INTO agents(agent_id, hostname, received_at, payload)
            VALUES (?, ?, ?, ?)
            """,
            (agent_id, request.hostname.strip(), now, "{}"),
        )

        con.execute(
            """
            INSERT INTO agent_credentials
            (agent_id, credential_hash, status, created_at)
            VALUES (?, ?, 'active', ?)
            """,
            (agent_id, hash_secret(credential), now),
        )

        con.commit()

    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

    return {
        "agent_id": agent_id,
        "credential": credential,
        "status": "active",
        "warning": "Save this credential securely. It cannot be retrieved again.",
    }


@router.post("/admin/agents/{agent_id}/revoke")
def revoke_agent(
    agent_id: str,
    authorization: str = Header(default=""),
):
    admin_check(authorization)

    from app.main import db

    con = db()
    try:
        result = con.execute(
            """
            UPDATE agent_credentials
            SET status='revoked'
            WHERE agent_id=?
            """,
            (agent_id,),
        )
        con.commit()

        if result.rowcount != 1:
            raise HTTPException(status_code=404, detail="Agent not found.")

        return {"agent_id": agent_id, "status": "revoked"}
    finally:
        con.close()