import os
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url


@pytest.fixture
def pg(monkeypatch, request):
    url = os.environ.get("VULNTRACE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set VULNTRACE_TEST_DATABASE_URL to run the real PostgreSQL acceptance test")
    schema = "vt_test_" + uuid4().hex
    base = create_engine(url)
    with base.begin() as con:
        con.exec_driver_sql(f"CREATE SCHEMA {schema}")
    target = make_url(url).update_query_dict({"options": f"-csearch_path={schema}"})
    monkeypatch.setenv("VULNTRACE_DATABASE_URL", target.render_as_string(hide_password=False))
    db = create_engine(target)
    try:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", getattr(request, "param", "head")],
                       check=True)
        yield db
    finally:
        db.dispose()
        with base.begin() as con:
            con.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        base.dispose()
