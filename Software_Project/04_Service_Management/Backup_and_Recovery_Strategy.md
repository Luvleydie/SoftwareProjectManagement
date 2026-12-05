# Backup and recovery

**Proposal for a hosted pilot.** Diego owns the first drill and hands the procedure to the receiving operator. Target recovery point is 24 hours and recovery time is four elapsed hours after disaster declaration.

1. Schedule an encrypted database backup every night, including private originals, history, case data and vector records. Keep an off-host copy in separately restricted storage. Keep credentials in the designated secret store. Retain 30 daily copies subject to sponsor approval.
2. Check job completion, age and integrity each day. Alert the operator when a copy fails verification or is older than 24 hours. Record the last good backup time and the time the operator declared the incident.
3. Restore into a new isolated database. Keep access closed until the operator reconciles deletion requests since the backup, restores access controls and checks account isolation.
4. Use synthetic records to sign in, open a case and its reviews, retrieve a known citation and verify that deleted data stays inaccessible. Reindex affected records if necessary. Document the recovered point, restore duration and test outcomes.
5. Switch only after the operator approves the checks. Run the drill monthly and after major schema changes. Keep failures open with an owner. A timed recovery result was unavailable at academic handover.
