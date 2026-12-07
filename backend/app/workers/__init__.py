"""Background work for ORBIT.

ORBIT uses a deliberately simple worker model (see docs/architecture.md §
"Modular monolith, not microservices"): a single scheduler process runs
idempotent jobs on a fixed cadence. It talks to the same database and storage
as the API, so there is no cross-service protocol to keep in sync. Jobs are
leased through the `job_runs` table so two workers never double-run a job.

Run with:  python -m app.workers.scheduler
"""
