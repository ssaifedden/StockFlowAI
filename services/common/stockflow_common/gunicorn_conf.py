"""Gunicorn settings for Prometheus multiprocess mode.

Used by every HTTP service: ``gunicorn --config python:stockflow_common.gunicorn_conf ...``
(workers, threads and timeout stay on the command line).

``PROMETHEUS_MULTIPROC_DIR`` is set here, before any worker imports
``prometheus_client``, so only the gunicorn processes use metric files.
``manage.py`` commands (tests, consumers, outbox workers) keep in-memory metrics
and never write into the live directory.
"""
import os
import shutil

MULTIPROC_DIR = os.environ.setdefault("PROMETHEUS_MULTIPROC_DIR", "/tmp/stockflow-prometheus")


def on_starting(server):
    # Start every container with an empty directory: files left by a previous
    # run would otherwise be added to the new counters.
    shutil.rmtree(MULTIPROC_DIR, ignore_errors=True)
    os.makedirs(MULTIPROC_DIR, exist_ok=True)


def child_exit(server, worker):
    # Imported here, not at the top: prometheus_client must be first imported
    # after PROMETHEUS_MULTIPROC_DIR is set.
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)
