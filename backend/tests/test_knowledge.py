import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from agentops import knowledge, main
from agentops.models import (
    AuditEvent,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeGrant,
    KnowledgeIngestion,
    KnowledgeRevision,
    Membership,
    User,
    now,
)
from tests.test_workspaces import account, call, create


def encoded(value):
    return base64.b64encode(value.encode() if isinstance(value, str) else value).decode()


def upload_body(value="Private otter handbook\nA useful otter reference.", **changes):
    return {
        "filename": "handbook.md",
        "content_base64": encoded(value),
        "request_id": str(uuid4()),
        **changes,
    }


@pytest.fixture
def kb(client, factory):
    uid, token = account(factory)
    wid = create(client, token, uid).json()["id"]
    base = f"/api/workspaces/{wid}/knowledge/sources"
    body = {"name": "Handbook", "request_id": str(uuid4())}
    r = call(client, token, "POST", base, body)
    assert r.status_code == 201, r.text
    return uid, token, wid, base, base + "/" + r.json()["id"], r.json()


def upload(client, kb, value="Private otter handbook\nA useful otter reference.", **changes):
    _, token, _, _, source, _ = kb
    r = call(client, token, "POST", source + "/documents", upload_body(value, **changes))
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "succeeded", r.text
    return r.json()


def member(factory, kb, role="Viewer"):
    uid, token = account(factory)
    with factory() as db:
        db.add(Membership(workspace_id=kb[2], user_id=uid, role=role))
        db.commit()
    return uid, token


def grant(client, kb, uid, **changes):
    return call(client, kb[1], "PUT", kb[4] + f"/grants/{uid}", {"access": "reader", **changes})


def postgres(factory):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("PostgreSQL full-text search/row-lock coverage")


def test_sources_retry_optimistic_edits_and_metadata_scope(client, factory, kb):
    uid, token, wid, base, source, original = kb
    body = {"name": "Policies", "request_id": str(uuid4())}
    first = call(client, token, "POST", base, body)
    assert first.status_code == 201
    assert call(client, token, "POST", base, body).json() == first.json()
    assert call(client, token, "POST", base, body | {"name": "Other"}).status_code == 409
    assert (
        call(client, token, "POST", base, {"name": "HANDBOOK", "request_id": str(uuid4())}).status_code == 409
    )
    assert call(client, token, "GET", base + "?limit=0").status_code == 422
    assert call(client, token, "GET", base + "?limit=1").json()["total"] == 2
    body = {"name": "Renamed handbook", "description": "Updated", "expected_revision": 1}
    assert call(client, token, "PATCH", source, body).json()["revision"] == 2
    assert call(client, token, "PATCH", source, body).status_code == 409
    other, raw = member(factory, kb, "Workspace admin")
    detail = call(client, raw, "GET", source).json()
    assert detail["canManage"] and not detail["canRead"]
    assert call(client, raw, "GET", source + "/documents").status_code == 403
    assert grant(client, kb, other).status_code == 201
    assert call(client, raw, "GET", source + "/documents").status_code == 200
    assert call(client, token, "GET", source + "/grants?limit=1").json()["total"] == 2
    assert call(client, token, "GET", base + "/" + str(uuid4())).status_code == 404
    assert (
        call(
            client, token, "POST", base, {"name": "CSRF", "request_id": str(uuid4())}, csrf=False
        ).status_code
        == 403
    )


def test_immutable_revision_citation_offsets_retry_and_privacy(client, factory, kb):
    _, token, _, _, source, _ = kb
    content = "Privacy marker: नमस्ते\n" + "otter " * 500
    body = upload_body(content)
    first = call(client, token, "POST", source + "/documents", body)
    assert first.status_code == 201 and first.json()["status"] == "succeeded"
    item = first.json()
    assert call(client, token, "POST", source + "/documents", body).json() == item
    assert (
        call(
            client, token, "POST", source + "/documents", body | {"content_base64": encoded("changed")}
        ).status_code
        == 409
    )
    assert (
        call(client, token, "POST", source + "/documents", upload_body(filename="HANDBOOK.MD")).status_code
        == 409
    )
    path = source + "/documents/" + item["documentId"]
    revision = call(client, token, "GET", path + "/revisions/1").json()
    assert revision["content"] == content and revision["byteSize"] == len(content.encode())
    texts = []
    for part in revision["chunks"]:
        citation = call(client, token, "GET", source + "/citations/" + part["id"]).json()
        assert citation["content"] == content[part["startChar"] : part["endChar"]]
        texts.append(citation["content"])
    assert "".join(texts) == content
    reindex = {"request_id": str(uuid4()), "expected_revision": 1}
    second = call(client, token, "POST", path + "/reindex", reindex)
    assert second.status_code == 201 and second.json()["revision"]["number"] == 2
    assert call(client, token, "POST", path + "/reindex", reindex).json() == second.json()
    assert (
        call(client, token, "POST", path + "/reindex", reindex | {"request_id": str(uuid4())}).status_code
        == 409
    )
    assert call(client, token, "GET", path + "/revisions/1").json() == revision
    assert not call(client, token, "GET", source + "/citations/" + revision["chunks"][0]["id"]).json()[
        "isCurrent"
    ]
    assert call(client, token, "GET", path).json()["currentRevision"] == 2
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(KnowledgeRevision)) == 2
        audit = str(
            [a.details for a in db.scalars(select(AuditEvent).where(AuditEvent.action.like("knowledge.%")))]
        )
        assert "Privacy marker" not in audit and "नमस्ते" not in audit
        assert body["content_base64"] not in audit


@pytest.mark.parametrize(
    "value,changes",
    [
        ("", {}),
        (" \n\t", {}),
        (b"\xff\xfe", {}),
        ("a\0b", {}),
        ("a\x01b", {}),
        ("ok", {"content_base64": "not base64"}),
        ("ok", {"filename": "../secret.txt"}),
        ("ok", {"filename": "x.pdf"}),
        ("ok", {"filename": "a\\b.md"}),
        ("ok", {"filename": "a\nb.txt"}),
        ("a" * (256 * 1024 + 1), {}),
    ],
)
def test_invalid_uploads_are_rejected_without_echo_or_records(client, factory, kb, value, changes):
    body = upload_body(value, **changes)
    r = call(client, kb[1], "POST", kb[4] + "/documents", body)
    assert r.status_code == 422, r.text
    assert "content_base64" not in r.text and "input" not in r.text
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(KnowledgeDocument)) == 0


def test_transport_limit_and_query_validation_do_not_echo(client, kb):
    r = call(client, kb[1], "POST", kb[4] + "/documents", upload_body(content_base64="SECRET" * 70000))
    assert r.status_code == 413 and "SECRET" not in r.text
    for query in [" ", "a" * 201, "x\0y"]:
        r = call(client, kb[1], "POST", kb[4] + "/search", {"query": query})
        assert r.status_code == 422
        assert "input" not in r.text


@pytest.mark.parametrize("role", ["Agent developer", "Viewer", "Approver"])
def test_source_acl_independent_of_roles_and_revocation(client, factory, kb, role):
    data = upload(client, kb)
    _, token, _, base, source, _ = kb
    uid, raw = member(factory, kb, role)
    path = source + "/documents/" + data["documentId"]
    c = call(client, token, "GET", path + "/revisions/1").json()["chunks"][0]["id"]
    assert call(client, raw, "GET", base).json()["total"] == 0
    assert call(client, raw, "GET", source).status_code == 403
    assert call(client, raw, "POST", base, {"name": "No", "request_id": str(uuid4())}).status_code == 403
    assert call(client, raw, "PUT", source + f"/grants/{uid}", {"access": "contributor"}).status_code == 403
    assert grant(client, kb, uid).status_code == 201
    assert call(client, raw, "GET", path).status_code == 200
    assert call(client, raw, "GET", source + "/citations/" + c).status_code == 200
    assert (
        call(client, raw, "POST", source + "/documents", upload_body(filename="new.txt")).status_code == 403
    )
    changed = grant(client, kb, uid, access="contributor", expected_revision=1)
    assert changed.status_code == 200
    assert (
        call(client, raw, "POST", source + "/documents", upload_body(filename="new.txt")).status_code == 201
    )
    assert grant(client, kb, uid, expected_revision=1).status_code == 409
    assert grant(client, kb, uid, expected_revision=2, enabled=False).status_code == 200
    assert call(client, raw, "GET", source + "/citations/" + c).status_code == 403
    assert call(client, raw, "POST", source + "/search", {"query": "otter"}).status_code == 403
    assert call(client, raw, "GET", path + "/revisions/1").status_code == 403


def test_workspace_account_and_source_disablement(client, factory, kb):
    upload(client, kb)
    _, token, wid, _, source, original = kb
    uid, raw = account(factory, platform=True)
    assert call(client, raw, "GET", source).status_code == 403
    assert grant(client, kb, uid).status_code == 422
    foreign_wid = create(client, raw, uid).json()["id"]
    foreign_source = source.replace(wid, foreign_wid)
    assert call(client, raw, "GET", foreign_source).status_code == 404
    assert call(client, token, "GET", source + "/documents/" + str(uuid4())).status_code == 404
    assert (
        call(
            client,
            token,
            "PATCH",
            source,
            {"name": original["name"], "enabled": False, "expected_revision": 1},
        ).status_code
        == 200
    )
    assert call(client, token, "GET", source + "/documents").status_code == 403
    assert (
        call(
            client,
            token,
            "PATCH",
            source,
            {"name": original["name"], "enabled": True, "expected_revision": 2},
        ).status_code
        == 200
    )
    with factory() as db:
        db.get(User, kb[0]).active = False
        db.commit()
    assert call(client, token, "GET", source).status_code == 401


def test_membership_revocation_and_replay_denied(client, factory, kb):
    body = upload_body()
    assert call(client, kb[1], "POST", kb[4] + "/documents", body).status_code == 201
    with factory() as db:
        db.scalar(select(Membership).where(Membership.user_id == kb[0])).status = "revoked"
        db.commit()
    assert call(client, kb[1], "POST", kb[4] + "/documents", body).status_code == 403


def test_processing_failure_preserves_current_content(client, factory, kb, monkeypatch):
    first = upload(client, kb)
    path = kb[4] + "/documents/" + first["documentId"]

    def fail(content):
        raise RuntimeError("PRIVATE parser details")

    monkeypatch.setattr(knowledge, "chunk_document", fail)
    body = {
        "request_id": str(uuid4()),
        "expected_revision": 1,
        "content_base64": encoded("Replacement secret"),
    }
    r = call(client, kb[1], "POST", path + "/reindex", body)
    assert r.status_code == 201 and r.json()["status"] == "failed"
    assert r.json()["errorCode"] == "processing_failed" and "PRIVATE" not in r.text
    assert call(client, kb[1], "POST", path + "/reindex", body).json() == r.json()
    assert call(client, kb[1], "GET", path).json()["currentRevision"] == 1
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(KnowledgeChunk)) == 1


def test_interrupted_processing_is_reconciled(client, factory, kb):
    first = upload(client, kb)
    with factory() as db:
        attempt = db.get(KnowledgeIngestion, first["id"])
        attempt.status, attempt.finished_at = "processing", None
        attempt.started_at = now() - timedelta(minutes=6)
        db.commit()
    r = call(client, kb[1], "GET", kb[4] + "/documents/" + first["documentId"])
    assert r.json()["ingestions"][0]["errorCode"] == "interrupted"
    assert r.json()["ingestions"][0]["status"] == "failed"


def test_revocation_during_processing_cannot_publish(client, factory, kb, monkeypatch):
    original = knowledge.chunk_document

    def revoke(content):
        with factory() as db:
            db.scalar(select(KnowledgeGrant).where(KnowledgeGrant.source_id == kb[5]["id"])).enabled = False
            db.commit()
        return original(content)

    monkeypatch.setattr(knowledge, "chunk_document", revoke)
    r = call(client, kb[1], "POST", kb[4] + "/documents", upload_body())
    assert r.status_code == 403
    with factory() as db:
        assert db.scalar(select(KnowledgeIngestion)).error_code == "access_changed"
        assert db.scalar(select(KnowledgeDocument)).current_revision == 0
        assert db.scalar(select(func.count()).select_from(KnowledgeChunk)) == 0


def test_document_retained_text_and_revision_quotas(client, factory, kb, monkeypatch):
    first = upload(client, kb, "otter")
    monkeypatch.setattr(knowledge, "MAX_DOCUMENTS", 1)
    assert (
        call(client, kb[1], "POST", kb[4] + "/documents", upload_body(filename="next.txt")).status_code == 409
    )
    path = kb[4] + "/documents/" + first["documentId"] + "/reindex"
    body = {"request_id": str(uuid4()), "expected_revision": 1}
    monkeypatch.setattr(
        knowledge, "SOURCE_BYTES", 19
    )  # Two five-byte revisions plus their chunk copies need 20.
    assert call(client, kb[1], "POST", path, body).status_code == 409
    monkeypatch.setattr(knowledge, "SOURCE_BYTES", 20)
    assert call(client, kb[1], "POST", path, body).status_code == 201
    monkeypatch.setattr(knowledge, "SOURCE_BYTES", 100)
    monkeypatch.setattr(knowledge, "MAX_DOCUMENT_REVISIONS", 2)
    assert (
        call(
            client, kb[1], "POST", path, body | {"request_id": str(uuid4()), "expected_revision": 2}
        ).status_code
        == 409
    )
    monkeypatch.setattr(knowledge, "MAX_DOCUMENT_REVISIONS", 100)
    monkeypatch.setattr(knowledge, "MAX_SOURCE_REVISIONS", 2)
    assert (
        call(
            client, kb[1], "POST", path, body | {"request_id": str(uuid4()), "expected_revision": 2}
        ).status_code
        == 409
    )


def test_real_postgres_search_ranking_current_revisions_and_citations(client, factory, kb):
    postgres(factory)
    first = upload(client, kb, "otter otter otter dolphin")
    upload(client, kb, "otter dolphin", filename="other.txt")
    path = kb[4] + "/search"
    r = call(client, kb[1], "POST", path, {"query": "OTTER", "limit": 2})
    assert r.status_code == 200, r.text
    results = r.json()["results"]
    assert len(results) == 2 and results[0]["documentId"] == first["documentId"]
    assert results[0]["score"] > results[1]["score"]
    assert call(client, kb[1], "GET", results[0]["citationUrl"]).json()["content"] == results[0]["content"]
    for query in ["unmatched", "') DROP TABLE users; --", "&&&"]:
        assert call(client, kb[1], "POST", path, {"query": query}).json()["results"] == []
    assert len(call(client, kb[1], "POST", path, {"query": "otter", "limit": 1}).json()["results"]) == 1
    body = {"request_id": str(uuid4()), "expected_revision": 1, "content_base64": encoded("turtle")}
    assert (
        call(
            client, kb[1], "POST", kb[4] + "/documents/" + first["documentId"] + "/reindex", body
        ).status_code
        == 201
    )
    remaining = call(client, kb[1], "POST", path, {"query": "otter"}).json()["results"]
    assert len(remaining) == 1 and remaining[0]["documentId"] != first["documentId"]
    uid, raw = member(factory, kb)
    assert call(client, raw, "POST", path, {"query": "otter"}).status_code == 403
    assert grant(client, kb, uid).status_code == 201
    assert len(call(client, raw, "POST", path, {"query": "otter"}).json()["results"]) == 1
    assert grant(client, kb, uid, enabled=False, expected_revision=1).status_code == 200
    assert call(client, raw, "GET", results[0]["citationUrl"]).status_code == 403
    assert call(client, raw, "POST", path, {"query": "otter"}).status_code == 403


def test_sqlite_search_has_no_fake_fallback(client, factory, kb):
    if factory.kw["bind"].dialect.name != "sqlite":
        pytest.skip("SQLite-only explicit unsupported path")
    assert call(client, kb[1], "POST", kb[4] + "/search", {"query": "otter"}).status_code == 503


@pytest.mark.parametrize("operation", ["retry", "reindex", "quota"])
def test_concurrent_admission_retry_and_quota(client, factory, kb, operation, monkeypatch):
    postgres(factory)
    first = upload(client, kb)
    rid = str(uuid4())
    barrier = Barrier(2)
    if operation == "quota":
        monkeypatch.setattr(knowledge, "MAX_DOCUMENTS", 2)

    def run(index):
        with TestClient(main.app, base_url="http://localhost:3000") as session:
            barrier.wait(timeout=10)
            if operation == "reindex":
                path = kb[4] + "/documents/" + first["documentId"] + "/reindex"
                body = {"request_id": str(uuid4()), "expected_revision": 1}
            else:
                path = kb[4] + "/documents"
                body = upload_body(
                    filename="retry.txt" if operation == "retry" else f"new-{index}.txt",
                    request_id=rid if operation == "retry" else str(uuid4()),
                )
            return call(session, kb[1], "POST", path, body).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(run, range(2)))
    assert statuses in ([[200, 201], [201, 202]] if operation == "retry" else [[201, 409]])
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(KnowledgeDocument)) == (
            1 if operation == "reindex" else 2
        )


@pytest.mark.parametrize(
    "endpoint,body", [("/search", {"query": "\ud800"}), ("/documents", upload_body(filename="\ud800.txt"))]
)
def test_escaped_surrogates_are_rejected_safely(client, kb, endpoint, body):
    import json

    response = client.post(
        kb[4] + endpoint,
        content=json.dumps(body),
        headers={
            "Cookie": f"{main.cfg.cookie_name}={kb[1]}",
            "Origin": "http://localhost:3000",
            "X-CSRF-Token": main.csrf(kb[1]),
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 422
    assert "input" not in response.text


def test_search_keeps_regular_words_at_chunk_boundaries(client, factory, kb):
    postgres(factory)
    content = "x " * 997 + " boundaryterm final"
    item = upload(client, kb, content)
    result = call(client, kb[1], "POST", kb[4] + "/search", {"query": "boundaryterm"})
    assert result.status_code == 200
    assert result.json()["results"][0]["documentId"] == item["documentId"]


def test_current_index_survives_failed_replacement(client, factory, kb, monkeypatch):
    postgres(factory)
    first = upload(client, kb, "otter original")

    def fail(content):
        raise ValueError("processor failure")

    monkeypatch.setattr(knowledge, "chunk_document", fail)
    path = kb[4] + "/documents/" + first["documentId"] + "/reindex"
    result = call(
        client,
        kb[1],
        "POST",
        path,
        {"request_id": str(uuid4()), "expected_revision": 1, "content_base64": encoded("replacement")},
    )
    assert result.json()["status"] == "failed"
    matches = call(client, kb[1], "POST", kb[4] + "/search", {"query": "otter"}).json()["results"]
    assert len(matches) == 1 and matches[0]["revision"] == 1
    assert call(client, kb[1], "POST", kb[4] + "/search", {"query": "replacement"}).json()["results"] == []


def test_search_and_citation_cannot_cross_sources_or_workspaces(client, factory, kb):
    postgres(factory)
    data = upload(client, kb)
    second = call(client, kb[1], "POST", kb[3], {"name": "Another", "request_id": str(uuid4())}).json()
    second_path = kb[3] + "/" + second["id"]
    upload(client, (*kb[:4], second_path, second), "otter classified")
    uid, raw = member(factory, kb)
    grant(client, kb, uid)
    result = call(client, raw, "POST", kb[4] + "/search", {"query": "otter"}).json()["results"]
    assert len(result) == 1 and result[0]["documentId"] == data["documentId"]
    assert call(client, raw, "POST", second_path + "/search", {"query": "otter"}).status_code == 403
    assert (
        call(client, kb[1], "GET", second_path + "/citations/" + result[0]["citationId"]).status_code == 404
    )
    outsider, token = account(factory)
    foreign_wid = create(client, token, outsider).json()["id"]
    assert call(client, token, "GET", result[0]["citationUrl"].replace(kb[2], foreign_wid)).status_code == 404
