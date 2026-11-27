# Device API

# Netpulse_project

A small FastAPI modular monolith with in-memory device storage.

## Run

Install dependencies and start the development server:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000/api/devices`; interactive
documentation is at `http://127.0.0.1:8000/docs`.

Run the tests with:

```bash
pytest
```
