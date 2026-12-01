PHOTO = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8U"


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


def make_friends(client, a, b):
    req = client.post(
        "/api/friends/requests", json={"username": b["user"]["username"]}, headers=auth(a)
    ).get_json()
    res = client.post(f"/api/friends/requests/{req['id']}/accept", headers=auth(b))
    assert res.status_code == 200


def test_profile_routes_require_login(client):
    assert client.get("/api/profile").status_code == 401
    assert client.patch("/api/profile", json={"bio": "hi"}).status_code == 401
    assert client.patch("/api/account", json={"username": "new_name"}).status_code == 401
    assert client.post("/api/account/password", json={}).status_code == 401


def test_new_profile_has_defaults_and_stats(client):
    daniel = signup(client, "daniel")
    res = client.get("/api/profile", headers=auth(daniel))
    assert res.status_code == 200
    profile = res.get_json()
    assert profile["username"] == "daniel"
    assert profile["email"] == "daniel@example.com"
    assert profile["display_name"] == ""
    assert profile["bio"] == ""
    assert profile["photo"] is None
    assert profile["avatar_color"] == "#1f5e63"
    assert profile["created_at"] is not None
    assert profile["stats"] == {"tasks_completed": 0, "friends": 0, "projects": 0}


def test_stats_count_completed_tasks_and_friends(client):
    daniel = signup(client, "daniel")
    omar = signup(client, "omar")
    make_friends(client, daniel, omar)

    # Personal tasks are saved with an owner_id (from the tasks-per-user change)
    tasks = client.application.config["DB"].tasks
    tasks.insert_one({"title": "Finish profile page", "completed": True, "owner_id": daniel["user"]["id"]})
    tasks.insert_one({"title": "Not done yet", "completed": False, "owner_id": daniel["user"]["id"]})
    tasks.insert_one({"title": "Someone else's task", "completed": True, "owner_id": omar["user"]["id"]})

    stats = client.get("/api/profile", headers=auth(daniel)).get_json()["stats"]
    assert stats["tasks_completed"] == 1
    assert stats["friends"] == 1


def test_update_profile_fields(client):
    daniel = signup(client, "daniel")
    res = client.patch("/api/profile", json={
        "display_name": "  Daniel   Perez ",
        "bio": "Building Producktivity with Group 4.",
        "avatar_color": "#f2a33a",
        "photo": PHOTO,
    }, headers=auth(daniel))
    assert res.status_code == 200
    profile = res.get_json()
    assert profile["display_name"] == "Daniel Perez"
    assert profile["bio"] == "Building Producktivity with Group 4."
    assert profile["avatar_color"] == "#f2a33a"
    assert profile["photo"] == PHOTO

    # The changes are saved, and the photo can be removed again
    assert client.get("/api/profile", headers=auth(daniel)).get_json()["bio"] == "Building Producktivity with Group 4."
    removed = client.patch("/api/profile", json={"photo": None}, headers=auth(daniel)).get_json()
    assert removed["photo"] is None


def test_profile_limits(client):
    daniel = signup(client, "daniel")
    headers = auth(daniel)

    assert client.patch("/api/profile", json={"bio": "x" * 160}, headers=headers).status_code == 200
    res = client.patch("/api/profile", json={"bio": "x" * 161}, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "bio"

    assert client.patch("/api/profile", json={"display_name": "x" * 40}, headers=headers).status_code == 200
    res = client.patch("/api/profile", json={"display_name": "x" * 41}, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "display_name"

    res = client.patch("/api/profile", json={"avatar_color": "#000000"}, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "avatar_color"

    res = client.patch("/api/profile", json={"photo": "data:text/html;base64,PHNjcmlwdD4="}, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "photo"

    big = "data:image/png;base64," + "A" * 300_000
    res = client.patch("/api/profile", json={"photo": big}, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "photo"

    assert client.patch("/api/profile", json={}, headers=headers).status_code == 400


def test_change_username_and_email(client):
    daniel = signup(client, "daniel")
    res = client.patch("/api/account", json={
        "username": "daniel_p",
        "email": "Daniel@UFL.edu",
    }, headers=auth(daniel))
    assert res.status_code == 200
    user = res.get_json()["user"]
    assert user["username"] == "daniel_p"
    assert user["email"] == "daniel@ufl.edu"

    # The new email works for logging in
    login = client.post("/api/auth/login", json={"email": "daniel@ufl.edu", "password": "duckpond123"})
    assert login.status_code == 200


def test_account_changes_check_rules_and_duplicates(client):
    daniel = signup(client, "daniel")
    signup(client, "omar")
    headers = auth(daniel)

    res = client.patch("/api/account", json={"username": "ab"}, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "username"

    res = client.patch("/api/account", json={"username": "Omar"}, headers=headers)
    assert res.status_code == 409 and res.get_json()["field"] == "username"

    res = client.patch("/api/account", json={"email": "not-an-email"}, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "email"

    res = client.patch("/api/account", json={"email": "omar@example.com"}, headers=headers)
    assert res.status_code == 409 and res.get_json()["field"] == "email"

    # Keeping your own username with different capitals is allowed
    assert client.patch("/api/account", json={"username": "Daniel"}, headers=headers).status_code == 200


def test_change_password(client):
    daniel = signup(client, "daniel")
    headers = auth(daniel)

    res = client.post("/api/account/password", json={
        "current_password": "wrongpass1",
        "new_password": "newpass123",
    }, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "current_password"

    res = client.post("/api/account/password", json={
        "current_password": "duckpond123",
        "new_password": "short",
    }, headers=headers)
    assert res.status_code == 400 and res.get_json()["field"] == "new_password"

    res = client.post("/api/account/password", json={
        "current_password": "duckpond123",
        "new_password": "newpass123",
    }, headers=headers)
    assert res.status_code == 200

    assert client.post("/api/auth/login", json={
        "email": "daniel@example.com", "password": "duckpond123",
    }).status_code == 401
    assert client.post("/api/auth/login", json={
        "email": "daniel@example.com", "password": "newpass123",
    }).status_code == 200


def test_friends_see_profile_fields(client):
    daniel = signup(client, "daniel")
    omar = signup(client, "omar")
    make_friends(client, daniel, omar)
    client.patch("/api/profile", json={
        "display_name": "Daniel Perez",
        "bio": "Frontend for Producktivity.",
        "avatar_color": "#7a5cc2",
        "photo": PHOTO,
    }, headers=auth(daniel))

    friends = client.get("/api/friends", headers=auth(omar)).get_json()
    assert friends[0]["display_name"] == "Daniel Perez"
    assert friends[0]["avatar_color"] == "#7a5cc2"
    assert "photo" not in friends[0]

    profile = client.get(f"/api/friends/{daniel['user']['id']}", headers=auth(omar)).get_json()
    assert profile["bio"] == "Frontend for Producktivity."
    assert profile["photo"] == PHOTO
    assert "email" not in profile
