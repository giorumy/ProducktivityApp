from datetime import datetime, timedelta, timezone

from pets import level_for_points, mood_for


def signup(client, username):
    res = client.post("/api/auth/signup", json={
        "username": username,
        "email": f"{username}@example.com",
        "password": "duckpond123",
    })
    assert res.status_code == 201
    return res.get_json()


def auth(user):
    return {"Authorization": f"Bearer {user['token']}"}


def adopt(client, user, name="Quackers", color="yellow", **extra):
    return client.post("/api/pets", json={"name": name, "color": color, **extra}, headers=auth(user))


def test_pet_routes_require_login(client):
    assert client.get("/api/pets/me").status_code == 401
    assert client.post("/api/pets", json={"name": "Quackers"}).status_code == 401
    assert client.patch("/api/pets/me", json={"name": "Quackers"}).status_code == 401


def test_no_pet_until_adopted(client):
    gio = signup(client, "giovana")
    assert client.get("/api/pets/me", headers=auth(gio)).get_json() == {"pet": None}


def test_adopt_saves_pet_with_string_owner_id(client):
    gio = signup(client, "giovana")
    res = adopt(client, gio, name="  Quackers  ", color="pink")
    assert res.status_code == 201
    pet = res.get_json()
    assert (pet["name"], pet["color"], pet["level"], pet["mood"]) == ("Quackers", "pink", 1, "happy")

    saved = client.application.config["DB"].pets.find_one({})
    assert saved["owner_id"] == gio["user"]["id"]
    assert isinstance(saved["owner_id"], str)
    assert saved["type"] == "duck"
    assert client.get("/api/pets/me", headers=auth(gio)).get_json()["pet"]["name"] == "Quackers"


def test_only_one_duck_per_user(client):
    gio = signup(client, "giovana")
    assert adopt(client, gio).status_code == 201
    assert adopt(client, gio, name="Second").status_code == 409
    assert client.application.config["DB"].pets.count_documents({}) == 1


def test_adopt_validates_name_and_color(client):
    gio = signup(client, "giovana")
    assert adopt(client, gio, name="   ").status_code == 400
    assert adopt(client, gio, name="x" * 21).status_code == 400
    assert adopt(client, gio, color="neon").status_code == 400
    assert adopt(client, gio, points=-5).status_code == 400
    assert adopt(client, gio, points=True).status_code == 400


def test_level_grows_with_points():
    assert [level_for_points(p) for p in (0, 24, 25, 99, 100, 225)] == [1, 1, 2, 2, 3, 4]


def test_points_raise_level_but_never_lower_it(client):
    gio = signup(client, "giovana")
    adopt(client, gio)

    res = client.patch("/api/pets/me", json={"points": 120}, headers=auth(gio))
    pet = res.get_json()
    assert (pet["points"], pet["level"], pet["level_start"], pet["next_level_at"]) == (120, 3, 100, 225)

    # Unchecking tasks lowers the owner's points, but not the duck's
    pet = client.patch("/api/pets/me", json={"points": 10}, headers=auth(gio)).get_json()
    assert (pet["points"], pet["level"]) == (120, 3)


def test_rename_and_recolor(client):
    gio = signup(client, "giovana")
    adopt(client, gio)
    res = client.patch("/api/pets/me", json={"name": "Waddles", "color": "blue"}, headers=auth(gio))
    assert res.status_code == 200
    assert (res.get_json()["name"], res.get_json()["color"]) == ("Waddles", "blue")
    assert client.patch("/api/pets/me", json={"color": "neon"}, headers=auth(gio)).status_code == 400
    assert client.patch("/api/pets/me", json={}, headers=auth(gio)).status_code == 400


def test_patch_without_a_pet_is_404(client):
    gio = signup(client, "giovana")
    assert client.patch("/api/pets/me", json={"name": "Quackers"}, headers=auth(gio)).status_code == 404


def test_mood_fades_when_owner_stays_away():
    now = datetime.now(timezone.utc)
    assert mood_for(now - timedelta(hours=2), now) == "happy"
    assert mood_for(now - timedelta(days=2), now) == "content"
    assert mood_for(now - timedelta(days=5), now) == "sleepy"
    assert mood_for(now - timedelta(days=9), now) == "sad"


def test_opening_the_dashboard_refreshes_a_stale_mood(client):
    gio = signup(client, "giovana")
    adopt(client, gio)
    db = client.application.config["DB"]
    db.pets.update_one({}, {"$set": {"last_points_at": datetime.now(timezone.utc) - timedelta(days=9)}})

    assert client.get("/api/pets/me", headers=auth(gio)).get_json()["pet"]["mood"] == "sad"
    assert db.pets.find_one({})["mood"] == "sad"


def test_friend_sees_level_mood_and_color_on_profile(client):
    gio = signup(client, "giovana")
    omar = signup(client, "omar")
    adopt(client, gio, name="Quackers", color="mint", points=100)

    req = client.post("/api/friends/requests", json={"username": "omar"}, headers=auth(gio)).get_json()
    client.post(f"/api/friends/requests/{req['id']}/accept", headers=auth(omar))

    profile = client.get(f"/api/friends/{gio['user']['id']}", headers=auth(omar)).get_json()
    pet = profile["pets"][0]
    assert (pet["name"], pet["level"], pet["mood"], pet["color"]) == ("Quackers", 3, "happy", "mint")
