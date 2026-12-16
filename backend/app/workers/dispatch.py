"""Poll the durable PostgreSQL queue and recover abandoned worker leases."""

import logging
import time
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.app.db.session import SessionLocal
from backend.app.models.execution import ExecutionJob, JobStatus
from backend.app.services.executions import now, recover
from backend.app.workers.celery_app import TASK_NAME, app, queue_for

logger = logging.getLogger(__name__)


def dispatch_once():
    with SessionLocal.begin() as db:
        abandoned = db.scalars(
            select(ExecutionJob)
            .where(
                ExecutionJob.status == JobStatus.RUNNING,
                ExecutionJob.lease_until < now(),
            )
            .limit(50)
            .with_for_update(skip_locked=True)
        )
        for job in abandoned:
            recover(db, job, "WORKER_LEASE_EXPIRED")
        jobs = list(
            db.scalars(
                select(ExecutionJob)
                .where(
                    ExecutionJob.status == JobStatus.QUEUED,
                    ExecutionJob.dispatch_after <= now(),
                )
                .order_by(ExecutionJob.dispatch_after)
                .limit(20)
                .with_for_update(skip_locked=True)
            )
        )
        for job in jobs:
            job.dispatch_after = now() + timedelta(seconds=30)
        messages = [(str(job.id), job.attempts, queue_for(job.runner)) for job in jobs]
    for job_id, attempts, queue in messages:
        try:
            app.send_task(TASK_NAME, args=[job_id, attempts], queue=queue, retry=False)
        except Exception:
            logger.warning("Broker unavailable; pending deliveries will be dispatched again")
            break


def main():
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            dispatch_once()
        except SQLAlchemyError:
            logger.warning("Execution database unavailable; dispatcher will retry")
        time.sleep(2)


if __name__ == "__main__":
    main()
