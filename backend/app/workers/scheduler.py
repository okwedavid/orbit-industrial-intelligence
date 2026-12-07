"""ORBIT background scheduler.

A single process that periodically runs maintenance jobs against the same
database as the API. Each job is idempotent and records a `job_runs` row so
operators can see what ran and when.

Jobs
  anomaly_scan   — re-scan machines with recent telemetry for anomalies
  doc_reindex    — rebuild the retrieval IDF table after document changes
  retention      — prune expired refresh sessions and stale job records

This is intentionally not Celery: the workload is small and periodic, and a
plain loop is easier to operate, debug and ship. If throughput later demands
a queue, `run_once()` is the seam to swap without touching job bodies.

Usage:
    python -m app.workers.scheduler              # run forever, 5-minute tick
    python -m app.workers.scheduler --once       # run every job once and exit
    python -m app.workers.scheduler --tick 60    # custom cadence in seconds
"""
from __future__ import annotations

import argparse
import time
import traceback
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import delete, select, text

from app.core.config import settings
from app.db.models import JobRun, RefreshToken
from app.db.session import SessionLocal

log = structlog.get_logger()

JOBS: list[tuple[str, int]] = [
    # (job name, minimum seconds between runs)
    ("anomaly_scan", 15 * 60),
    ("doc_reindex", 6 * 60 * 60),
    ("retention", 24 * 60 * 60),
]


# ------------------------------------------------------------------ helpers
def _due(db, name: str, every: int) -> bool:
    last = db.scalar(
        select(JobRun).where(JobRun.job == name, JobRun.status == "ok").order_by(JobRun.started_at.desc()).limit(1)
    )
    if last is None:
        return True
    return datetime.now(UTC) - last.started_at >= timedelta(seconds=every)


def _record(db, name: str, started: datetime, status: str, detail: str | None, error: str | None = None) -> None:
    db.add(
        JobRun(
            job=name,
            started_at=started,
            finished_at=datetime.now(UTC),
            status=status,
            detail=detail,
            error=error,
        )
    )
    db.commit()


# ------------------------------------------------------------------ jobs
def job_anomaly_scan() -> str:
    """Re-run anomaly detection for assets whose telemetry moved recently."""
    from app.services import telemetry as telemetry_service

    db = SessionLocal()
    try:
        since = datetime.now(UTC) - timedelta(days=2)
        rows = db.execute(
            text(
                """
                SELECT DISTINCT sr.asset_id
                FROM sensor_readings sr
                WHERE sr.ts >= :since
                """
            ),
            {"since": since},
        ).all()
        scanned = 0
        for (asset_id,) in rows:
            try:
                telemetry_service.run_anomaly_detection(db, asset_id, hours=24 * 14)
                scanned += 1
            except Exception as exc:  # one asset must not stop the sweep
                log.warning("anomaly_scan.asset_failed", asset_id=str(asset_id), error=str(exc))
        return f"scanned {scanned}/{len(rows)} assets with recent telemetry"
    finally:
        db.close()


def job_doc_reindex() -> str:
    """Rebuild the IDF table used by the retrieval embedder."""
    from app.ml.embeddings import rebuild_idf

    db = SessionLocal()
    try:
        n = rebuild_idf(db)
        return f"idf terms: {n}"
    finally:
        db.close()


def job_retention() -> str:
    """Delete expired/revoked refresh sessions and old job records."""
    db = SessionLocal()
    try:
        now = datetime.now(UTC)
        expired = db.execute(
            delete(RefreshToken).where(
                (RefreshToken.expires_at < now) | (RefreshToken.revoked_at.is_not(None))
            )
        ).rowcount
        old_jobs = db.execute(delete(JobRun).where(JobRun.started_at < now - timedelta(days=30))).rowcount
        db.commit()
        return f"removed {expired} refresh sessions, {old_jobs} job records"
    finally:
        db.close()


JOB_FUNCS = {
    "anomaly_scan": job_anomaly_scan,
    "doc_reindex": job_doc_reindex,
    "retention": job_retention,
}


# ------------------------------------------------------------------ loop
def run_once(force: bool = False) -> int:
    """Run every due job once. Returns the number of jobs executed."""
    db = SessionLocal()
    executed = 0
    try:
        for name, every in JOBS:
            if not force and not _due(db, name, every):
                continue
            started = datetime.now(UTC)
            try:
                detail = JOB_FUNCS[name]()
                _record(db, name, started, "ok", detail)
                log.info("job.ok", job=name, detail=detail)
            except Exception as exc:
                err = f"{type(exc).__name__}: {exc}"
                _record(db, name, started, "error", None, err)
                log.error("job.error", job=name, error=err, trace=traceback.format_exc(limit=3))
            executed += 1
    finally:
        db.close()
    return executed


def main() -> int:
    ap = argparse.ArgumentParser(description="ORBIT background scheduler")
    ap.add_argument("--once", action="store_true", help="run all jobs once and exit")
    ap.add_argument("--tick", type=int, default=300, help="seconds between scheduler ticks")
    args = ap.parse_args()

    log.info("scheduler.start", environment=settings.environment, tick=args.tick)
    if args.once:
        n = run_once(force=True)
        log.info("scheduler.one_shot_done", jobs=n)
        return 0
    while True:
        try:
            run_once()
        except KeyboardInterrupt:
            log.info("scheduler.stopped")
            return 0
        except Exception as exc:  # never die on a transient database blip
            log.error("scheduler.tick_failed", error=str(exc))
        time.sleep(args.tick)


if __name__ == "__main__":
    raise SystemExit(main())
