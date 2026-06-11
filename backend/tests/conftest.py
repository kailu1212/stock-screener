# backend/tests/conftest.py
import os
import tempfile
os.environ["TESTING"] = "1"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.database import Base, get_db
from backend.main import app
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def test_engine():
    # tempfile：跑完自動清掉，不會在 cwd 留下鬼 DB
    fd, path = tempfile.mkstemp(suffix=".db", prefix="test_stock_screener_")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    try:
        os.unlink(path)
    except OSError:
        pass

@pytest.fixture
def db_session(test_engine):
    # 用 connection-level transaction 包住整個測試，
    # 確保 sync_analyst_ratings() 內的 db.commit() 也能在測試結束後被 rollback，
    # 讓每個測試完全隔離，不污染後續測試的 DB 狀態。
    connection = test_engine.connect()
    transaction = connection.begin()
    Session = sessionmaker(bind=connection)
    session = Session()
    yield session
    session.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
