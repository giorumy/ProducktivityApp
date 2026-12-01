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
        json={"title": "Prepare release notes", "assignee_id": member["user"]["id"]},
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


def test_assigned_project_task_is_personal_and_completion_stays_in_sync(client):
    leader = signup(client, "assign_leader", "assign-leader@example.com", "project_leader")
    assignee = signup(client, "assigned_user", "assigned@example.com")
    other_member = signup(client, "other_member", "other-member@example.com")
    outsider = signup(client, "unrelated_user", "unrelated@example.com")

    project = client.post(
        "/api/projects",
        json={
            "title": "Launch Plan",
            "description": "",
            "start_date": "2026-03-01",
            "due_date": "2026-03-15",
        },
        headers=auth(leader["token"]),
    ).get_json()
    for member in (assignee, other_member):
        response = client.post(
            f"/api/projects/{project['id']}/members",
            json={"username_or_email": member["user"]["username"]},
            headers=auth(leader["token"]),
        )
        assert response.status_code == 200

    invalid_assignee = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Invalid assignment", "assignee_id": outsider["user"]["id"]},
        headers=auth(leader["token"]),
    )
    assert invalid_assignee.status_code == 400

    created = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Prepare launch", "assignee_id": assignee["user"]["id"]},
        headers=auth(leader["token"]),
    )
    assert created.status_code == 201
    project_task = created.get_json()
    linked_id = f"project:{project['id']}:{project_task['id']}"
    assert client.patch(
        f"/api/projects/{project['id']}/tasks/{project_task['id']}",
        json={"assignee_id": other_member["user"]["id"]},
        headers=auth(assignee["token"]),
    ).status_code == 403
    assert client.patch(
        f"/api/projects/{project['id']}/tasks/{project_task['id']}",
        json={"assignee_id": outsider["user"]["id"]},
        headers=auth(leader["token"]),
    ).status_code == 400

    assert len(client.get("/api/projects", headers=auth(other_member["token"])).get_json()[0]["tasks"]) == 1
    assert [task["id"] for task in client.get("/tasks", headers=auth(assignee["token"])).get_json()] == [linked_id]
    assert client.get("/tasks", headers=auth(other_member["token"])).get_json() == []
    assert client.get("/tasks", headers=auth(outsider["token"])).get_json() == []

    unassigned_task = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Unassigned task"},
        headers=auth(leader["token"]),
    ).get_json()
    assert client.patch(
        f"/api/projects/{project['id']}/tasks/{unassigned_task['id']}",
        json={"completed": True},
        headers=auth(other_member["token"]),
    ).status_code == 403

    leader_task = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Leader task", "assignee_id": leader["user"]["id"]},
        headers=auth(leader["token"]),
    ).get_json()
    leader_task_id = f"project:{project['id']}:{leader_task['id']}"
    assert [task["id"] for task in client.get("/tasks", headers=auth(leader["token"])).get_json()] == [
        leader_task_id,
    ]

    linked_update = client.patch(
        f"/tasks/{linked_id}",
        json={"completed": True},
        headers=auth(assignee["token"]),
    )
    assert linked_update.status_code == 200
    assert linked_update.get_json()["completed"] is True
    listed_task = client.get("/tasks", headers=auth(assignee["token"])).get_json()[0]
    assert listed_task["completed"] is True
    assert client.get("/api/projects", headers=auth(assignee["token"])).get_json()[0]["tasks"][0]["completed"] is True

    shared_update = client.patch(
        f"/api/projects/{project['id']}/tasks/{project_task['id']}",
        json={"completed": False},
        headers=auth(other_member["token"]),
    )
    assert shared_update.status_code == 403
    assert client.get("/tasks", headers=auth(assignee["token"])).get_json()[0]["completed"] is True

    assigned_project_update = client.patch(
        f"/api/projects/{project['id']}/tasks/{project_task['id']}",
        json={"completed": False},
        headers=auth(assignee["token"]),
    )
    assert assigned_project_update.status_code == 200
    assert client.get("/tasks", headers=auth(assignee["token"])).get_json()[0]["completed"] is False

    assert client.delete(f"/tasks/{linked_id}", headers=auth(assignee["token"])).status_code == 403
    assert client.patch(
        f"/tasks/{linked_id}",
        json={"title": "Rename from personal list"},
        headers=auth(assignee["token"]),
    ).status_code == 403
    assert client.delete(
        f"/api/projects/{project['id']}/tasks/{leader_task['id']}",
        headers=auth(leader["token"]),
    ).status_code == 200
    assert client.get("/tasks", headers=auth(leader["token"])).get_json() == []

    reassigned = client.patch(
        f"/api/projects/{project['id']}/tasks/{project_task['id']}",
        json={"assignee_id": other_member["user"]["id"]},
        headers=auth(leader["token"]),
    )
    assert reassigned.status_code == 200
    task_to_delete = client.post(
        f"/api/projects/{project['id']}/tasks",
        json={"title": "Assigned then deleted", "assignee_id": other_member["user"]["id"]},
        headers=auth(leader["token"]),
    ).get_json()
    assert len(client.get("/tasks", headers=auth(other_member["token"])).get_json()) == 2
    assert client.delete(
        f"/api/projects/{project['id']}/tasks/{task_to_delete['id']}",
        headers=auth(leader["token"]),
    ).status_code == 200
    assert client.get("/tasks", headers=auth(other_member["token"])).get_json()[0]["id"] == linked_id
    assert client.get("/tasks", headers=auth(assignee["token"])).get_json() == []
    assert client.get("/tasks", headers=auth(other_member["token"])).get_json()[0]["id"] == linked_id

    unassigned = client.patch(
        f"/api/projects/{project['id']}/tasks/{project_task['id']}",
        json={"assignee_id": None},
        headers=auth(leader["token"]),
    )
    assert unassigned.status_code == 200
    assert client.get("/tasks", headers=auth(other_member["token"])).get_json() == []

    reassigned = client.patch(
        f"/api/projects/{project['id']}/tasks/{project_task['id']}",
        json={"assignee_id": other_member["user"]["id"]},
        headers=auth(leader["token"]),
    )
    assert reassigned.status_code == 200
    removed = client.delete(
        f"/api/projects/{project['id']}/members/{other_member['user']['id']}",
        headers=auth(leader["token"]),
    )
    assert removed.status_code == 200
    assert removed.get_json()["tasks"][0].get("assignee_id") is None
    assert client.get("/tasks", headers=auth(other_member["token"])).get_json() == []

    deleted = client.delete(
        f"/api/projects/{project['id']}/tasks/{project_task['id']}",
        headers=auth(leader["token"]),
    )
    assert deleted.status_code == 200
    assert client.get("/tasks", headers=auth(assignee["token"])).get_json() == []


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
