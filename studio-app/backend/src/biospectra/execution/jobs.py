"""Simple single-user local job runner with cooperative cancellation.

Lifecycle: queued -> running -> succeeded | failed | cancelled.
Records (configuration, timestamps, structured logs, status, artifacts) are
persisted through the :class:`~biospectra.storage.runs.RunStore`.
"""

from __future__ import annotations

import threading
import time
import traceback
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from biospectra.core.errors import ConflictError, JobCancelled, NotFoundError, ValidationError
from biospectra.core.provenance import utc_now_iso
from biospectra.storage.runs import RunStore


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def terminal(self) -> bool:
        return self in (JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED)


TERMINAL_STATES = {JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED}


@dataclass(slots=True)
class JobContext:
    """Handle passed to job functions: progress, logs, cancellation."""

    manager: "JobManager"
    job_id: str
    _cancel: threading.Event

    def check_cancelled(self) -> None:
        """Safe-boundary cancellation checkpoint (call inside long loops)."""
        if self._cancel.is_set():
            raise JobCancelled(f"کار {self.job_id} لغو شد.")

    def progress(self, fraction: float, message: str = "") -> None:
        self.manager._update_progress(self.job_id, fraction, message)

    def log(self, level: str, message: str) -> None:
        self.manager._append_log(self.job_id, level, message)

    def add_artifact(self, name: str) -> None:
        """Register an artifact so it survives even if the job is cancelled."""
        self.manager._add_artifact(self.job_id, name)

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()


JobFunction = Callable[[JobContext], dict[str, Any] | None]


@dataclass(slots=True)
class _Job:
    record: dict[str, Any]
    cancel: threading.Event = field(default_factory=threading.Event)
    done: threading.Event = field(default_factory=threading.Event)
    version: int = 0


MAX_FINISHED_JOBS_IN_MEMORY = 200


class JobManager:
    """Thread-pooled local job manager with persisted run records."""

    def __init__(
        self,
        store: RunStore,
        *,
        max_workers: int = 4,
        max_finished_jobs: int = MAX_FINISHED_JOBS_IN_MEMORY,
    ) -> None:
        self.store = store
        self.max_workers = max_workers
        self.max_finished_jobs = max(1, int(max_finished_jobs))
        self._jobs: dict[str, _Job] = {}
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._exclusive: dict[str, str] = {}  # exclusive_key -> job_id
        self._threads: list[threading.Thread] = []
        self._reap_stale_records()

    # --- lifecycle --------------------------------------------------------
    def submit(
        self,
        kind: str,
        fn: JobFunction,
        *,
        metadata: dict[str, Any] | None = None,
        exclusive_key: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if exclusive_key:
                existing = self._exclusive.get(exclusive_key)
                if existing and not self._state(existing).terminal:
                    raise ConflictError(
                        f"کار فعالی با کلید '{exclusive_key}' از قبل وجود دارد: {existing}",
                        details={"job_id": existing},
                    )
            job_id = run_id or self._new_id(kind)
            if self.store.exists(job_id):
                raise ConflictError(f"Run id already exists: {job_id}")
            record = {
                "run_id": job_id,
                "kind": kind,
                "state": JobState.QUEUED.value,
                "created_at": utc_now_iso(),
                "started_at": None,
                "finished_at": None,
                "progress": 0.0,
                "message": "در صف انتظار",
                "logs": [],
                "error": None,
                "result": None,
                "artifacts": [],
                "metadata": dict(metadata or {}),
                "exclusive_key": exclusive_key,
            }
            job = _Job(record=record)
            self._jobs[job_id] = job
            if exclusive_key:
                self._exclusive[exclusive_key] = job_id
            self.store.save(record)
            thread = threading.Thread(
                target=self._run, args=(job, fn), name=f"biospectra-job-{job_id}", daemon=True
            )
            self._threads.append(thread)
            thread.start()
            return dict(record)

    def _run(self, job: _Job, fn: JobFunction) -> None:
        job_id = job.record["run_id"]
        with self._lock:
            if job.cancel.is_set():
                self._finalize(job, JobState.CANCELLED, message="لغو شد پیش از شروع")
                return
            job.record["state"] = JobState.RUNNING.value
            job.record["started_at"] = utc_now_iso()
            job.record["message"] = "در حال اجرا"
            self._append_log(job_id, "info", "شروع اجرا")
            self.store.save(job.record)
            self._notify(job)
        context = JobContext(manager=self, job_id=job_id, _cancel=job.cancel)
        try:
            result = fn(context)
        except JobCancelled as exc:
            self._append_log(job_id, "warning", str(exc))
            self._finalize(job, JobState.CANCELLED, message=str(exc))
        except Exception as exc:  # noqa: BLE001 - job boundary converts to failed state
            self._append_log(job_id, "error", f"{type(exc).__name__}: {exc}")
            self._append_log(job_id, "debug", traceback.format_exc())
            self._finalize(
                job, JobState.FAILED, message=str(exc) or type(exc).__name__, error=exc
            )
        else:
            with self._lock:
                if isinstance(result, dict) and "result" in result and "artifacts" in result:
                    # Uniform executor contract: {"result": ..., "artifacts": [...]}
                    job.record["result"] = result["result"]
                    job.record["artifacts"] = list(result.get("artifacts") or [])
                else:
                    job.record["result"] = result
                    if isinstance(result, dict) and "artifacts" in result:
                        job.record["artifacts"] = list(result.get("artifacts") or [])
            self._finalize(job, JobState.SUCCEEDED, message="انجام شد")
        finally:
            job.done.set()

    def _notify(self, job: _Job) -> None:
        """Increment version counter and wake all SSE subscribers (caller holds lock)."""
        job.version += 1
        self._cond.notify_all()

    def _prune_finished(self) -> None:
        """Bound in-memory finished jobs and threads (caller holds lock)."""
        self._threads = [thread for thread in self._threads if thread.is_alive()]
        finished = [
            (job_id, str(job.record.get("finished_at") or job.record.get("created_at") or ""))
            for job_id, job in self._jobs.items()
            if JobState(job.record["state"]).terminal
        ]
        if len(finished) <= self.max_finished_jobs:
            return
        finished.sort(key=lambda item: item[1])
        excess = len(finished) - self.max_finished_jobs
        for job_id, _ in finished[:excess]:
            self._jobs.pop(job_id, None)

    def _finalize(
        self,
        job: _Job,
        state: JobState,
        *,
        message: str,
        error: BaseException | None = None,
    ) -> None:
        with self._lock:
            job.record["state"] = state.value
            job.record["message"] = message
            job.record["finished_at"] = utc_now_iso()
            if state == JobState.SUCCEEDED:
                job.record["progress"] = 1.0
            if error is not None:
                job.record["error"] = {
                    "type": type(error).__name__,
                    "message": str(error),
                    "code": getattr(error, "code", "internal_error"),
                    "details": getattr(error, "details", {}),
                }
            exclusive_key = job.record.get("exclusive_key")
            if exclusive_key and self._exclusive.get(exclusive_key) == job.record["run_id"]:
                del self._exclusive[exclusive_key]
            self.store.save(job.record)
            self._notify(job)
            self._prune_finished()

    # --- observation ------------------------------------------------------
    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                return _deepcopy_record(job.record)
        # Fall back to persisted records (e.g. after restart).
        return self.store.load(job_id)

    def list(self, *, kind: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            records = [_deepcopy_record(job.record) for job in self._jobs.values()]
        known = {record["run_id"] for record in records}
        for summary in self.store.list():
            if summary["run_id"] not in known:
                try:
                    records.append(self.store.load(summary["run_id"]))
                except (NotFoundError, ValidationError):
                    continue
        if kind:
            records = [record for record in records if record.get("kind") == kind]
        records.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return records[:limit]

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                record = self.store.load(job_id)
                if JobState(record["state"]).terminal:
                    return record
                raise NotFoundError(f"Job not found: {job_id}")
            if JobState(job.record["state"]).terminal:
                return _deepcopy_record(job.record)
            job.cancel.set()
            if job.record["state"] == JobState.QUEUED.value:
                # Not started yet: the worker will finalize it as cancelled.
                job.record["message"] = "لغو درخواست شد"
                self.store.save(job.record)
                self._notify(job)
            else:
                job.record["message"] = "در حال لغو در نقطه امن بعدی…"
                self._append_log(job_id, "warning", "درخواست لغو ثبت شد")
            return _deepcopy_record(job.record)

    def is_active(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            return not JobState(job.record["state"]).terminal

    def evict(self, job_id: str) -> None:
        """Remove a terminal job from memory (raises ConflictError if active)."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            if not JobState(job.record["state"]).terminal:
                raise ConflictError(f"امکان حذف کار فعال وجود ندارد: {job_id}")
            self._jobs.pop(job_id, None)

    def sync_metadata(self, job_id: str, metadata: dict[str, Any]) -> None:
        """Keep in-memory job metadata aligned after PATCH /runs/{run_id}."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                job.record["metadata"] = dict(metadata)
                self._notify(job)

    def wait(self, job_id: str, timeout: float | None = None) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            return self.store.load(job_id)
        job.done.wait(timeout)
        return self.get(job_id)

    def subscribe(self, job_id: str, *, interval: float = 0.25) -> Iterator[dict[str, Any]]:
        """Yield job records until a terminal state (using condition wakeup)."""
        for event, payload in self.subscribe_events(job_id, heartbeat_seconds=interval):
            if event in ("update", "done") and payload is not None:
                yield payload

    def subscribe_events(
        self, job_id: str, *, heartbeat_seconds: float = 15.0
    ) -> Iterator[tuple[str, dict[str, Any] | None]]:
        """Yield ``(event, payload)`` pairs: ``update``, ``done`` or ``keepalive``."""
        last_version = -1
        while True:
            with self._cond:
                job = self._jobs.get(job_id)
                if job is None:
                    # Persisted/evicted job: emit final snapshot outside the lock.
                    break
                if job.version == last_version and not JobState(job.record["state"]).terminal:
                    notified = self._cond.wait(timeout=heartbeat_seconds)
                    if not notified and job.version == last_version:
                        yield ("keepalive", None)
                        continue
                if job.version != last_version or JobState(job.record["state"]).terminal:
                    last_version = job.version
                    payload = _deepcopy_record(job.record)
                    is_terminal = JobState(payload["state"]).terminal
                    yield ("done" if is_terminal else "update", payload)
                    if is_terminal:
                        return
        # Fallback for jobs persisted before restart or pruned from memory.
        record = self.store.load(job_id)
        event = "done" if JobState(record["state"]).terminal else "update"
        yield (event, record)

    # --- internal updates -------------------------------------------------
    def _update_progress(self, job_id: str, fraction: float, message: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or JobState(job.record["state"]).terminal:
                return
            job.record["progress"] = max(0.0, min(1.0, float(fraction)))
            if message:
                job.record["message"] = message
            self.store.save(job.record)
            self._notify(job)

    def _append_log(self, job_id: str, level: str, message: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.record["logs"].append({"ts": utc_now_iso(), "level": level, "message": message})
            if len(job.record["logs"]) > 2000:
                del job.record["logs"][:500]
            self.store.save(job.record)
            self._notify(job)

    def _add_artifact(self, job_id: str, name: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            if name not in job.record["artifacts"]:
                job.record["artifacts"].append(name)
            self.store.save(job.record)
            self._notify(job)

    def _state(self, job_id: str) -> JobState:
        job = self._jobs.get(job_id)
        if job is None:
            return JobState(self.store.load(job_id)["state"])
        return JobState(job.record["state"])

    @staticmethod
    def _new_id(kind: str) -> str:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        return f"{kind}-{stamp}-{uuid.uuid4().hex[:8]}"

    def _reap_stale_records(self) -> None:
        """Mark records interrupted by a previous process exit as failed."""
        for summary in self.store.list():
            if summary["state"] in {JobState.QUEUED.value, JobState.RUNNING.value}:
                try:
                    record = self.store.load(summary["run_id"])
                except (NotFoundError, ValidationError):
                    continue
                record["state"] = JobState.FAILED.value
                record["message"] = "پروسه قبلی پیش از پایان کار بسته شد"
                record["finished_at"] = utc_now_iso()
                record["error"] = {
                    "type": "ProcessRestart",
                    "message": "run interrupted by process restart",
                    "code": "interrupted",
                    "details": {},
                }
                record.setdefault("logs", []).append(
                    {"ts": utc_now_iso(), "level": "warning", "message": "رکورد ناتمام بازیابی شد"}
                )
                self.store.save(record)


def _deepcopy_record(record: dict[str, Any]) -> dict[str, Any]:
    import copy

    return copy.deepcopy(record)
