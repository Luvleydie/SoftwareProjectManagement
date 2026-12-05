# Proposed service level agreement

**Service owner** Team Bautista until the receiving operator accepts ownership. **Customer** the academic pilot sponsor. **Status** proposed for a funded hosted pilot. Measurement begins after a successful load test, a timed recovery drill and agreement on support coverage. The classroom workstation supplies functional evidence only.

## What the service covers

The core service lets participants sign in, view the three procedure guides, and save and reopen private case records. AI-assisted photo reading and cited chat require a configured external provider. Official decisions and filing remain with the competent authority. The operator owns deployment, access, monitoring, provider configuration and incident updates. The sponsor supplies a service desk, funding, a qualified content reviewer and authorized pilot users. Users supply legible documents and check discrepancies before acting.

| Indicator | Proposed target | How to measure |
|---|---|---|
| Monthly core availability | At least 99% | Check the frontend, API health and database every minute. Core is available when all three respond. Count failed or missing eligible minutes as unavailable. Availability = available eligible minutes ÷ all eligible minutes. |
| Ordinary non-AI response time | At least 95% within 3 s | Measure server request duration for successful ordinary reads and writes, excluding file-transfer time. Report failed requests alongside latency. |
| Ordinary AI chat response | At least 90% within 15 s | Time from an accepted ordinary chat request to its first visible answer. The current interface returns a complete answer. Include timeouts and failed requests as misses. Report photos and indexing separately. |
| Recovery point objective (RPO) | At most 24 h of data loss | Check the age of the latest restorable copy at the interruption. |
| Recovery time objective (RTO) | Within 4 elapsed hours of disaster declaration | Time until a restored case, history and citation pass validation. Record detection-to-declaration separately. |

Availability excludes announced maintenance only, limited to 120 minutes per month with at least 48 hours' notice. Count overruns and emergency changes as downtime. A provider outage counts against AI performance and is reported independently whenever the core remains usable. Individual device or last-mile connection failures are outside server-side measurements.

## Support and incident handling

Report ordinary issues through the project issue tracker with a timestamp and a reproducible example using synthetic data. Report suspected disclosure directly to the team's designated private institutional channel. Confirm the address and coverage with the sponsor before service starts. The support window is Monday to Friday, 09:00–17:00 Durango time. Queue after-hours reports for the next staffed window. There is no funded overnight duty in this forecast.

| Priority and example | Acknowledge | Restore or provide a workaround | Resolve or agree a corrective plan with the sponsor |
|---|---|---|---|
| P1. Core unavailable or suspected data exposure | 1 support hour | 4 support hours, with isolation immediately upon triage for suspected exposure | 2 support days |
| P2. AI unavailable or a workflow unusable for several users | 4 support hours | 1 support day | 3 support days |
| P3. Minor display or guidance defect with a workaround | 1 support day | 3 support days | 5 support days |

Incident response clocks run during the support window. The RTO starts when the operator declares a disaster and uses elapsed time even if restoration crosses the end of the shift. For a security incident, restoration requires authorization to resume. An agreed corrective plan remains open until the permanent fix passes verification.

## Operating commitments and evidence

The operator patches monthly, tests changes with the three synthetic examples, takes a pre-change backup and retains a rollback version. For emergencies, log the reason and notify the sponsor as soon as the incident is triaged. Encrypt the nightly off-host database backup, restrict access and retain 30 daily copies subject to the approved retention policy. Check jobs daily and run an isolated restore every month.

A monthly report gives eligible minutes and downtime, request counts, latency, failed AI calls, incidents and time to acknowledge/resolve, and backup/restore results. Suppress document contents and identifiers in telemetry. Track the age of the oldest unresolved P1 or P2 and assign a corrective action for every missed target.

A5 proposed 99% availability, the 3 s and 15 s thresholds, RPO 24 h and RTO 4 h. Validate on the proposed single-host pilot with 20 concurrent users, 1,000 documents, a 5-minute warm-up and a 20-minute measured period. The eight paid active support hours per month assume an existing institutional desk. Continuous on-call coverage or multi-region guarantees require a new budget. [A5 design](../03_Architecture_Design/Design_Baseline_A5.docx) · [Budget](../01_Project_Management/Cost_Projection.xlsx) · [Recovery steps](Backup_and_Recovery_Strategy.md)
