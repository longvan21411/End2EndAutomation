"""Aggregate metrics from all workers of a single, non-preloaded master."""

import os
import shutil
import tempfile


def on_starting(server):
    # Set before workers import the app. Never remove an operator-managed directory.
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        server.metrics_dir = tempfile.mkdtemp(prefix="bmf-metrics-")
        os.environ["PROMETHEUS_MULTIPROC_DIR"] = server.metrics_dir


def child_exit(server, worker):
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)


def on_exit(server):
    if hasattr(server, "metrics_dir"):
        shutil.rmtree(server.metrics_dir, ignore_errors=True)


# Flask logs normalized route templates. Keep raw URLs and query strings out of access logs.
access_log_format = '%(t)s "%(m)s" %(s)s %(L)s'
timeout = 180
