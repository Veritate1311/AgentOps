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
# The version guard is part of the real PostgreSQL migration, not test-only ORM metadata.
with engine.begin() as db:
    db.execute(
        text("""INSERT INTO agents (id,workspace_id,owner_id,created_by,name,normalized_name,description,kind,risk,lifecycle,tags,configuration,revision,latest_version,request_key,creation_fingerprint,created_at,updated_at)
        VALUES ('migration-agent','legacy-workspace','legacy-user','legacy-user','Migrated agent','migrated agent','','native','low','draft','[]','{}',1,1,'migration-request','fingerprint',:time,:time)"""),
        {"time": datetime.now(UTC)},
    )
    db.execute(
        text("""INSERT INTO agent_versions (id,agent_id,number,schema_version,snapshot,note,created_by,created_at,request_key,request_fingerprint)
        VALUES ('migration-version','migration-agent',1,1,'{}','Original','legacy-user',:time,'version-request','fingerprint')"""),
        {"time": datetime.now(UTC)},
    )
from sqlalchemy.exc import DBAPIError

try:
    with engine.begin() as db:
        db.execute(
            text(
                "UPDATE agent_versions SET note='Tampered' WHERE id='migration-version'"
            )
        )
except DBAPIError:
    pass
else:
    raise AssertionError("Version update trigger did not protect immutable snapshot")
with engine.connect() as db:
    assert (
        db.execute(
            text("SELECT note FROM agent_versions WHERE id='migration-version'")
        ).scalar_one()
        == "Original"
    )
# Tool schema versions have their own real database immutability guard.
with engine.begin() as db:
    db.execute(
        text("""INSERT INTO tools (id,workspace_id,owner_id,created_by,name,normalized_name,description,kind,risk,effect,enabled,version,input_schema,output_schema,configuration,request_key,creation_fingerprint,created_at,updated_at)
    VALUES ('migration-tool','legacy-workspace','legacy-user','legacy-user','Clock','clock','','builtin','low','read_only',true,1,'{}','{}','{}','tool-request','fingerprint',:time,:time)"""),
        {"time": datetime.now(UTC)},
    )
    db.execute(
        text("""INSERT INTO tool_versions (id,tool_id,number,snapshot,created_by,created_at)
    VALUES ('migration-tool-version','migration-tool',1,'{}','legacy-user',:time)"""),
        {"time": datetime.now(UTC)},
    )
try:
    with engine.begin() as db:
        db.execute(
            text(
                "UPDATE tool_versions SET snapshot=CAST(:value AS JSON) WHERE id='migration-tool-version'"
            ),
            {"value": '{"changed":true}'},
        )
except DBAPIError:
    pass
else:
    raise AssertionError("Tool version snapshot was mutable")


# Knowledge content/chunks are immutable in the migrated schema and indexed by PostgreSQL.
from agentops.models import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeRevision,
    KnowledgeSource,
)
from sqlalchemy.orm import Session as DBSession

with DBSession(engine) as db:
    db.add(
        KnowledgeSource(
            id="migration-source",
            workspace_id="legacy-workspace",
            owner_id="legacy-user",
            name="Knowledge",
            normalized_name="knowledge",
            request_key="knowledge-request",
            fingerprint="fingerprint",
        )
    )
    db.flush()
    db.add(
        KnowledgeDocument(
            id="migration-document",
            source_id="migration-source",
            filename="sample.txt",
            normalized_filename="sample.txt",
            current_revision=1,
            latest_revision=1,
        )
    )
    db.flush()
    db.add(
        KnowledgeRevision(
            id="migration-revision",
            document_id="migration-document",
            number=1,
            content="otter",
            byte_size=5,
            content_sha256="sample",
            created_by="legacy-user",
        )
    )
    db.flush()
    db.add(
        KnowledgeChunk(
            id="migration-chunk",
            revision_id="migration-revision",
            ordinal=0,
            start_char=0,
            end_char=5,
            content="otter",
        )
    )
    db.commit()
for table in ("knowledge_revisions", "knowledge_chunks"):
    for statement in (f"UPDATE {table} SET content='changed'", f"DELETE FROM {table}"):
        try:
            with engine.begin() as db:
                db.execute(text(statement))
        except DBAPIError:
            pass
        else:
            raise AssertionError(f"Knowledge immutability guard missing for {table}")
with engine.connect() as db:
    assert (
        db.execute(
            text(
                "SELECT indexdef FROM pg_indexes WHERE indexname='ix_knowledge_chunks_search'"
            )
        )
        .scalar_one()
        .find("USING gin")
        >= 0
    )
    assert (
        db.execute(
            text(
                "SELECT count(*) FROM knowledge_chunks WHERE to_tsvector('simple'::regconfig, content) @@ plainto_tsquery('simple'::regconfig, 'otter')"
            )
        ).scalar_one()
        == 1
    )
alembic("downgrade", "b82156eac564")
with engine.connect() as db:
    assert not inspect(db).has_table("knowledge_sources")
    assert db.execute(text("SELECT count(*) FROM tools")).scalar_one() == 1
    assert db.execute(text("SELECT count(*) FROM users")).scalar_one() == 1
alembic("upgrade", "head")
alembic("check")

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
