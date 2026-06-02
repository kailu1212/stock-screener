from backend.models import Watchlist, Stock

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_get_watchlist_empty(client):
    response = client.get("/watchlist/")
    assert response.status_code == 200
    assert response.json() == []

def test_add_and_remove_watchlist(client, db_session):
    response = client.post("/watchlist/", json={"symbol": "2330", "note": "測試"})
    assert response.status_code == 200
    assert response.json()["symbol"] == "2330"

    response = client.get("/watchlist/")
    assert len(response.json()) == 1

    response = client.delete("/watchlist/2330")
    assert response.status_code == 200

    response = client.get("/watchlist/")
    assert response.json() == []

def test_add_duplicate_watchlist_returns_409(client, db_session):
    db_session.add(Watchlist(symbol="2330"))
    db_session.commit()

    response = client.post("/watchlist/", json={"symbol": "2330"})
    assert response.status_code == 409

def test_sync_status_empty(client):
    response = client.get("/sync/status")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
