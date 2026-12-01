def signup(client, username, email):
    res = client.post("/api/auth/signup", json={
        "username": username,
        "email": email,
        "password": "duckpond123",
    })
    assert res.status_code == 201
    return res.get_json()["token"]


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_create_and_list_tasks(client):
    token = signup(client, "omar_s", "omar@ufl.edu")
    headers = auth_headers(token)
    res = client.post("/tasks", json={"title": "first task"}, headers=headers)
    assert res.status_code == 201
    assert res.get_json()["completed"] is False

    tasks = client.get("/tasks", headers=headers).get_json()
    assert [t["title"] for t in tasks] == ["first task"]


def test_task_requires_title(client):
    token = signup(client, "omar_s", "omar@ufl.edu")
    res = client.post("/tasks", json={}, headers=auth_headers(token))
    assert res.status_code == 400


def test_tasks_require_authentication(client):
    assert client.get("/tasks").status_code == 401
    assert client.post("/tasks", json={"title": "private"}).status_code == 401


def test_tasks_are_personal_to_the_authenticated_user(client):
    first_token = signup(client, "first_user", "first@ufl.edu")
    second_token = signup(client, "second_user", "second@ufl.edu")

    first_headers = auth_headers(first_token)
    second_headers = auth_headers(second_token)
    created = client.post("/tasks", json={"title": "first task"}, headers=first_headers)
    assert created.status_code == 201
    task_id = created.get_json()["id"]

    assert client.get("/tasks", headers=first_headers).get_json()[0]["title"] == "first task"
    assert client.get("/tasks", headers=second_headers).get_json() == []
    assert client.patch(
        f"/tasks/{task_id}",
        json={"completed": True},
        headers=second_headers,
    ).status_code == 404
    assert client.delete(f"/tasks/{task_id}", headers=second_headers).status_code == 404
    