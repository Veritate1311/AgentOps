"""Verify migration rollback and legacy-data preservation in a dedicated disposable database."""

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from agentops.config import Settings
from sqlalchemy import create_engine, inspect, text

cfg = Settings()
url = os.environ.get(
    "MIGRATION_DATABASE_URL",
    cfg.database_url.rsplit("/", 1)[0] + "/agentops_migrations",
)
if not url.endswith("/agentops_migrations"):
    raise SystemExit(
        "Migration checks require a disposable agentops_migrations database"
    )
env = {**os.environ, "DATABASE_URL": url}


def alembic(*args):
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT / "backend",
        env=env,
        check=True,
    )


alembic("downgrade", "base")
alembic("upgrade", "7a4625f04244")
engine = create_engine(url)
with engine.begin() as db:
    db.execute(
        text(
            "INSERT INTO users (id,email,name,job_title,onboarded,active,created_at) VALUES ('legacy-user','legacy@example.test','Legacy account','',true,true,:time)"
        ),
        {"time": datetime.now(UTC)},
    )
    db.execute(
        text(
            "INSERT INTO workspaces (id,name) VALUES ('legacy-workspace','Legacy workspace')"
        )
    )
    db.execute(
        text(
            "INSERT INTO memberships (id,user_id,workspace_id,role,status) VALUES ('legacy-membership','legacy-user','legacy-workspace','Workspace admin','active')"
        )
    )
with engine.begin() as db:
    for event_id, action, resource in [
        ("legacy-workspace-audit", "workspace.update", "legacy-workspace"),
        ("legacy-auth-audit", "auth.login", "authentication"),
        ("legacy-ambiguous-audit", "auth.login", "legacy-workspace"),
    ]:
        db.execute(
            text(
                "INSERT INTO audit_events (id,actor_id,action,resource,result,correlation_id,created_at) VALUES (:id,'legacy-user',:action,:resource,'success','legacy-correlation',:time)"
            ),
            {
                "id": event_id,
                "action": action,
                "resource": resource,
                "time": datetime.now(UTC),
            },
        )
alembic("upgrade", "head")
alembic("check")
with engine.connect() as db:
    assert (
        db.execute(text("SELECT name FROM users WHERE id='legacy-user'")).scalar_one()
        == "Legacy account"
    )
    assert (
        db.execute(
            text("SELECT description FROM workspaces WHERE id='legacy-workspace'")
        ).scalar_one()
        == ""
    )
    assert (
        db.execute(
            text("SELECT role FROM memberships WHERE id='legacy-membership'")
        ).scalar_one()
        == "Workspace admin"
    )
    assert db.execute(text("SELECT count(*) FROM platform_admins")).scalar_one() == 0
    assert (
        db.execute(
            text(
                "SELECT workspace_id FROM audit_events WHERE id='legacy-workspace-audit'"
            )
        ).scalar_one()
        == "legacy-workspace"
    )
    assert (
        db.execute(
            text("SELECT count(*) FROM audit_events WHERE workspace_id IS NULL")
        ).scalar_one()
        == 2
    )
    assert any(
        i["name"] == "ix_audit_workspace_time"
        for i in inspect(db).get_indexes("audit_events")
    )
    names = {c["name"] for c in inspect(db).get_check_constraints("memberships")}
    assert {"ck_membership_role", "ck_membership_status"} <= names
alembic("downgrade", "7a4625f04244")
with engine.connect() as db:
    assert db.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
    assert db.execute(text("SELECT count(*) FROM memberships")).scalar_one() == 1
alembic("upgrade", "head")
alembic("check")
alembic("downgrade", "base")
print(
    "Migration upgrade, rollback, data preservation and zero automatic admin grants verified."
)
