"""Standalone background worker daemon polling queued MOSAIC runs."""

from __future__ import annotations

import signal
import time

from sqlalchemy import select

from mosaic_core.config import get_settings
from mosaic_core.domain.models import RunStatus
from mosaic_core.ingestion.storage import LocalObjectStorage
from mosaic_core.observability.telemetry import get_logger
from mosaic_core.orchestration.queue import dequeue_run_id
from mosaic_core.persistence.db import create_db_engine, init_db
from mosaic_core.persistence.models import RunRow
from services.worker.processor import process_run, reconcile_stale_runs

logger = get_logger("mosaic.worker.main", service="worker")


def main() -> None:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    session_factory = init_db(engine, settings)
    storage = LocalObjectStorage(settings.local_storage_dir)

    running = True

    def _stop(signum: int, frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    logger.info("MOSAIC worker started", extra={"event_type": "worker.started"})
    last_reconcile = 0.0

    while running:
        now = time.monotonic()
        if now - last_reconcile >= 60.0:
            reconciled = reconcile_stale_runs(
                session_factory=session_factory,
                stale_after_seconds=settings.max_run_seconds + 30,
            )
            if reconciled:
                logger.warning(f"Reconciled {len(reconciled)} stale run(s)")
            last_reconcile = now

        next_run_id = dequeue_run_id(settings.redis_url, timeout_seconds=1)
        if not next_run_id:
            with session_factory() as db:
                row = db.scalars(
                    select(RunRow)
                    .where(RunRow.status == RunStatus.QUEUED.value)
                    .order_by(RunRow.created_at.asc())
                    .limit(1)
                ).first()
                if row is not None:
                    next_run_id = row.id

        if next_run_id:
            try:
                process_run(
                    run_id=next_run_id,
                    session_factory=session_factory,
                    storage=storage,
                    settings=settings,
                )
            except Exception as exc:
                logger.error(f"Worker error processing run {next_run_id}: {exc}")
        else:
            time.sleep(0.5)


if __name__ == "__main__":
    main()
