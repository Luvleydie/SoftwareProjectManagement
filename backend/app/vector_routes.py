"""Explicit private indexing; chat never blocks on indexing whole documents."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from .main import Artifact, db_session, identity, owned, validate_publication
from .records import record_activity
from .vector_search import MAX_INDEX_CHUNKS, VectorError, _private_passages, index_documents, index_status

router = APIRouter(prefix='/api', tags=['semantic-search'])


class IndexConsent(BaseModel):
    consent: bool = False
    document_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=20)


def documents_for_case(db, owner_id, case_id):
    owned(db, case_id, owner_id, 'cases')
    return [dict(row.data) for row in db.scalars(select(Artifact).where(
        Artifact.owner_id == owner_id, Artifact.case_id == case_id, Artifact.kind == 'documents').order_by(Artifact.id))
        if row.data.get('text', '').strip()]


@router.get('/cases/{case_id}/vector-index')
def status(case_id: UUID, auth=Depends(identity), db=Depends(db_session)):
    documents = documents_for_case(db, auth[0].id, str(case_id))
    try:
        return index_status(auth[0].id, str(case_id), documents)
    except VectorError as error:
        raise HTTPException(503, str(error)) from None


@router.post('/cases/{case_id}/vector-index')
def prepare(case_id: UUID, body: IndexConsent, auth=Depends(identity), db=Depends(db_session)):
    if not body.consent:
        raise HTTPException(422, 'Autoriza enviar el texto de este expediente para preparar la búsqueda semántica.')
    documents = documents_for_case(db, auth[0].id, str(case_id))
    owner_id, token_hash = auth[0].id, auth[1].token_hash
    db.rollback()
    try:
        if body.document_ids is not None:
            selected_ids = {str(value) for value in body.document_ids}
            selected = [document for document in documents if document['id'] in selected_ids]
            if len(selected) != len(selected_ids):
                raise HTTPException(404, 'Un documento no está disponible en este expediente.')
            if len(selected_ids) != len(body.document_ids):
                raise HTTPException(422, 'Selecciona documentos distintos.')
        else:
            # One bounded batch per explicit click. A case can have more than
            # 20 documents without making its status or later batches unusable.
            current = index_status(owner_id, str(case_id), documents)
            ready_ids = {item['document_id'] for item in current['documents'] if item['status'] == 'ready'}
            selected, chunks = [], 0
            for document in documents:
                if document['id'] in ready_ids:
                    continue
                count = len(_private_passages(document))
                if selected and (len(selected) == 20 or chunks + count > MAX_INDEX_CHUNKS):
                    break
                selected.append(document)
                chunks += count
        index_documents(owner_id, str(case_id), selected, consent=True)
        validate_publication(db, owner_id, token_hash, str(case_id), [d['id'] for d in selected], expected_documents=selected)
        record_activity(db, owner_id, 'documents.indexed', 'Preparaste la búsqueda semántica del expediente.', str(case_id))
        db.commit()
        return index_status(owner_id, str(case_id), documents)
    except VectorError as error:
        raise HTTPException(503, str(error)) from None
