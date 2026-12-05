# Data design

Accounts own sessions and workspace artifacts. A case groups documents, reviews, tasks, drafts and consultations. The private retrieval layer associates stored chunks and vectors with the owner, document and source revision. After a correction, reindex the new text before relying on its citations.

| Current implementation | Design reference |
|---|---|
| [Workspace models and ownership](../../backend/app/models.py) | [Case relationships](../../docs/diagramas/D09b-expedientes.png) |
| [Vector tables](../../backend/app/vector_models.py) and [database connection](../../backend/app/database.py) | [A5 logical data model](../../docs/diagramas/D09-modelo-datos.png) |
| [MySQL verification](../../backend/scripts/check_mysql.py) | [Optional PostgreSQL schema](../../db/schema.postgresql.sql) |

Provision the dedicated MySQL user with private credentials on the receiving system. Back up the database including originals and vector records. After a restore, test account isolation and a known citation before reopening the service.
