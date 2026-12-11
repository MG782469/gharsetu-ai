import os
import uuid

import pytest

from tests.test_storage import run_contract

URL = os.getenv("TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_pg_contract():
    from app.storage.pg_repo import PgRepository
    repo = PgRepository(URL, schema=f"t_{uuid.uuid4().hex[:8]}")
    try:
        run_contract(repo)
    finally:
        repo.drop_schema()
