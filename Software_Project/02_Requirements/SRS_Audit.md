# Requirements audit and reconciliation

The pre-audit specification combined multiple functions and left several quality criteria hard to verify. The audited baseline split identity from administrative roles, and split contract analysis into clause identification, extraction and risk detection. It added measurable performance, evidence and access criteria. The internal A4 decision approved planning and academic development.

| Audit finding | Change in the audited SRS | Result checked at handover |
|---|---|---|
| A broad upload statement included OCR. | FR-05 covers document management and FR-06 separately addresses scanned text. | PDF, DOCX and TXT import works. A scanned PDF without text needs photos of its pages. |
| An AI answer could sound plausible without evidence. | FR-15 and AI-02 require traceable evidence. | A synthetic question returned a citation to the chosen private file. Comprehensive legal-corpus coverage remains open. |
| “Fast” and “available” needed test conditions. | NFR-02 to NFR-04 introduced latency and availability targets. | Individual smoke timings exist. Formal percentile and monthly availability tests remain pending. |
| Access control mixed login, roles and recovery. | FR-01, FR-02 and NFR-06 give these controls separate tests. | Account separation is tested. Production admin MFA and account recovery remain open. |

IDs changed across revisions. In the original SRS, FR-04 covers uploads. In the audited SRS the same topic is FR-05. The closure matrix uses **audited** IDs and labels pilot additions separately.

[Original SRS](Original_SRS.docx) · [Audited requirements](Audited_SRS.docx) · [A4 audit findings, §§5–7](Audit_Baseline_A4.docx) · [Closure matrix](Requirements_Traceability_Matrix.md)
