"""Copy all account and catalogue data into MySQL, leaving SQLite untouched.

Duplicate rows are skipped only when their complete content matches. Conflicts
abort the transaction. Sessions are intentionally omitted: users sign in again.
Older databases may lack the newer optional tables. Unknown tables/columns are
rejected instead of silently losing data. Stop the app while migrating.
"""
import argparse
import sys
from pathlib import Path

from sqlalchemy import MetaData, Table, create_engine, func, inspect, select
from sqlalchemy.engine import Engine, URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.database import engine  # noqa: E402
from app.main import Artifact, Base, DraftVersion, UserRow  # noqa: E402
from app.models import LegalSource, SourceVersion  # noqa: E402
from app.records import ActivityRow, ActivityResource, DocumentFile, ProfileRow, DocumentReviewRow, ProcedureReviewRow  # noqa: E402
from app.pipeline_models import IngestedDocument  # noqa: E402
from app.practice_profiles import HistorySeed  # noqa: E402
from app.vector_models import VectorDocument  # noqa: E402


# Parent tables precede their children. Composite and non-id keys are supported.
MODELS = (UserRow, Artifact, ProfileRow, DocumentFile, ActivityRow, ActivityResource, DocumentReviewRow,
          DraftVersion, LegalSource, SourceVersion, IngestedDocument, VectorDocument, HistorySeed, ProcedureReviewRow)


def _copy_data(sqlite: Engine, target: Engine) -> dict[str, int]:
    """Transactional copy, separated from production engine validation for tests."""
    source_metadata = MetaData()
    table_names = set(inspect(sqlite).get_table_names())
    expected = {model.__tablename__ for model in MODELS}
    if not {'users', 'artifacts'}.issubset(table_names):
        raise ValueError('El origen debe contener las tablas users y artifacts.')
    unknown = table_names - expected - {'sessions'}
    if unknown:
        raise ValueError('El origen contiene tablas desconocidas; revisa el esquema antes de migrar.')

    tables = []
    for model in MODELS:
        if model.__tablename__ not in table_names:
            continue  # Optional tables did not exist in the legacy application.
        table = Table(model.__tablename__, source_metadata, autoload_with=sqlite)
        target_columns = model.__table__.columns
        if set(table.columns.keys()) - set(target_columns.keys()):
            raise ValueError(f'Columnas desconocidas en {table.name}; no se copió ningún dato.')
        missing = [column.name for column in target_columns
                   if column.name not in table.columns and
                   (column.primary_key or (not column.nullable and column.default is None
                                           and column.server_default is None))]
        if missing:
            raise ValueError(f'Esquema incompleto en {table.name}; no se copió ningún dato.')
        tables.append((table, model))

    Base.metadata.create_all(target)
    counts = {f'{model.__tablename__}_{action}': 0
              for model in MODELS for action in ('copied', 'skipped')}
    counts['sessions_omitted'] = 0
    with sqlite.connect() as original, original.begin(), Session(target) as destination, destination.begin():
        if 'sessions' in table_names:
            sessions = Table('sessions', source_metadata, autoload_with=sqlite)
            counts['sessions_omitted'] = original.scalar(select(func.count()).select_from(sessions))
        for table, model in tables:
            for row in original.execute(select(table)).mappings():
                values = dict(row)
                # Reflected SQLite JSON is decoded; BLOBs remain exact bytes.
                identity = tuple(values[column.name] for column in model.__table__.primary_key)
                existing = destination.get(model, identity)
                if existing is not None:
                    if any(getattr(existing, key) != value for key, value in values.items()):
                        raise ValueError(f'Conflicto en {table.name}: se canceló la copia sin reemplazar datos.')
                    counts[f'{table.name}_skipped'] += 1
                    continue
                if model is UserRow and destination.scalar(select(UserRow.id).where(UserRow.email == values['email'])):
                    raise ValueError('Conflicto de correo en users: se canceló la copia sin reemplazar datos.')
                public_index = model is VectorDocument and values.get('origin') == 'official' and values.get('owner_id') == ''
                if 'owner_id' in values and not public_index and not destination.get(UserRow, values['owner_id']):
                    raise ValueError(f'Registro sin propietario en {table.name}: se canceló la copia.')
                if model is SourceVersion and not destination.get(LegalSource, values['source_id']):
                    raise ValueError('Versión sin fuente jurídica: se canceló la copia.')
                destination.add(model(**values))
                destination.flush()
                counts[f'{table.name}_copied'] += 1
    return counts


def migrate(source: Path) -> dict[str, int]:
    if not source.is_file():
        raise ValueError('No existe la base SQLite de origen.')
    if engine.dialect.name not in {'mysql', 'mariadb'}:
        raise ValueError('La base de destino debe ser MySQL/MariaDB.')
    # URI mode=ro prevents both creating and changing the original SQLite file.
    sqlite = create_engine(URL.create('sqlite', database=f'file:{source.resolve().as_posix()}',
                                     query={'mode': 'ro', 'uri': 'true'}))
    try:
        return _copy_data(sqlite, engine)
    finally:
        sqlite.dispose()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=BACKEND / 'juridia.db')
    args = parser.parse_args()
    try:
        print(migrate(args.source))
        print('SQLite conservado. Las sesiones anteriores requieren iniciar sesión de nuevo.')
    except ValueError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except SQLAlchemyError:
        print('Falló la migración. No se confirmó la copia; revisa la conexión y el esquema de las bases.', file=sys.stderr)
        sys.exit(1)
