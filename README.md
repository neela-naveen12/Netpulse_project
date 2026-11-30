# Netpulse_project

A small FastAPI modular monolith with in-memory, MySQL, and MongoDB device
repositories.

## Run

Install dependencies and start the development server from `backend/`:

```bash
cd backend
./.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env
./.venv/bin/uvicorn app.main:app --reload
```

Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` in `.env`.
`DATABASE_URL` may be set to a complete `mysql+pymysql` connection URL.
Set `MONGODB_URI`, `MONGODB_DB_NAME`, `DEVICES_COLLECTION`, and
`ALERTS_COLLECTION` for MongoDB. Defaults are `mongodb://localhost:27017`,
`netpulse_db`, `devices`, and `alerts`. When `DEVICE_REPOSITORY=mongo`,
application startup creates the configured collections and indexes before
serving requests; startup fails if MongoDB cannot be reached or the indexes
cannot be created. Memory and MySQL modes do not require a MongoDB connection.
Device documents may include `location`; reads of older documents without that
field default it to `null`.
`app.db.session` provides the SQLAlchemy engine, declarative base, session
factory, and FastAPI `get_db` dependency. Set `DEVICE_REPOSITORY=mysql` to use
the SQLAlchemy-backed repository, or `DEVICE_REPOSITORY=mongo` to use the
MongoDB-backed repository. The default, `DEVICE_REPOSITORY=memory`, keeps the
in-memory implementation available for isolated tests. Set the value in `.env`
before starting the API.

For a local MongoDB installation, start the server with the repository's
`data_base/` folder as its data path:

```bash
mongod --dbpath ../data_base --bind_ip 127.0.0.1 --port 27017
```

In another terminal, set `DEVICE_REPOSITORY=mongo` in `backend/.env` and start
the API from `backend/`. The `data_base/` folder is for MongoDB runtime files;
it is not source code and its contents are ignored by Git. Alternatively, set
`MONGODB_URI` to a reachable Atlas or Docker MongoDB instance. From the
repository root, a Docker instance can use the same persistent data folder:

```bash
docker run --name netpulse-mongo -d -p 27017:27017 \
  -v "$PWD/data_base:/data/db" mongo:7
```

The API is available at `http://127.0.0.1:8000/api/devices`; interactive
documentation is at `http://127.0.0.1:8000/docs`.

### Verify MongoDB collections and indexes

After the API has started, load the `.env` values into the shell and inspect
the configured database and collections with `mongosh`:

```bash
set -a
. ./.env
set +a
mongosh "$MONGODB_URI" --quiet --eval '
const database = db.getSiblingDB(process.env.MONGODB_DB_NAME);
const deviceName = process.env.DEVICES_COLLECTION;
const alertName = process.env.ALERTS_COLLECTION;
const collections = database.getCollectionNames();
const deviceIndexes = database.getCollection(deviceName).getIndexes();
const alertIndexes = database.getCollection(alertName).getIndexes();
const result = {
	database: database.getName(),
	devicesCollectionExists: collections.includes(deviceName),
	alertsCollectionExists: collections.includes(alertName),
	uniqueDeviceIdIndex: deviceIndexes.some(index =>
		index.name === "device_id_1" &&
		index.unique === true &&
		index.key.device_id === 1
	),
	alertDeviceIdIndex: alertIndexes.some(index =>
		index.name === "ix_alerts_device_id" && index.key.device_id === 1
	),
	alertTimestampIndex: alertIndexes.some(index =>
		index.name === "ix_alerts_timestamp" && index.key.timestamp === 1
	)
};
printjson(result);
if (Object.values(result).some(value => value !== true && value !== database.getName())) quit(1);
'
```

## Database migrations

The SQLAlchemy models and initial Alembic migration create the MySQL `devices`
and `alerts` tables. Copy `.env.example` to `.env`, configure the database
settings, and create the configured MySQL database before applying migrations:

```bash
cp -n .env.example .env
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
| `PATCH` | `/api/devices/{device_id}/status` | Update a device's status |
| `DELETE` | `/api/devices/{device_id}` | Delete a device |
| `GET` | `/api/alerts` | List offline-transition alerts |

For example, read all registered devices:

```bash
curl http://127.0.0.1:8000/api/devices
```

Read one device by its `device_id`:

```bash
curl http://127.0.0.1:8000/api/devices/00000000-0000-0000-0000-000000000000
```

Replace the example ID with the `device_id` returned when registering a
device. The documented API includes request examples and the applicable 404 and
409 responses. The previous `PATCH /api/devices/{device_id}` path remains
available for compatibility but is hidden from the OpenAPI schema.

With `DEVICE_REPOSITORY=mongo`, device and alert documents persist in the
configured MongoDB collections across API restarts. The unique `device_id`
index prevents duplicate device records; the alerts collection is indexed by
device ID and timestamp. The in-memory repository remains the default for
isolated development and tests.

### Architecture responsibilities

- **Routes** (`app/routes/`) expose the HTTP contract and map domain errors to
  HTTP responses.
- **DeviceService** (`app/services/`) owns registration and status-transition
  behavior; only an online-to-offline transition creates an alert.
- **Repositories** (`app/repositories/`) implement storage operations for
  in-memory, MySQL, and MongoDB backends.
- **Events** (`app/events.py`) publish device lifecycle events and create
  offline alerts through the repository.
- **MongoDB helpers** (`app/db/`) serialize documents, manage the Mongo client,
  and idempotently create the unique device ID and alert query indexes.

Run the tests from `backend/` with:

```bash
./.venv/bin/python -m pytest -q
```
1. Demonstrate a second Alembic migration (such as adding an optional location column to devices) and show how to generate, apply, and downgrade/upgrade cleanly with alembic revision --autogenerate, alembic upgrade head, and alembic downgrade -1.
2. Add tests covering DeviceService behavior against an isolated test database or repository fixture as well as verifying that duplicate IDs raise DeviceAlreadyExistsError and offline transitions record a single alert.
