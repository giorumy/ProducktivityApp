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


def test_every_dummy_user_has_a_duck_that_is_removed_with_them(client):
    db = client.application.config["DB"]
    client.post("/api/auth/signup", json={"username": "real_user", "email": "real@example.com", "password": "duckpond123"})
    real_id = str(db.users.find_one({"username": "real_user"})["_id"])
    db.pets.insert_one({"owner_id": real_id, "type": "duck", "name": "Mine", "color": "yellow", "points": 0,
                        "level": 1, "mood": "happy"})

    seed(db)
    assert db.pets.count_documents({"seed": True}) == 40
    pet = db.pets.find_one({"seed": True})
    assert isinstance(pet["owner_id"], str) and pet["level"] >= 1

    remove_seed_data(db)
    assert db.pets.count_documents({}) == 1
    assert db.pets.find_one({"owner_id": real_id}) is not None
