# Handover to the receiving team

David Moreno Arroyo is the transition contact and keeps the decision record. Diego Alonso Lopez Paez covers startup and data recovery. Emiliano Najera Cervantes covers AI evaluation. The sponsor should name the incoming operator and a qualified content reviewer before a public pilot.

| Receive | Where to find it | Verify on receipt |
|---|---|---|
| Code, startup instructions, schema and configuration template | [Repository entry point](../../README.md) and [deployment steps](../04_Service_Management/Deployment_Strategy.md) | From a clean checkout, run the frontend, API and database. Confirm private access through individual invitations. |
| Checklists, synthetic samples and user instructions | [User manual](../../frontend/public/manual/Manual-de-usuario-Better-Call-Saul.pdf) and [sample tests](../../backend/tests/test_example_documents.py) | Compare all three outcomes, reopen their histories and retrieve a known private citation. |
| Requirements and design history | [Requirements matrix](../02_Requirements/Requirements_Traceability_Matrix.md) and [architecture](../03_Architecture_Design/Architecture_Document.md) | Explain how the delivered MySQL/Gemini pilot differs from the A5 target. |
| Budget, proposed SLA and operating procedures | [Cost workbook](../01_Project_Management/Cost_Projection.xlsx), [SLA](../04_Service_Management/SLA.md) and [recovery](../04_Service_Management/Backup_and_Recovery_Strategy.md) | Confirm funding, private alert channel, support roster and evidence from a timed restore. |

**First incoming decisions.** Keep MySQL for the academic reproduction. Decide on a hosted database and migration only after measuring load and a restore. Assign a privacy and content reviewer, close the priority risks, then agree on a pilot start date. Track broader event-contract requirements as a separate scope decision.

**Known limitations.** Image quality affects the fields read. The pilot uses photos for image-only PDFs, a small catalog and a synchronous cloud dependency. Production admin MFA, account recovery, malware isolation, retention enforcement and operational evidence remain open. The team did not supply measured development hours, a funded budget or a signed acceptance.

[Stakeholder acceptance](Stakeholder_Acceptance.md) · [Open risks](../01_Project_Management/Risk_Register.md)
