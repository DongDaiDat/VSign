# VSign AI inference service

The service exposes a small, stable HTTP contract for landmark-based recognition.
It deliberately does not ship a trained model. Put a compatible checkpoint at
`MODEL_PATH` (or set the environment variable) before enabling inference.

## Run locally

From the repository root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --app-dir apps/ai-service --reload --port 8000
```

The health endpoint is available at `http://localhost:8000/health` and the API
documentation at `http://localhost:8000/docs`.
