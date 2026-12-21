import os

os.environ.update(
    {
        "APP_ENV": "test",
        "SESSION_SECRET": "test-only-secret-for-auth-tests-1234567890",
        "DATABASE_URL": "sqlite://",
        "DEV_ALLOWED_EMAILS": "allowed@gmail.com",
        "MICROSOFT_CLIENT_ID": "",
        "MICROSOFT_CLIENT_SECRET": "",
        "MICROSOFT_TENANT_ID": "",
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_CLIENT_SECRET": "",
        "EMAIL_DELIVERY_MODE": "disabled",
        "MODEL_CREDENTIAL_BINDINGS": "{}",
        "PLAYGROUND_ENABLED": "false",
        "RESEND_API_KEY": "",
        "RESEND_TEST_RECIPIENT": "",
    }
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from agentops.database import get_db
from agentops.main import app
from agentops.models import Base


@pytest.fixture
def factory():
    url = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    if url != "sqlite://" and not url.endswith("/agentops_test"):
        raise ValueError("Tests require a dedicated agentops_test database")
    engine = create_engine(
        url,
        **(
            {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
            if url == "sqlite://"
            else {}
        ),
    )
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    yield factory
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(factory):
    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app, base_url="http://localhost:3000", follow_redirects=False) as client:
        yield client
    app.dependency_overrides.clear()
