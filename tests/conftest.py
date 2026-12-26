import pytest
from fastapi.testclient import TestClient

from twiggy.app import create_app
from twiggy.seed import seed


@pytest.fixture
def app(tmp_path):
    app = create_app(str(tmp_path / "test.sqlite3"),simulator=False)
    seed(app.state.db)
    return app


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


@pytest.fixture
def headers(client):
    token = client.post("/api/eval/token",json={"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}).json()["token"]
    return {"Authorization":f"Bearer {token}"}


def choose_dish(app, condition="d.veg_type='veg'", city="Bengaluru"):
    with app.state.db.connect() as conn:
        row = conn.execute(f"SELECT d.* FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE r.city=? AND r.is_open=1 AND {condition} ORDER BY d.price_paise,d.id LIMIT 1",(city,)).fetchone()
    assert row is not None
    return row
