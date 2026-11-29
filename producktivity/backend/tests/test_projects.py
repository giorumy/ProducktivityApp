def signup(client, username, email, role="member"):
    response = client.post(
        "/api/auth/signup",
        json={
            "username": username,
            "email": email,
            "password": "securepass1",
            "role": role,
        },
    )
    assert response.status_code == 201
    return response.get_json()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_project_leader_can_add_member_and_member_can_complete_tasks(client):
    leader = signup(client, "leader_user", "leader@example.com", "project_leader")
    member = signup(client, "team_member", "member@example.com")
    outsider = signup(client, "other_user", "other@example.com")

    project_response = client.post(
        "/api/projects",
        json={
            "title": "Launch",
            "description": "First release",
            "start_date": "2026-01-10",
            "due_date": "2026-02-10",
        },
        headers=auth(leader["token"]),
    )
    assert project_response.status_code == 201
    project = project_response.get_json()

    missing_member_response = client.post(
        f"/api/projects/{project['id']}/members",
        json={"username_or_email": "unknown_user"},
        headers=auth(leader["token"]),
    )
    assert missing_member_response.status_code == 404
    assert missing_member_response.get_json()["error"] == "No account found for that username or email"

    add_member_response = client.post(
        f"/api/projects/{project['id']}/members",
        json={"username_or_email": "TEAM_MEMBER"},
        headers=auth(leader["token"]),
    )
    assert add_member_response.status_code == 200
    assert {item["username"] for item in add_member_response.get_json()["members"]} == {
        "leader_user",
        "team_member",
    }

    task_response = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Prepare release notes"},
        headers=auth(leader["token"]),
    )
    assert task_response.status_code == 201
    task = task_response.get_json()

    member_projects = client.get("/api/projects", headers=auth(member["token"])).get_json()
    assert [item["id"] for item in member_projects] == [project["id"]]
    outsider_projects = client.get("/api/projects", headers=auth(outsider["token"])).get_json()
    assert outsider_projects == []

    completed_response = client.patch(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        json={"completed": True},
        headers=auth(member["token"]),
    )
    assert completed_response.status_code == 200
    assert completed_response.get_json()["completed"] is True

    rename_response = client.patch(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        json={"title": "Changed by member"},
        headers=auth(member["token"]),
    )
    assert rename_response.status_code == 403

    outsider_response = client.patch(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        json={"completed": True},
        headers=auth(outsider["token"]),
    )
    assert outsider_response.status_code == 404

    completion_response = client.patch(
        f"/api/projects/{project['id']}",
        json={"completed": True},
        headers=auth(leader["token"]),
    )
    assert completion_response.status_code == 200
    assert completion_response.get_json()["completed"] is True

    timeline_response = client.patch(
        f"/api/projects/{project['id']}",
        json={"start_date": "2026-01-15", "due_date": "2026-02-15"},
        headers=auth(leader["token"]),
    )
    assert timeline_response.status_code == 200
    assert timeline_response.get_json()["start_date"] == "2026-01-15"
    assert timeline_response.get_json()["due_date"] == "2026-02-15"

    remove_forbidden = client.delete(
        f"/api/projects/{project['id']}/members/{member['user']['id']}",
        headers=auth(member["token"]),
    )
    assert remove_forbidden.status_code == 403

    remove_member = client.delete(
        f"/api/projects/{project['id']}/members/{member['user']['id']}",
        headers=auth(leader["token"]),
    )
    assert remove_member.status_code == 200
    assert {item["username"] for item in remove_member.get_json()["members"]} == {"leader_user"}
    assert client.get("/api/projects", headers=auth(member["token"])).get_json() == []

    remove_owner = client.delete(
        f"/api/projects/{project['id']}/members/{leader['user']['id']}",
        headers=auth(leader["token"]),
    )
    assert remove_owner.status_code == 400


def test_project_api_requires_auth_and_rejects_invalid_timeline(client):
    member = signup(client, "normal_user", "normal@example.com")
    leader = signup(client, "date_leader", "date-leader@example.com", "project_leader")

    unauthenticated = client.get("/api/projects")
    assert unauthenticated.status_code == 401

    forbidden = client.post(
        "/api/projects",
        json={
            "title": "Not allowed",
            "start_date": "2026-01-10",
            "due_date": "2026-02-10",
        },
        headers=auth(member["token"]),
    )
    assert forbidden.status_code == 403

    invalid_timeline = client.post(
        "/api/projects",
        json={
            "title": "Bad dates",
            "start_date": "2026-02-10",
            "due_date": "2026-01-10",
        },
        headers=auth(leader["token"]),
    )
    assert invalid_timeline.status_code == 400


def test_project_leader_can_edit_and_delete_project_tasks_and_project(client):
    leader = signup(client, "project_owner", "owner@example.com", "project_leader")
    member = signup(client, "project_member", "project-member@example.com")

    created = client.post(
        "/api/projects",
        json={
            "title": "Original title",
            "description": "Original description",
            "start_date": "2026-03-01",
            "due_date": "2026-03-15",
        },
        headers=auth(leader["token"]),
    )
    assert created.status_code == 201
    project = created.get_json()

    updated = client.patch(
        f"/api/projects/{project['id']}",
        json={"title": "Updated title", "description": "Updated description"},
        headers=auth(leader["token"]),
    )
    assert updated.status_code == 200
    assert updated.get_json()["title"] == "Updated title"
    assert updated.get_json()["description"] == "Updated description"

    added_member = client.post(
        f"/api/projects/{project['id']}/members",
        json={"username_or_email": "project_member"},
        headers=auth(leader["token"]),
    )
    assert added_member.status_code == 200

    created_task = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Task to edit and delete"},
        headers=auth(leader["token"]),
    )
    assert created_task.status_code == 201
    task = created_task.get_json()

    updated_task = client.patch(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        json={"title": "Updated task title"},
        headers=auth(leader["token"]),
    )
    assert updated_task.status_code == 200
    assert updated_task.get_json()["title"] == "Updated task title"

    member_delete_task = client.delete(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        headers=auth(member["token"]),
    )
    assert member_delete_task.status_code == 403

    deleted_task = client.delete(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        headers=auth(leader["token"]),
    )
    assert deleted_task.status_code == 200
    assert client.delete(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        headers=auth(leader["token"]),
    ).status_code == 404

    member_delete_project = client.delete(
        f"/api/projects/{project['id']}",
        headers=auth(member["token"]),
    )
    assert member_delete_project.status_code == 403

    deleted_project = client.delete(
        f"/api/projects/{project['id']}",
        headers=auth(leader["token"]),
    )
    assert deleted_project.status_code == 200
    assert client.get("/api/projects", headers=auth(leader["token"])).get_json() == []
    assert client.get("/api/projects", headers=auth(member["token"])).get_json() == []
