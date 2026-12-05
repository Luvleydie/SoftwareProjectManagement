# Architecture at handover

The current pilot runs a React and TypeScript interface, a FastAPI server and a MySQL-compatible XAMPP database on one workstation. The browser calls the application API. Only the server calls Gemini or the optional OpenAI adapter. The database stores private originals, review history and embedding records with their owner's case.

| Decision | Reason and consequence |
|---|---|
| Keep XAMPP MySQL for the classroom installation. | The receiving team can start the same local stack. The earlier PostgreSQL/pgvector design and optional pipeline remain a separate migration decision. |
| Use hosted inference and embeddings. | This avoids loading a local model. External quota, latency and consent now affect the user journey. |
| Index selected document passages in the private workspace. | The answer can point back to its evidence. A correction invalidates dependent results. |
| Restrict the procedure catalog. | Three workflows can be checked against known examples. Extending the catalog needs a named reviewer. |

[Original A5 architecture and design](Design_Baseline_A5.docx) · [Current runtime](../../README.md) · [UML](UML_Diagrams.md) · [Database](Database_Design.md) · [AI design](AI_Integration_Design.md)
