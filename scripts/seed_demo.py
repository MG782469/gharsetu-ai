"""Create the Ramesh and Sunita demo cases in the configured store (Supabase if DATABASE_URL is set)."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.demo_seed import seed  # noqa: E402
from app.service import CaseService  # noqa: E402
from app.storage.files import LocalFileStore  # noqa: E402
from app.storage.repo import make_repo  # noqa: E402

if __name__ == "__main__":
    s = Settings.from_env()
    svc = CaseService(make_repo(s), LocalFileStore("uploads", s.PHONE_SALT), datetime.now, salt=s.PHONE_SALT)
    print("seeded", seed(svc), "into", s.storage_backend)
