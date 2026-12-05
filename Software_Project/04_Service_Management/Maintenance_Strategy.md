# Maintenance strategy

| When | Owner | Work and retained evidence |
|---|---|---|
| Every working day | Receiving operator, with Diego during transition | Check frontend, API, database connectivity, provider errors and the last successful off-host backup. Log failures without document content. |
| Before each release or model change | Emiliano and Diego | Run backend and frontend tests, compare the three synthetic photos, reopen history and verify a private citation. Record model, revision and outcome. |
| Monthly and after an official change | David and the appointed legal reviewer | Check authority links and catalog summaries, record review date and approval, and suspend any disputed entry. |
| Monthly | Operator and David | Patch in staging, time a restore and send the sponsor the SLA and spend report. Compare support hours and AI volume to forecast. |

Use individual access, store credentials outside Git, rotate on transfer or suspected exposure and remove access that is no longer needed. The receiving operator must agree on the protected incident channel before taking personal data. [Incident targets](SLA.md) · [Release checklist](Deployment_Strategy.md)
