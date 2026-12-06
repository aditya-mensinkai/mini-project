"""Uvicorn entry point: `uvicorn api.main:app --port 8000` from the repo root."""

from api.app import create_app

app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.main:app", host="127.0.0.1", port=8000, reload=False)