"""Source-authorized text ingestion, lexical retrieval and immutable citations."""

import hashlib
from datetime import timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import func, literal_column, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session as DBSession

from .agents import fingerprint, timestamp
from .database import get_db
from .knowledge_contracts import (
    MAX_DOCUMENT_REVISIONS,
    MAX_DOCUMENTS,
    MAX_SOURCE_REVISIONS,
    SOURCE_BYTES,
    CreateSource,
    GrantSource,
    ReindexDocument,
    SearchKnowledge,
    UpdateSource,
    UploadDocument,
    chunk_document,
    decode_document,
)
from .model_connections import WorkspaceId
from .models import (
    KnowledgeChunk as Chunk,
    KnowledgeDocument as Document,
    KnowledgeGrant as Grant,
    KnowledgeIngestion as Ingestion,
    KnowledgeRevision as Revision,
    KnowledgeSource as Source,
    Membership,
    User,
    Workspace,
    now,
)


class PrivateValidationRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def safe_handler(request):
            if request.method in {"POST", "PUT", "PATCH"}:
                parts, size = [], 0
                async for part in request.stream():
                    size += len(part)
                    if size > 400000:
                        raise HTTPException(413, "Knowledge request exceeds the transport limit")
                    parts.append(part)
                request._body = b"".join(parts)
            try:
                return await handler(request)
            except RequestValidationError:
                # Validation errors must not echo a document, base64 upload or search query.
                raise HTTPException(422, "Invalid knowledge request. Check field types, formats and limits.")

        return safe_handler


def knowledge_router(authenticated, audit):
    router = APIRouter(prefix="/api/workspaces/{wid}/knowledge", route_class=PrivateValidationRoute)

    def record(db, request, user, wid, action, resource, result="success", **details):
        audit(
            db, request, "knowledge." + action, result, user.id, resource, details or None, workspace_id=wid
        )

    def deny(db, request, user, wid, resource, detail="Knowledge access denied"):
        record(db, request, user, wid, "access", resource, "denied")
        db.commit()
        raise HTTPException(403, detail)

    def member(db, request, user, wid, admin=False):
        # Lock for content reads as well as writes: revocation/disablement and retrieval serialize.
        workspace = db.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
        membership = db.scalar(
            select(Membership)
            .where(Membership.workspace_id == wid, Membership.user_id == user.id)
            .execution_options(populate_existing=True)
        )
        if (
            not workspace
            or not user.active
            or not user.onboarded
            or not membership
            or membership.status != "active"
            or (admin and membership.role != "Workspace admin")
        ):
            deny(db, request, user, wid, "knowledge")
        return membership

    def source(db, request, user, wid, sid, *, content=False, contribute=False, admin=False):
        membership = member(db, request, user, wid, admin)
        item = db.scalar(
            select(Source)
            .where(Source.id == str(sid), Source.workspace_id == wid)
            .execution_options(populate_existing=True)
        )
        if not item:
            raise HTTPException(404, "Knowledge source not found")
        grant = db.scalar(
            select(Grant)
            .where(Grant.source_id == item.id, Grant.user_id == user.id)
            .execution_options(populate_existing=True)
        )
        permitted = grant and grant.enabled
        if content or contribute:
            if not item.enabled or not permitted or (contribute and grant.access != "contributor"):
                deny(db, request, user, wid, item.id)
        elif membership.role != "Workspace admin" and not permitted:
            deny(db, request, user, wid, item.id)
        return item, membership, grant

    def reconcile(db, request, user, wid, item):
        rows = db.scalars(
            select(Ingestion).where(
                Ingestion.source_id == item.id,
                Ingestion.status == "processing",
                Ingestion.started_at < now() - timedelta(minutes=5),
            )
        )
        for attempt in rows:
            attempt.status, attempt.error_code, attempt.finished_at = "failed", "interrupted", now()
            record(db, request, user, wid, "ingestion", attempt.id, "failed", reason="interrupted")
        db.flush()

    def counts(db, item):
        rows = db.execute(
            select(Ingestion.status, func.count())
            .where(Ingestion.source_id == item.id)
            .group_by(Ingestion.status)
        )
        return dict(rows.all())

    def source_json(db, item, membership, grant):
        return {
            "id": item.id,
            "workspaceId": item.workspace_id,
            "name": item.name,
            "description": item.description,
            "ownerId": item.owner_id,
            "enabled": item.enabled,
            "revision": item.revision,
            "canManage": membership.role == "Workspace admin",
            "canRead": bool(item.enabled and grant and grant.enabled),
            "canContribute": bool(item.enabled and grant and grant.enabled and grant.access == "contributor"),
            "retrievalMethod": "postgresql_full_text_simple",
            "ingestionCounts": counts(db, item),
            "createdAt": timestamp(item.created_at),
            "updatedAt": timestamp(item.updated_at),
        }

    def grant_json(grant):
        return {
            "userId": grant.user_id,
            "access": grant.access,
            "enabled": grant.enabled,
            "revision": grant.revision,
        }

    def revision_json(revision):
        return {
            "id": revision.id,
            "number": revision.number,
            "byteSize": revision.byte_size,
            "sha256": revision.content_sha256,
            "processorVersion": revision.processor_version,
            "chunkerVersion": revision.chunker_version,
            "createdAt": timestamp(revision.created_at),
        }

    def attempt_json(db, attempt):
        revision = db.get(Revision, attempt.revision_id)
        return {
            "id": attempt.id,
            "status": attempt.status,
            "errorCode": attempt.error_code,
            "documentId": revision.document_id,
            "revision": revision_json(revision),
            "startedAt": timestamp(attempt.started_at),
            "finishedAt": timestamp(attempt.finished_at) if attempt.finished_at else None,
        }

    def find_document(db, sid, did):
        item = db.scalar(
            select(Document)
            .where(Document.id == str(did), Document.source_id == sid)
            .execution_options(populate_existing=True)
        )
        if not item:
            raise HTTPException(404, "Knowledge document not found")
        return item

    @router.get("/sources")
    def sources(
        wid: WorkspaceId,
        request: Request,
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        membership = member(db, request, user, wid)
        filters = [Source.workspace_id == wid]
        if membership.role != "Workspace admin":
            filters.append(
                Source.id.in_(
                    select(Grant.source_id).where(Grant.user_id == user.id, Grant.enabled.is_(True))
                )
            )
        items = list(
            db.scalars(
                select(Source)
                .where(*filters)
                .order_by(Source.created_at.desc(), Source.id)
                .limit(limit)
                .offset(offset)
            )
        )
        result = []
        for item in items:
            reconcile(db, request, user, wid, item)
            grant = db.scalar(select(Grant).where(Grant.source_id == item.id, Grant.user_id == user.id))
            result.append(source_json(db, item, membership, grant))
        total = db.scalar(select(func.count()).select_from(Source).where(*filters))
        db.commit()
        return {"sources": result, "total": total}

    @router.post("/sources", status_code=201)
    def create_source(
        wid: WorkspaceId,
        body: CreateSource,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        membership = member(db, request, user, wid, True)
        mark = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        item = db.scalar(
            select(Source).where(Source.workspace_id == wid, Source.request_key == str(body.request_id))
        )
        if item:
            if item.owner_id != user.id or item.fingerprint != mark:
                raise HTTPException(409, "Source creation request already used")
            response.status_code = 200
        else:
            if db.scalar(
                select(Source.id).where(
                    Source.workspace_id == wid, Source.normalized_name == body.name.casefold()
                )
            ):
                raise HTTPException(409, "A knowledge source with this name already exists")
            item = Source(
                workspace_id=wid,
                owner_id=user.id,
                name=body.name,
                normalized_name=body.name.casefold(),
                description=body.description,
                enabled=body.enabled,
                request_key=str(body.request_id),
                fingerprint=mark,
            )
            db.add(item)
            db.flush()
            db.add(Grant(source_id=item.id, user_id=user.id, access="contributor", updated_by=user.id))
            db.flush()
            record(db, request, user, wid, "source_created", item.id)
            record(
                db,
                request,
                user,
                wid,
                "grant_changed",
                item.id,
                target_user_id=user.id,
                access="contributor",
                enabled=True,
            )
        grant = db.scalar(select(Grant).where(Grant.source_id == item.id, Grant.user_id == user.id))
        result = source_json(db, item, membership, grant)
        db.commit()
        return result

    @router.get("/sources/{sid}")
    def source_detail(
        wid: WorkspaceId,
        sid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, membership, grant = source(db, request, user, wid, sid)
        reconcile(db, request, user, wid, item)
        result = source_json(db, item, membership, grant)
        # Explicit pagination on the grant endpoint avoids hiding grants beyond a fixed slice.
        db.commit()
        return result

    @router.patch("/sources/{sid}")
    def update_source(
        wid: WorkspaceId,
        sid: UUID,
        body: UpdateSource,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, membership, grant = source(db, request, user, wid, sid, admin=True)
        if item.revision != body.expected_revision:
            raise HTTPException(409, "Source changed. Reload before saving.")
        collision = db.scalar(
            select(Source.id).where(
                Source.workspace_id == wid,
                Source.id != item.id,
                Source.normalized_name == body.name.casefold(),
            )
        )
        if collision:
            raise HTTPException(409, "A knowledge source with this name already exists")
        item.name, item.normalized_name = body.name, body.name.casefold()
        item.description, item.enabled = body.description, body.enabled
        item.revision += 1
        item.updated_at = now()
        record(
            db, request, user, wid, "source_updated", item.id, revision=item.revision, enabled=item.enabled
        )
        result = source_json(db, item, membership, grant)
        db.commit()
        return result

    @router.get("/sources/{sid}/grants")
    def grants(
        wid: WorkspaceId,
        sid: UUID,
        request: Request,
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, admin=True)
        rows = db.scalars(
            select(Grant).where(Grant.source_id == item.id).order_by(Grant.id).limit(limit).offset(offset)
        )
        result = {
            "grants": [grant_json(g) for g in rows],
            "total": db.scalar(select(func.count()).select_from(Grant).where(Grant.source_id == item.id)),
        }
        db.commit()
        return result

    @router.put("/sources/{sid}/grants/{uid}")
    def set_grant(
        wid: WorkspaceId,
        sid: UUID,
        uid: UUID,
        body: GrantSource,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, admin=True)
        grant = db.scalar(select(Grant).where(Grant.source_id == item.id, Grant.user_id == str(uid)))
        target = db.scalar(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                User.id == str(uid),
                User.active.is_(True),
                User.onboarded.is_(True),
                Membership.workspace_id == wid,
                Membership.status == "active",
            )
        )
        if body.enabled and not target:
            raise HTTPException(422, "Choose an active onboarded workspace member")
        if grant:
            if (
                body.expected_revision is None
                and grant.access == body.access
                and grant.enabled == body.enabled
            ):
                result = grant_json(grant)
                db.commit()
                return result
            if grant.revision != body.expected_revision:
                raise HTTPException(409, "Grant changed. Reload before saving.")
            grant.revision += 1
        else:
            if body.expected_revision is not None or not target:
                raise HTTPException(409, "Grant does not exist")
            grant = Grant(source_id=item.id, user_id=str(uid), updated_by=user.id)
            db.add(grant)
            response.status_code = 201
        grant.access, grant.enabled, grant.updated_by, grant.updated_at = (
            body.access,
            body.enabled,
            user.id,
            now(),
        )
        db.flush()
        record(
            db,
            request,
            user,
            wid,
            "grant_changed",
            item.id,
            target_user_id=str(uid),
            access=grant.access,
            enabled=grant.enabled,
            revision=grant.revision,
        )
        result = grant_json(grant)
        db.commit()
        return result

    def start_ingestion(db, request, user, wid, item, document, content, request_id, mark, expected=None):
        reconcile(db, request, user, wid, item)
        previous = db.scalar(
            select(Ingestion).where(
                Ingestion.source_id == item.id,
                Ingestion.user_id == user.id,
                Ingestion.request_key == str(request_id),
            )
        )
        if previous:
            if previous.fingerprint != mark:
                raise HTTPException(409, "Ingestion request already used")
            result = attempt_json(db, previous)
            db.commit()
            return None, result
        if document and document.current_revision != expected:
            raise HTTPException(409, "Document changed. Reload before reindexing.")
        if document and db.scalar(
            select(Ingestion.id)
            .join(Revision, Revision.id == Ingestion.revision_id)
            .where(Revision.document_id == document.id, Ingestion.status == "processing")
        ):
            raise HTTPException(409, "Document ingestion is already processing")
        usage, revisions = db.execute(
            select(func.coalesce(func.sum(Revision.byte_size), 0), func.count())
            .join(Document, Revision.document_id == Document.id)
            .where(Document.source_id == item.id)
        ).one()
        size = len(content.encode("utf-8"))
        # Canonical content plus non-overlapping chunk copies both count toward the text quota.
        if (usage + size) * 2 > SOURCE_BYTES or revisions >= MAX_SOURCE_REVISIONS:
            raise HTTPException(409, "Source retained-data limit reached")
        if document and document.latest_revision >= MAX_DOCUMENT_REVISIONS:
            raise HTTPException(409, "Document revision limit reached")
        if not document:
            if (
                db.scalar(select(func.count()).select_from(Document).where(Document.source_id == item.id))
                >= MAX_DOCUMENTS
            ):
                raise HTTPException(409, "Source document limit reached")
            document = Document(
                source_id=item.id,
                filename=request.state.knowledge_filename,
                normalized_filename=request.state.knowledge_filename.casefold(),
            )
            if db.scalar(
                select(Document.id).where(
                    Document.source_id == item.id,
                    Document.normalized_filename == document.normalized_filename,
                )
            ):
                raise HTTPException(409, "Document exists. Use reindex to replace its content.")
            db.add(document)
            db.flush()
        document.latest_revision += 1
        revision = Revision(
            document_id=document.id,
            number=document.latest_revision,
            content=content,
            byte_size=size,
            content_sha256=hashlib.sha256(content.encode()).hexdigest(),
            created_by=user.id,
        )
        db.add(revision)
        db.flush()
        attempt = Ingestion(
            source_id=item.id,
            revision_id=revision.id,
            user_id=user.id,
            request_key=str(request_id),
            fingerprint=mark,
        )
        db.add(attempt)
        db.flush()
        record(
            db,
            request,
            user,
            wid,
            "ingestion_started",
            attempt.id,
            document_id=document.id,
            revision=revision.number,
        )
        attempt_id = attempt.id
        db.commit()
        return attempt_id, None

    def finish_ingestion(db, request, user, wid, sid, attempt_id, content):
        failure = None
        try:
            chunks = chunk_document(content)
        except Exception:
            # Preserve the attempt without logging document/parser exception text.
            chunks, failure = [], "processing_failed"
        db.expire_all()
        try:
            live_user = authenticated(request, db)
            item, _, _ = source(db, request, live_user, wid, sid, contribute=True)
        except HTTPException:
            db.rollback()
            member_lock = db.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
            attempt = db.get(Ingestion, attempt_id, populate_existing=True)
            if member_lock and attempt and attempt.status == "processing":
                attempt.status, attempt.error_code, attempt.finished_at = "failed", "access_changed", now()
                record(db, request, user, wid, "ingestion", attempt.id, "failed", reason="access_changed")
                db.commit()
            raise
        attempt = db.get(Ingestion, attempt_id, populate_existing=True)
        if attempt.status != "processing":
            result = attempt_json(db, attempt)
            db.commit()
            return result
        revision = db.get(Revision, attempt.revision_id)
        document = db.get(Document, revision.document_id, populate_existing=True)
        started = attempt.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if now() - started >= timedelta(minutes=5):
            failure = "interrupted"
        if failure is None:
            for ordinal, (start, end, part) in enumerate(chunks):
                db.add(
                    Chunk(
                        revision_id=revision.id, ordinal=ordinal, start_char=start, end_char=end, content=part
                    )
                )
            document.current_revision = revision.number
        attempt.status = "failed" if failure else "succeeded"
        attempt.error_code, attempt.finished_at = failure, now()
        record(
            db,
            request,
            user,
            wid,
            "ingestion",
            attempt.id,
            attempt.status,
            document_id=document.id,
            revision=revision.number,
            reason=failure,
        )
        result = attempt_json(db, attempt)
        db.commit()
        return result

    @router.post("/sources/{sid}/documents", status_code=201)
    def upload(
        wid: WorkspaceId,
        sid: UUID,
        body: UploadDocument,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, contribute=True)
        try:
            content = decode_document(body.content_base64)
        except ValueError as error:
            raise HTTPException(422, str(error))
        request.state.knowledge_filename = body.filename
        mark = fingerprint({"filename": body.filename, "content": content, "operation": "upload"})
        attempt_id, previous = start_ingestion(
            db, request, user, wid, item, None, content, body.request_id, mark
        )
        if previous:
            response.status_code = 202 if previous["status"] == "processing" else 200
            return previous
        return finish_ingestion(db, request, user, wid, sid, attempt_id, content)

    @router.post("/sources/{sid}/documents/{did}/reindex", status_code=201)
    def reindex(
        wid: WorkspaceId,
        sid: UUID,
        did: UUID,
        body: ReindexDocument,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, contribute=True)
        document = find_document(db, item.id, did)
        if body.content_base64 is None:
            revision = db.scalar(
                select(Revision).where(
                    Revision.document_id == document.id, Revision.number == body.expected_revision
                )
            )
            if not revision:
                raise HTTPException(409, "Choose an existing document revision or provide replacement text")
            content = revision.content
        else:
            try:
                content = decode_document(body.content_base64)
            except ValueError as error:
                raise HTTPException(422, str(error))
        mark = fingerprint(
            {
                "document_id": document.id,
                "content": content,
                "expected_revision": body.expected_revision,
                "operation": "reindex",
            }
        )
        attempt_id, previous = start_ingestion(
            db, request, user, wid, item, document, content, body.request_id, mark, body.expected_revision
        )
        if previous:
            response.status_code = 202 if previous["status"] == "processing" else 200
            return previous
        return finish_ingestion(db, request, user, wid, sid, attempt_id, content)

    @router.get("/sources/{sid}/documents")
    def documents(
        wid: WorkspaceId,
        sid: UUID,
        request: Request,
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, content=True)
        reconcile(db, request, user, wid, item)
        rows = db.scalars(
            select(Document)
            .where(Document.source_id == item.id)
            .order_by(Document.created_at, Document.id)
            .limit(limit)
            .offset(offset)
        )
        result = {
            "documents": [
                {
                    "id": d.id,
                    "filename": d.filename,
                    "currentRevision": d.current_revision,
                    "latestRevision": d.latest_revision,
                }
                for d in rows
            ],
            "total": db.scalar(
                select(func.count()).select_from(Document).where(Document.source_id == item.id)
            ),
        }
        db.commit()
        return result

    @router.get("/sources/{sid}/documents/{did}")
    def document_detail(
        wid: WorkspaceId,
        sid: UUID,
        did: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, content=True)
        reconcile(db, request, user, wid, item)
        document = find_document(db, item.id, did)
        attempts = db.scalars(
            select(Ingestion)
            .join(Revision, Ingestion.revision_id == Revision.id)
            .where(Revision.document_id == document.id)
            .order_by(Revision.number.desc())
        )
        result = {
            "id": document.id,
            "filename": document.filename,
            "currentRevision": document.current_revision,
            "latestRevision": document.latest_revision,
            "ingestions": [attempt_json(db, a) for a in attempts],
        }
        db.commit()
        return result

    @router.get("/sources/{sid}/documents/{did}/revisions/{number}")
    def document_revision(
        wid: WorkspaceId,
        sid: UUID,
        did: UUID,
        number: int,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, content=True)
        document = find_document(db, item.id, did)
        revision = db.scalar(
            select(Revision).where(Revision.document_id == document.id, Revision.number == number)
        )
        if not revision:
            raise HTTPException(404, "Document revision not found")
        chunks = list(
            db.scalars(select(Chunk).where(Chunk.revision_id == revision.id).order_by(Chunk.ordinal))
        )
        result = {
            **revision_json(revision),
            "documentId": document.id,
            "filename": document.filename,
            "content": revision.content,
            "chunks": [
                {"id": c.id, "ordinal": c.ordinal, "startChar": c.start_char, "endChar": c.end_char}
                for c in chunks
            ],
        }
        record(db, request, user, wid, "revision_read", revision.id)
        db.commit()
        return result

    @router.get("/sources/{sid}/citations/{cid}")
    def citation(
        wid: WorkspaceId,
        sid: UUID,
        cid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, content=True)
        row = db.execute(
            select(Chunk, Revision, Document)
            .join(Revision, Chunk.revision_id == Revision.id)
            .join(Document, Revision.document_id == Document.id)
            .where(Chunk.id == str(cid), Document.source_id == item.id)
        ).first()
        if not row:
            raise HTTPException(404, "Citation not found")
        chunk, revision, document = row
        result = {
            "id": chunk.id,
            "sourceId": item.id,
            "documentId": document.id,
            "filename": document.filename,
            "revision": revision.number,
            "revisionId": revision.id,
            "ordinal": chunk.ordinal,
            "startChar": chunk.start_char,
            "endChar": chunk.end_char,
            "content": chunk.content,
            "isCurrent": document.current_revision == revision.number,
        }
        record(db, request, user, wid, "citation_read", chunk.id)
        db.commit()
        return result

    @router.post("/sources/{sid}/search")
    def search(
        wid: WorkspaceId,
        sid: UUID,
        body: SearchKnowledge,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        item, _, _ = source(db, request, user, wid, sid, content=True)
        if db.bind.dialect.name != "postgresql":
            raise HTTPException(503, "Knowledge search requires PostgreSQL")
        db.execute(text("SET LOCAL statement_timeout = '3000ms'"))
        vector = func.to_tsvector(literal_column("'simple'::regconfig"), Chunk.content)
        query = func.plainto_tsquery(literal_column("'simple'::regconfig"), body.query)
        rank = func.ts_rank_cd(vector, query).label("score")
        try:
            rows = db.execute(
                select(Chunk, Revision, Document, rank)
                .join(Revision, Chunk.revision_id == Revision.id)
                .join(Document, Revision.document_id == Document.id)
                .where(
                    Document.source_id == item.id,
                    Document.current_revision == Revision.number,
                    vector.op("@@")(query),
                )
                .order_by(rank.desc(), Document.id, Chunk.ordinal)
                .limit(body.limit)
            ).all()
        except DBAPIError:
            db.rollback()
            raise HTTPException(503, "Knowledge search unavailable. Retry later.")
        result = {
            "method": "postgresql_full_text_simple",
            "results": [
                {
                    "citationId": c.id,
                    "sourceId": item.id,
                    "documentId": d.id,
                    "filename": d.filename,
                    "revisionId": r.id,
                    "revision": r.number,
                    "ordinal": c.ordinal,
                    "startChar": c.start_char,
                    "endChar": c.end_char,
                    "content": c.content,
                    "score": float(score),
                    "citationUrl": f"/api/workspaces/{wid}/knowledge/sources/{sid}/citations/{c.id}",
                }
                for c, r, d, score in rows
            ],
        }
        record(db, request, user, wid, "searched", item.id, result_count=len(rows))
        db.commit()
        return result

    return router
