"""Run the app locally from the project folder: py scripts/serve.py [port]."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.getenv("PORT", "8420"))
    uvicorn.run("app.api.main:create_app", factory=True, host=os.getenv("HOST", "127.0.0.1"), port=port)
