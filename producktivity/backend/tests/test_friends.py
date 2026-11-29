def signup(client, username, role="member"):
    res = client.post("/api/auth/signup", json={
        "username": username,
        "email": f"{username}@example.com",
        "password": "duckpond123",
        "role": role,
    })
    assert res.status_code == 201
    return res.get_json()


def auth(user):
    return {"Authorization": f"Bearer {user['token']}"}


def send(client, sender, username):
    return client.post("/api/friends/requests", json={"username": username}, headers=auth(sender))


def make_friends(client, a, b):
    req = send(client, a, b["user"]["username"]).get_json()
    res = client.post(f"/api/friends/requests/{req['id']}/accept", headers=auth(b))
    assert res.status_code == 200


def test_friend_routes_require_login(client):
    assert client.get("/api/friends").status_code == 401
    assert client.get("/api/users/search?q=om").status_code == 401


def test_search_finds_users_and_shows_status(client):
    omar = signup(client, "omar")
    signup(client, "omari")
    signup(client, "daniel")

    res = client.get("/api/users/search?q=OM", headers=auth(omar))
    assert res.status_code == 200
    results = res.get_json()
    assert [u["username"] for u in results] == ["omari"]  # never yourself
    assert results[0]["status"] == "none"


def test_search_needs_two_characters(client):
    omar = signup(client, "omar")
    assert client.get("/api/users/search?q=o", headers=auth(omar)).status_code == 400


def test_send_and_accept_request(client):
    omar = signup(client, "omar")
    gio = signup(client, "giovana")

    res = send(client, omar, "Giovana")
    assert res.status_code == 201
    request_id = res.get_json()["id"]

    assert client.get("/api/friends/requests", headers=auth(omar)).get_json()["outgoing"][0]["user"]["username"] == "giovana"
    incoming = client.get("/api/friends/requests", headers=auth(gio)).get_json()["incoming"]
    assert incoming[0]["user"]["username"] == "omar"

    # Only the person who received it can accept
    assert client.post(f"/api/friends/requests/{request_id}/accept", headers=auth(omar)).status_code == 404
    assert client.post(f"/api/friends/requests/{request_id}/accept", headers=auth(gio)).status_code == 200

    assert [f["username"] for f in client.get("/api/friends", headers=auth(omar)).get_json()] == ["giovana"]
    assert [f["username"] for f in client.get("/api/friends", headers=auth(gio)).get_json()] == ["omar"]
    status = client.get("/api/users/search?q=gi", headers=auth(omar)).get_json()[0]["status"]
    assert status == "friends"


def test_duplicate_and_invalid_requests_are_blocked(client):
    omar = signup(client, "omar")
    signup(client, "giovana")

    assert send(client, omar, "omar").status_code == 400
    assert send(client, omar, "nobody_here").status_code == 404
    assert send(client, omar, "giovana").status_code == 201
    assert send(client, omar, "giovana").status_code == 409


def test_request_back_is_blocked_while_one_is_pending(client):
    omar = signup(client, "omar")
    gio = signup(client, "giovana")
    send(client, omar, "giovana")

    res = send(client, gio, "omar")
    assert res.status_code == 409
    assert "Accept it" in res.get_json()["error"]


def test_decline_and_cancel(client):
    omar = signup(client, "omar")
    gio = signup(client, "giovana")
    signup(client, "marina")

    first = send(client, omar, "giovana").get_json()
    assert client.post(f"/api/friends/requests/{first['id']}/decline", headers=auth(gio)).status_code == 200
    assert client.get("/api/friends", headers=auth(omar)).get_json() == []

    second = send(client, omar, "marina").get_json()
    assert client.delete(f"/api/friends/requests/{second['id']}", headers=auth(omar)).status_code == 200
    assert client.get("/api/friends/requests", headers=auth(omar)).get_json()["outgoing"] == []


def test_remove_friend(client):
    omar = signup(client, "omar")
    gio = signup(client, "giovana")
    make_friends(client, omar, gio)

    assert client.delete(f"/api/friends/{gio['user']['id']}", headers=auth(omar)).status_code == 200
    assert client.get("/api/friends", headers=auth(gio)).get_json() == []


def test_friend_profile_shows_projects_and_pets(client):
    omar = signup(client, "omar")
    gio = signup(client, "giovana", role="project_leader")
    make_friends(client, omar, gio)

    project = client.post("/api/projects", json={
        "title": "Launch",
        "description": "",
        "start_date": "2026-11-01",
        "due_date": "2026-12-01",
    }, headers=auth(gio)).get_json()
    client.post(f"/api/projects/{project['id']}/tasks", json={"title": "Write tests"}, headers=auth(gio))
    client.application.config["DB"].pets.insert_one({"owner_id": gio["user"]["id"], "name": "Quackers", "type": "duck"})

    res = client.get(f"/api/friends/{gio['user']['id']}", headers=auth(omar))
    assert res.status_code == 200
    profile = res.get_json()
    assert profile["username"] == "giovana"
    assert profile["projects"][0]["title"] == "Launch"
    assert profile["projects"][0]["tasks_total"] == 1
    assert profile["pets"][0]["name"] == "Quackers"


def test_profile_is_only_for_friends(client):
    omar = signup(client, "omar")
    stranger = signup(client, "stranger")
    assert client.get(f"/api/friends/{stranger['user']['id']}", headers=auth(omar)).status_code == 404
