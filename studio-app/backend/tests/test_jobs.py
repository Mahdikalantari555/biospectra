"""Job lifecycle, cooperative cancellation, persistence and exclusivity."""

import threading
import time

import pytest

from biospectra.core.errors import ConflictError, JobCancelled, NotFoundError
from biospectra.execution.jobs import JobManager, JobState
from biospectra.storage.runs import RunStore


@pytest.fixture()
def store(tmp_path) -> RunStore:
    return RunStore(tmp_path / "runs")


def test_successful_job_reaches_succeeded_with_logs(store: RunStore) -> None:
    manager = JobManager(store)

    def work(ctx):
        ctx.progress(0.5, "نیمه")
        ctx.log("info", "hello")
        return {"answer": 42, "artifacts": ["out.json"]}

    record = manager.submit("test", work, run_id="job-ok")
    done = manager.wait(record["run_id"], timeout=10)
    assert done["state"] == JobState.SUCCEEDED.value
    assert done["progress"] == 1.0
    assert done["result"]["answer"] == 42
    assert done["artifacts"] == ["out.json"]
    assert any(entry["message"] == "hello" for entry in done["logs"])
    assert done["finished_at"]
    # persisted
    assert store.load("job-ok")["state"] == JobState.SUCCEEDED.value


def test_failing_job_records_error(store: RunStore) -> None:
    manager = JobManager(store)

    def work(ctx):
        raise ValueError("boom")

    record = manager.submit("test", work, run_id="job-fail")
    done = manager.wait(record["run_id"], timeout=10)
    assert done["state"] == JobState.FAILED.value
    assert done["error"]["type"] == "ValueError"
    assert "boom" in done["error"]["message"]
    assert any(entry["level"] == "error" for entry in done["logs"])


def test_cancellation_at_safe_boundary(store: RunStore) -> None:
    manager = JobManager(store)
    started = threading.Event()

    def work(ctx):
        started.set()
        for _ in range(500):
            ctx.check_cancelled()
            time.sleep(0.01)
        return {"finished": True}

    record = manager.submit("test", work, run_id="job-cancel")
    assert started.wait(5)
    manager.cancel(record["run_id"])
    done = manager.wait(record["run_id"], timeout=10)
    assert done["state"] == JobState.CANCELLED.value
    assert done["result"] is None
    # completed artifacts registered before cancellation survive
    assert store.load("job-cancel")["state"] == JobState.CANCELLED.value


def test_artifacts_registered_before_cancel_are_preserved(store: RunStore) -> None:
    manager = JobManager(store)
    started = threading.Event()

    def work(ctx):
        ctx.add_artifact("partial.tif")
        started.set()
        for _ in range(500):
            ctx.check_cancelled()
            time.sleep(0.01)

    record = manager.submit("test", work, run_id="job-artifacts")
    assert started.wait(5)
    manager.cancel(record["run_id"])
    done = manager.wait(record["run_id"], timeout=10)
    assert done["state"] == JobState.CANCELLED.value
    assert "partial.tif" in done["artifacts"]


def test_exclusive_key_rejects_duplicate_active_runs(store: RunStore) -> None:
    manager = JobManager(store)
    release = threading.Event()
    started = threading.Event()

    def work(ctx):
        started.set()
        release.wait(5)

    manager.submit("test", work, exclusive_key="k", run_id="job-k1")
    assert started.wait(5)
    with pytest.raises(ConflictError):
        manager.submit("test", work, exclusive_key="k", run_id="job-k2")
    release.set()
    manager.wait("job-k1", timeout=10)
    # after completion the key frees up
    record = manager.submit("test", work, exclusive_key="k", run_id="job-k3")
    release.set()
    assert manager.wait(record["run_id"], timeout=10)["state"] == JobState.SUCCEEDED.value


def test_cancel_unknown_job_raises(store: RunStore) -> None:
    manager = JobManager(store)
    with pytest.raises(NotFoundError):
        manager.cancel("missing-job")


def test_restart_marks_interrupted_records_as_failed(tmp_path) -> None:
    store = RunStore(tmp_path / "runs")
    store.save(
        {
            "run_id": "stale-1",
            "kind": "raster",
            "state": "running",
            "created_at": "2026-01-01T00:00:00+00:00",
            "logs": [],
        }
    )
    manager = JobManager(store)
    record = manager.get("stale-1")
    assert record["state"] == JobState.FAILED.value
    assert record["error"]["code"] == "interrupted"


def test_subscribe_yields_records_until_terminal(store: RunStore) -> None:
    manager = JobManager(store)

    def work(ctx):
        ctx.progress(0.3, "mid")
        return {}

    manager.submit("test", work, run_id="job-stream")
    payloads = list(manager.subscribe("job-stream", interval=0.02))
    assert payloads
    assert payloads[-1]["state"] == JobState.SUCCEEDED.value
