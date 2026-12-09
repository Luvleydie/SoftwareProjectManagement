"""Read the private activity timeline and resolve links to surviving workspace items."""
from collections import defaultdict
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import and_, case, func, or_, select

from .records import ActivityResource, ActivityRow


Category = Literal['case', 'document', 'draft', 'chat', 'risk', 'task', 'profile', 'other']
ARTIFACT_KINDS = {'case': 'cases', 'document': 'documents', 'draft': 'drafts',
                  'chat': 'consultations', 'risk': 'consultations', 'task': 'tasks'}


def _legacy_matches(db, owner_id, rows):
    """Old demo events share their artifact's exact time. Do not guess from proximity."""
    from .main import Artifact

    candidates = {(row.case_id or '', ARTIFACT_KINDS[category], row.created_at)
                  for row, resource_id, category in rows
                  if not resource_id and category in {'document', 'draft', 'chat', 'risk'}
                  and (row.action.endswith('.created') or row.action == 'drafts.updated')}
    if not candidates:
        return {}
    dates = {stamp for _, _, stamp in candidates}
    created = Artifact.data['created_at'].as_string()
    updated = Artifact.data['updated_at'].as_string()
    matches = defaultdict(list)
    for case_id, kind, identifier, created_at, updated_at in db.execute(
        select(Artifact.case_id, Artifact.kind, Artifact.id, created, updated).where(
            Artifact.owner_id == owner_id, Artifact.case_id.in_({c for c, _, _ in candidates}),
            Artifact.kind.in_({k for _, k, _ in candidates}), or_(created.in_(dates), updated.in_(dates)))):
        key = (case_id, kind, updated_at if kind == 'drafts' else created_at)
        if key in candidates:
            matches[key].append(identifier)
    return {key: ids[0] for key, ids in matches.items() if len(ids) == 1}


def account_history(db, owner_id, *, limit=None, before=None, case_id=None, category=None):
    from .main import Artifact

    # Unlinked events from older installations use their original action and wording.
    action = ActivityRow.action
    kind = func.coalesce(ActivityResource.category, case(
        (action.like('cases.%'), 'case'), (action.like('examples.%'), 'case'),
        (or_(action.like('document.%'), action.like('documents.%')), 'document'),
        (action.like('drafts.%'), 'draft'), (action.like('task.%'), 'task'),
        (action.like('profile.%'), 'profile'),
        (and_(action.like('consultations.%'), ActivityRow.description == 'Revisión de riesgos guardada.'), 'risk'),
        (action.like('consultations.%'), 'chat'), else_='other'))
    query = select(ActivityRow, ActivityResource.resource_id, kind).outerjoin(
        ActivityResource, ActivityResource.activity_id == ActivityRow.id).where(ActivityRow.owner_id == owner_id)
    if category:
        query = query.where(kind == category)
    if case_id:
        query = query.where(ActivityRow.case_id == case_id)
    if before:
        cursor = db.scalar(select(ActivityRow).where(ActivityRow.id == before, ActivityRow.owner_id == owner_id))
        if not cursor:
            raise HTTPException(422, 'El historial cambió. Actualiza la lista para continuar.')
        query = query.where(or_(ActivityRow.created_at < cursor.created_at,
                                and_(ActivityRow.created_at == cursor.created_at, ActivityRow.id < cursor.id)))
    query = query.order_by(ActivityRow.created_at.desc(), ActivityRow.id.desc())
    rows = db.execute(query.limit(limit) if limit else query).all()
    if not rows:
        return []
    matches = _legacy_matches(db, owner_id, rows)
    rows = [(event, resource_id or matches.get((event.case_id or '', ARTIFACT_KINDS.get(kind), event.created_at)), kind)
            for event, resource_id, kind in rows]
    ids = {value for event, resource_id, _ in rows for value in (event.case_id, resource_id) if value}
    # Never expose a target owned by another account, including stale/legacy references.
    resources = {identifier: (artifact_kind, linked_case, conversation_id)
                 for identifier, artifact_kind, linked_case, conversation_id in db.execute(
                     select(Artifact.id, Artifact.kind, Artifact.case_id, Artifact.data['conversation_id'].as_string())
                     .where(Artifact.owner_id == owner_id, Artifact.id.in_(ids)))}
    events = []
    for row, resource_id, category in rows:
        target = None
        live_case = resources.get(row.case_id, (None,))[0] == 'cases'
        resource = resources.get(resource_id)
        if category == 'profile':
            target = {'type': 'profile', 'id': owner_id}
        elif not row.action.endswith('.deleted'):
            if resource and resource[0] == ARTIFACT_KINDS.get(category) and resource[1] == (row.case_id or ''):
                if category in {'risk', 'chat'}:
                    target = {'type': 'conversation', 'id': resource[2] or resource_id}
                elif category == 'task':
                    target = {'type': 'tasks', 'id': row.case_id} if live_case else None
                else:
                    target = {'type': category, 'id': resource_id}
            elif live_case and not resource_id:
                target = {'type': 'tasks' if category == 'task' else 'case', 'id': row.case_id}
        item = {'id': row.id, 'action': row.action, 'created_at': row.created_at, 'case_id': row.case_id,
                'description': row.description, 'category': category, 'target': target}
        if row.action.endswith('.deleted') or (resource_id and not resource):
            item['unavailable'] = True
        events.append(item)
    return events
