# Closure traceability matrix

The first column uses the [current pilot requirements](Updated_SRS.md). Historical identifiers below refer to the [audited SRS](Audited_SRS.docx). The [full historical Must matrix](../../docs/trazabilidad-must.md) retains its earlier prototype status. Use this review for the delivered scope.

| Pilot / audited reference | Evidence to inspect or repeat | Closure status |
|---|---|---|
| P1, P6 / FR-03, FR-04, FR-15, FR-20 | [Catalog and sources](../../backend/app/catalog.py), [guides and manual](../../frontend/public/manual/Manual-de-usuario-Better-Call-Saul.pdf) | Three guides available. Current authority requirements still need ongoing human review. |
| P2 / FR-01, FR-16, NFR-08 | [API tests](../../backend/tests/test_api.py), [example history checks](../../backend/tests/test_example_documents.py) | Account-scoped case and review history verified. Password recovery remains open under FR-01. |
| P3 / FR-06 in part, new pilot photo comparison | [Example tests](../../backend/tests/test_example_documents.py), [real photo checks](../../Documentation/VERIFICACION-IMPLEMENTACION.md) | Match, name/CURP discrepancy and expiry work on the fixtures. Automatic scanned-PDF OCR remains open. |
| P4 / FR-05, FR-15, AI-02 | [Document workflow](../../backend/tests/test_documents_workflow.py), [vector tests](../../backend/tests/test_vector_search.py) | Text files and private cited retrieval verified. Statute-wide retrieval is outside this release. |
| P5 / FR-16 plus new pilot corrections and tasks | [Case-task and correction tests](../../backend/tests/test_case_tasks_and_corrections.py) | Revisions, originals, dependent results and task state covered. |
| NFR-02 to NFR-04 / hosted pilot | [Proposed SLA](../04_Service_Management/SLA.md) | Formal load and availability evidence pending. |
| FR-02, NFR-06, NFR-07, NFR-09 / production security | [Security and release actions](../04_Service_Management/Deployment_Strategy.md) | Production admin MFA, at-rest controls and file isolation need sign-off. |
| FR-07 to FR-09 and FR-11 to FR-14 / event services | [A2 charter](../01_Project_Management/Project_Charter.md), [audit](SRS_Audit.md) | Deferred with the scope change. Photo mismatch alerts do not implement contract analysis. |
