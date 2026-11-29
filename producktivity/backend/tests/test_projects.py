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
    assert project["completed"] is False

    manual_completion = client.patch(
        f"/api/projects/{project['id']}",
        json={"completed": True},
        headers=auth(leader["token"]),
    )
    assert manual_completion.status_code == 400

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
    completed = completed_response.get_json()
    assert completed["task"]["completed"] is True
    assert completed["task"]["completed_by"] == "team_member"
    assert completed["project_completed"] is True
    assert completed["points_awarded"] == 10
    assert completed["project_points"] == 10

    repeated_completion = client.patch(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        json={"completed": True},
        headers=auth(member["token"]),
    ).get_json()
    assert repeated_completion["points_awarded"] == 0
    assert repeated_completion["project_points"] == 10

    points = client.get("/api/projects/points", headers=auth(member["token"]))
    assert points.get_json()["project_points"] == 10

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

    reopened = client.patch(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        json={"completed": False},
        headers=auth(member["token"]),
    ).get_json()
    assert reopened["task"]["completed"] is False
    assert reopened["task"]["completed_by"] is None
    assert reopened["project_completed"] is False
    assert reopened["project_points"] == 10

    recompleted = client.patch(
        f"/api/projects/{project['id']}/tasks/{task['id']}",
        json={"completed": True},
        headers=auth(leader["token"]),
    ).get_json()
    assert recompleted["task"]["completed_by"] == "leader_user"
    assert recompleted["points_awarded"] == 0
    assert recompleted["project_points"] == 0
    assert recompleted["project_completed"] is True

    follow_up_task = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "New follow-up"},
        headers=auth(leader["token"]),
    ).get_json()
    refreshed_project = client.get("/api/projects", headers=auth(leader["token"])).get_json()[0]
    assert refreshed_project["completed"] is False

    leader_award = client.patch(
        f"/api/projects/{project['id']}/tasks/{follow_up_task['id']}",
        json={"completed": True},
        headers=auth(leader["token"]),
    ).get_json()
    assert leader_award["points_awarded"] == 10
    assert leader_award["project_points"] == 10
    assert leader_award["project_completed"] is True
    assert client.get("/api/projects/points", headers=auth(member["token"])).get_json()["project_points"] == 10

    timeline_response = client.patch(
        f"/api/projects/{project['id']}",
        json={"start_date": "2026-01-15", "due_date": "2026-02-15"},
        headers=auth(leader["token"]),
    )
    assert timeline_response.status_code == 200
    assert timeline_response.get_json()["start_date"] == "2026-01-15"
    assert timeline_response.get_json()["due_date"] == "2026-02-15"


def test_only_leader_can_remove_members_and_owner_is_protected(client):
    leader = signup(client, "remove_leader", "remove-leader@example.com", "project_leader")
    member = signup(client, "remove_member", "remove-member@example.com")
    project = client.post(
        "/api/projects",
        json={
            "title": "Membership",
            "start_date": "2026-01-10",
            "due_date": "2026-02-10",
        },
        headers=auth(leader["token"]),
    ).get_json()
    client.post(
        f"/api/projects/{project['id']}/members",
        json={"username_or_email": "remove_member"},
        headers=auth(leader["token"]),
    )

    member_remove = client.delete(
        f"/api/projects/{project['id']}/members/{member['user']['id']}",
        headers=auth(member["token"]),
    )
    assert member_remove.status_code == 403

    owner_remove = client.delete(
        f"/api/projects/{project['id']}/members/{leader['user']['id']}",
        headers=auth(leader["token"]),
    )
    assert owner_remove.status_code == 400

    removed = client.delete(
        f"/api/projects/{project['id']}/members/{member['user']['id']}",
        headers=auth(leader["token"]),
    )
    assert removed.status_code == 200
    assert [item["id"] for item in removed.get_json()["members"]] == [leader["user"]["id"]]
    assert client.get("/api/projects", headers=auth(member["token"])).get_json() == []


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
