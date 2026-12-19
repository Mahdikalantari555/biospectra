# Capability: Local Execution Management

## Requirement: Job lifecycle
The system SHALL expose queued, running, succeeded, failed, and cancelled states.
### Scenario: Observe progress
- WHEN a job is active
- THEN the UI receives progress and structured status updates.

## Requirement: Safe cancellation
The system SHALL support cooperative cancellation at safe boundaries.
### Scenario: Cancel raster run
- WHEN a user cancels
- THEN stop safely, preserve completed artifacts, and mark the run cancelled.

## Requirement: Persistent run records
The system SHALL persist configuration, timestamps, logs, status, and artifact references.
