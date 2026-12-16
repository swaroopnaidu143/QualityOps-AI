"""Private Redis transport. PostgreSQL is the source of truth."""

import os

from celery import Celery

from backend.app.core.config import get_settings

GENERAL_QUEUE = "qualityops.stage4.general"
BROWSER_QUEUE = "qualityops.stage4.browser"
TASK_NAME = "qualityops.executions.run"

app = Celery("qualityops", broker=get_settings().redis_url, include=["backend.app.workers.tasks"])
app.conf.update(
    broker_transport_options={
        "global_keyprefix": "qualityops:stage4:",
        "visibility_timeout": 1800,
        "socket_connect_timeout": 3,
        "socket_timeout": 4,
    },
    task_default_queue=GENERAL_QUEUE,
    task_create_missing_queues=True,
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    worker_send_task_events=False,
    worker_hijack_root_logger=False,
)
WORKER_QUEUE = os.getenv("QUALITYOPS_WORKER_QUEUE", GENERAL_QUEUE)


def queue_for(runner):
    return BROWSER_QUEUE if runner == "BROWSER" else GENERAL_QUEUE
