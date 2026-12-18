"""Local job lifecycle: queued/running/succeeded/failed/cancelled."""

from biospectra.execution.jobs import JobManager, JobState

__all__ = ["JobManager", "JobState"]
