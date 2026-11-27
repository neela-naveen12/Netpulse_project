# Netpulse_project

A small FastAPI modular monolith with in-memory device storage.

## Run

Install dependencies and start the development server:

```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` in `.env`.
`DATABASE_URL` may be set to a complete `mysql+pymysql` connection URL.
`app.db.session` provides the SQLAlchemy engine, declarative base, session
factory, and FastAPI `get_db` dependency. Set `DEVICE_REPOSITORY=mysql` to use
the SQLAlchemy-backed repository for API requests. The default,
`DEVICE_REPOSITORY=memory`, keeps the in-memory implementation available for
isolated tests.

The API is available at `http://127.0.0.1:8000/api/devices`; interactive
documentation is at `http://127.0.0.1:8000/docs`.

## Database migrations

The SQLAlchemy models and initial Alembic migration create the MySQL `devices`
and `alerts` tables. Copy `.env.example` to `.env`, configure the database
settings, and create the configured MySQL database before applying migrations:

```bash
cp .env.example .env
# Set DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD in .env.
python -m alembic upgrade head
```

Verify the applied revision and available migration history:

```bash
python -m alembic current
python -m alembic heads
python -m alembic history
```

`current` should report the same revision shown by `heads` after upgrade.

### Demonstrate a second migration

The second migration adds an optional `location` column to `devices`. The ORM
model change is represented by
[`241afbc76c19_add_optional_device_location.py`](./migrations/versions/241afbc76c19_add_optional_device_location.py).
It was generated with Alembic autogenerate while the database was at
`0001_initial` and the model included `location`:

```bash
python -m alembic revision --autogenerate -m "add optional device location"
```

That command is shown to demonstrate revision generation; do not run it again
for this already-committed migration. Once the revision file exists, apply and
verify it:

```bash
python -m alembic upgrade head
python -m alembic current
```

To verify a reversible migration, downgrade one revision and upgrade again:

```bash
python -m alembic downgrade -1
python -m alembic current
python -m alembic upgrade head
python -m alembic current
```

For the second migration here, after `downgrade -1`, `current` should show
`0001_initial`; after reapplying, it should show `241afbc76c19`. Run the
`revision --autogenerate` command once for each new schema change, after
updating the ORM model and against a database at the previous migration head.

## Device API

All device endpoints use the `/api/devices` base path:

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/devices` | Register a device |
| `GET` | `/api/devices` | Read/list all devices |
| `GET` | `/api/devices/{device_id}` | Read one device by ID |
| `PATCH` | `/api/devices/{device_id}` | Update a device's status |
| `DELETE` | `/api/devices/{device_id}` | Delete a device |

For example, read all registered devices:

```bash
curl http://127.0.0.1:8000/api/devices
```

Read one device by its `device_id`:

```bash
curl http://127.0.0.1:8000/api/devices/00000000-0000-0000-0000-000000000000
```

Replace the example ID with the `device_id` returned when registering a
device. Device data is held in memory and resets when the application restarts.

Run the tests with:

```bash
pytest
```
1. Demonstrate a second Alembic migration (such as adding an optional location column to devices) and show how to generate, apply, and downgrade/upgrade cleanly with alembic revision --autogenerate, alembic upgrade head, and alembic downgrade -1.
2. Add tests covering DeviceService behavior against an isolated test database or repository fixture as well as verifying that duplicate IDs raise DeviceAlreadyExistsError and offline transitions record a single alert.
