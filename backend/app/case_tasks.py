"""Personal case tasks. Dates are supplied by the user, never legal deadlines."""
import re
from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from .main import Artifact, db_session, identity, lock_case, owned
from .records import record_activity

router = APIRouter(prefix='/api/cases', tags=['pendientes'])


class TaskInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=150)
    notes: str = Field(default='', max_length=2000)
    due_date: str = Field(default='', max_length=10)

    @field_validator('due_date')
    @classmethod
    def valid_date(cls, value):
        if value:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                raise ValueError('Usa una fecha válida.')
            date.fromisoformat(value)
        return value


class TaskUpdate(TaskInput):
    completed: bool
    expected_revision: int = Field(ge=1)


def task_row(db, owner_id, case_id, task_id, expected_revision):
    lock_case(db, case_id, owner_id)
    row = db.scalar(select(Artifact).where(
        Artifact.id == task_id, Artifact.owner_id == owner_id,
        Artifact.case_id == case_id, Artifact.kind == 'tasks'
    ).with_for_update().execution_options(populate_existing=True))
    if not row:
        raise HTTPException(404, 'Pendiente no disponible.')
    if row.data['revision'] != expected_revision:
        raise HTTPException(409, 'Este pendiente cambió. Actualiza la lista antes de intentarlo otra vez.')
    return row


@router.get('/{case_id}/tasks')
def list_tasks(case_id: UUID, auth=Depends(identity), db=Depends(db_session)):
    owned(db, str(case_id), auth[0].id, 'cases')
    return sorted([row.data for row in db.scalars(select(Artifact).where(
        Artifact.owner_id == auth[0].id, Artifact.case_id == str(case_id), Artifact.kind == 'tasks'))],
        key=lambda task: (task['completed'], task['due_date'] or '9999-12-31', task['created_at'], task['id']))


@router.post('/{case_id}/tasks', status_code=201)
def create_task(case_id: UUID, body: TaskInput, auth=Depends(identity), db=Depends(db_session)):
    lock_case(db, str(case_id), auth[0].id)
    count = db.scalar(select(func.count()).select_from(Artifact).where(
        Artifact.owner_id == auth[0].id, Artifact.case_id == str(case_id), Artifact.kind == 'tasks'))
    if count >= 500:
        raise HTTPException(422, 'Este expediente llegó a 500 pendientes. Elimina los que ya no necesites.')
    now = datetime.now(timezone.utc).isoformat()
    data = {**body.model_dump(), 'id': str(uuid4()), 'case_id': str(case_id), 'revision': 1,
            'completed': False, 'created_at': now, 'updated_at': now, 'completed_at': None}
    db.add(Artifact(id=data['id'], owner_id=auth[0].id, case_id=str(case_id), kind='tasks', data=data))
    record_activity(db, auth[0].id, 'task.created', 'Añadiste un pendiente.', str(case_id), resource_id=data['id'])
    db.commit()
    return data


@router.patch('/{case_id}/tasks/{task_id}')
def update_task(case_id: UUID, task_id: UUID, body: TaskUpdate, auth=Depends(identity), db=Depends(db_session)):
    row = task_row(db, auth[0].id, str(case_id), str(task_id), body.expected_revision)
    now = datetime.now(timezone.utc).isoformat()
    data = {**row.data, **body.model_dump(exclude={'expected_revision'}), 'revision': row.data['revision'] + 1,
            'updated_at': now, 'completed_at': (row.data['completed_at'] or now) if body.completed else None}
    row.data = data
    record_activity(db, auth[0].id, 'task.updated', 'Actualizaste un pendiente.', str(case_id), resource_id=row.id)
    db.commit()
    return data


@router.delete('/{case_id}/tasks/{task_id}', status_code=204)
def delete_task(case_id: UUID, task_id: UUID, expected_revision: int = Query(ge=1), auth=Depends(identity), db=Depends(db_session)):
    row = task_row(db, auth[0].id, str(case_id), str(task_id), expected_revision)
    db.delete(row)
    record_activity(db, auth[0].id, 'task.deleted', 'Eliminaste un pendiente.', str(case_id))
    db.commit()
