# Changelog

## [0.2.0] - 2026-11-27

- Added a FastAPI device API with registration, listing, lookup, status updates,
  and deletion.
- Added Pydantic request/response models with device type and IPv4 validation.
- Organized the application into route, service, repository, and event modules.
- Added in-memory device and alert repositories that return copies of stored
  models and reset on process restart.
- Added service errors for duplicate and missing devices, plus an offline
  transition hook for online-to-offline status changes.
- Added pytest coverage for API validation, repository copying, duplicate and
  missing device handling, and offline transition behavior.
- Documented local setup and startup, and added ignore rules for virtual
  environments, generated files, caches, and local `.env` configuration.

This release uses in-memory storage. MySQL persistence and Alembic migrations
are not included.
