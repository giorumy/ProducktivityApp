from seed import remove_seed_data, seed


def test_seed_adds_over_100_items_with_both_user_types(client):
    db = client.application.config["DB"]
    counts = seed(db)

    assert counts["total"] >= 100
    roles = {u["role"] for u in db.users.find({"seed": True})}
    assert roles == {"member", "project_leader"}
    assert db.friendships.count_documents({"status": "accepted"}) > 0
    assert db.friendships.count_documents({"status": "pending"}) > 0


def test_dummy_user_can_log_in_and_see_friends(client):
    seed(client.application.config["DB"])
    res = client.post("/api/auth/login", json={"email": "maya_lin@example.com", "password": "duckpond123"})
    assert res.status_code == 200
    token = res.get_json()["token"]
    assert client.get("/api/friends", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_seed_never_touches_real_users(client):
    db = client.application.config["DB"]
    client.post("/api/auth/signup", json={"username": "real_user", "email": "real@example.com", "password": "duckpond123"})

    seed(db)
    seed(db)  # running twice replaces the dummy data instead of doubling it
    assert db.users.count_documents({"seed": True}) == 40
    remove_seed_data(db)

    assert db.users.count_documents({}) == 1
    assert db.users.find_one({"username": "real_user"}) is not None
