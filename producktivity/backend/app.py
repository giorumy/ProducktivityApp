import os
from datetime import date

import jwt

from flask import Flask, jsonify, request
from flask_cors import CORS
from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument

from auth import auth_bp
from friends import friends_bp
from pets import pets_bp
from profiles import profile_bp
from points import DEFAULT_POINTS, estimate_points


def create_app(database=None):
    app = Flask(__name__)

    if database is None:
        from db import db as database
    app.config["DB"] = database
    # Scores new tasks with Gemini (see points.py). Tests swap in a fake.
    app.config["POINTS_ESTIMATOR"] = estimate_points

    def score_task(title):
        return app.config["POINTS_ESTIMATOR"](title)

    # Let the React dev server (Vite, port 5173) call this API
    CORS(app, origins=os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").split(","))

    # No two users can share a username or email
    database.users.create_index("username_lower", unique=True)
    database.users.create_index("email", unique=True)
    database.projects.create_index("owner_id")
    database.projects.create_index("member_ids")
    database.tasks.create_index("owner_id")
    # One friendship (or pending request) per pair of users
    database.friendships.create_index("pair", unique=True)
    database.friendships.create_index("requester_id")
    database.friendships.create_index("recipient_id")
    database.pets.create_index("owner_id")

    app.register_blueprint(auth_bp)
    app.register_blueprint(friends_bp)
    app.register_blueprint(pets_bp)
    app.register_blueprint(profile_bp)

    def authenticated_user():
        authorization = request.headers.get("Authorization", "")
        if not authorization.startswith("Bearer "):
            return None
        token = authorization[7:]
        try:
            payload = jwt.decode(token, os.environ["JWT_SECRET"], algorithms=["HS256"])
            user_id = ObjectId(payload["sub"])
        except (jwt.PyJWTError, KeyError, TypeError, InvalidId):
            return None
        return database.users.find_one({"_id": user_id})

    def project_object_id(project_id):
        try:
            return ObjectId(project_id)
        except (InvalidId, TypeError):
            return None

    def serialize_project(project):
        member_ids = [ObjectId(member_id) for member_id in project.get("member_ids", [])]
        members = [
            {"id": str(member["_id"]), "username": member["username"]}
            for member in database.users.find({"_id": {"$in": member_ids}}, {"username": 1})
        ]
        return {
            "id": str(project["_id"]),
            "title": project["title"],
            "description": project.get("description", ""),
            "owner_id": project["owner_id"],
            "members": members,
            # Tasks made before AI scoring have no points saved
            "tasks": [{"points": DEFAULT_POINTS, **task} for task in project.get("tasks", [])],
            "start_date": project["start_date"],
            "due_date": project["due_date"],
            "completed": project.get("completed", False),
        }

    def valid_project_date(value):
        if not isinstance(value, str):
            return False
        try:
            return date.fromisoformat(value).isoformat() == value
        except ValueError:
            return False

    def accessible_project(project_id, user):
        object_id = project_object_id(project_id)
        if object_id is None:
            return None
        return database.projects.find_one({
            "_id": object_id,
            "member_ids": str(user["_id"]),
        })

    def assigned_project_task(task_id, user):
        parts = task_id.split(":")
        if len(parts) != 3 or parts[0] != "project":
            return None, None
        project = accessible_project(parts[1], user)
        if project is None:
            return None, None
        task = next(
            (item for item in project.get("tasks", []) if item["id"] == parts[2]),
            None,
        )
        if task is None or task.get("assignee_id") != str(user["_id"]):
            return None, None
        return project, task

    def request_object():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else None

    @app.get("/api/projects")
    def list_projects():
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        user_id = str(user["_id"])
        projects = database.projects.find({"member_ids": user_id})
        return jsonify([serialize_project(project) for project in projects])

    @app.post("/api/projects")
    def create_project():
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        if user.get("role", "member") != "project_leader":
            return {"error": "Only project leaders can create projects"}, 403

        data = request_object()
        if data is None:
            return {"error": "A JSON object is required"}, 400
        title = data.get("title", "").strip() if isinstance(data.get("title"), str) else ""
        description = data.get("description", "")
        start_date = data.get("start_date")
        due_date = data.get("due_date")
        if not title:
            return {"error": "Project title is required"}, 400
        if len(title) > 120:
            return {"error": "Project title must be 120 characters or fewer"}, 400
        if not isinstance(description, str):
            return {"error": "Project description must be text"}, 400
        if len(description) > 500:
            return {"error": "Project description must be 500 characters or fewer"}, 400
        if not valid_project_date(start_date) or not valid_project_date(due_date):
            return {"error": "Valid start and due dates are required"}, 400
        if start_date > due_date:
            return {"error": "Due date must be on or after the start date"}, 400

        user_id = str(user["_id"])
        project = {
            "title": title,
            "description": description.strip(),
            "owner_id": user_id,
            "member_ids": [user_id],
            "tasks": [],
            "start_date": start_date,
            "due_date": due_date,
            "completed": False,
        }
        result = database.projects.insert_one(project)
        project["_id"] = result.inserted_id
        return serialize_project(project), 201

    @app.patch("/api/projects/<project_id>")
    def update_project(project_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        if user.get("role", "member") != "project_leader":
            return {"error": "Only project leaders can update projects"}, 403

        object_id = project_object_id(project_id)
        project = database.projects.find_one({
            "_id": object_id,
            "owner_id": str(user["_id"]),
        }) if object_id else None
        if project is None:
            return {"error": "Project not found"}, 404

        data = request_object()
        if data is None:
            return {"error": "A JSON object is required"}, 400
        update = {}
        if "title" in data:
            title = data["title"].strip() if isinstance(data["title"], str) else ""
            if not title:
                return {"error": "Project title is required"}, 400
            if len(title) > 120:
                return {"error": "Project title must be 120 characters or fewer"}, 400
            update["title"] = title
        if "description" in data:
            if not isinstance(data["description"], str):
                return {"error": "Project description must be text"}, 400
            if len(data["description"]) > 500:
                return {"error": "Project description must be 500 characters or fewer"}, 400
            update["description"] = data["description"].strip()
        for field in ("start_date", "due_date"):
            if field in data:
                if not valid_project_date(data[field]):
                    return {"error": "Valid start and due dates are required"}, 400
                update[field] = data[field]
        if "completed" in data:
            if not isinstance(data["completed"], bool):
                return {"error": "completed must be a boolean"}, 400
            update["completed"] = data["completed"]
        if not update:
            return {"error": "A project field is required"}, 400

        start_date = update.get("start_date", project["start_date"])
        due_date = update.get("due_date", project["due_date"])
        if start_date > due_date:
            return {"error": "Due date must be on or after the start date"}, 400

        database.projects.update_one({"_id": object_id}, {"$set": update})
        project.update(update)
        return serialize_project(project)

    @app.delete("/api/projects/<project_id>")
    def delete_project(project_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        if user.get("role", "member") != "project_leader":
            return {"error": "Only project leaders can delete projects"}, 403

        object_id = project_object_id(project_id)
        project = database.projects.find_one({
            "_id": object_id,
            "owner_id": str(user["_id"]),
        }) if object_id else None
        if project is None:
            return {"error": "Project not found"}, 404

        result = database.projects.delete_one({"_id": project["_id"], "owner_id": str(user["_id"])})
        if result.deleted_count == 0:
            return {"error": "Project not found"}, 404
        return {"status": "deleted"}

    @app.post("/api/projects/<project_id>/members")
    def add_project_member(project_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        if user.get("role", "member") != "project_leader":
            return {"error": "Only project leaders can add members"}, 403

        project = accessible_project(project_id, user)
        if project is None or project["owner_id"] != str(user["_id"]):
            return {"error": "Project not found"}, 404
        data = request_object()
        if data is None:
            return {"error": "A JSON object is required"}, 400
        identifier = data.get("username_or_email", "")
        if not isinstance(identifier, str) or not identifier.strip():
            return {"error": "A username or email is required"}, 400
        identifier = identifier.strip()
        member = database.users.find_one({
            "$or": [
                {"username_lower": identifier.lower()},
                {"email": identifier.lower()},
            ]
        })
        if member is None:
            return {"error": "No account found for that username or email"}, 404

        database.projects.update_one(
            {"_id": project["_id"]},
            {"$addToSet": {"member_ids": str(member["_id"])}},
        )
        project["member_ids"] = list(set(project.get("member_ids", []) + [str(member["_id"])]))
        return serialize_project(project)

    @app.delete("/api/projects/<project_id>/members/<member_id>")
    def remove_project_member(project_id, member_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        if user.get("role", "member") != "project_leader":
            return {"error": "Only project leaders can remove members"}, 403

        project = accessible_project(project_id, user)
        if project is None or project["owner_id"] != str(user["_id"]):
            return {"error": "Project not found"}, 404
        if member_id == project["owner_id"]:
            return {"error": "Project leaders cannot remove themselves from the project"}, 400

        result = database.projects.update_one(
            {"_id": project["_id"], "member_ids": member_id},
            {"$pull": {"member_ids": member_id}},
        )
        if result.modified_count == 0:
            return {"error": "Project member not found"}, 404
        for task in project.get("tasks", []):
            if task.get("assignee_id") == member_id:
                database.projects.update_one(
                    {"_id": project["_id"], "tasks.id": task["id"]},
                    {"$unset": {"tasks.$.assignee_id": ""}},
                )
                task.pop("assignee_id", None)
        project["member_ids"] = [
            existing_id for existing_id in project.get("member_ids", [])
            if existing_id != member_id
        ]
        return serialize_project(project)

    @app.post("/api/projects/<project_id>/tasks")
    def create_project_task(project_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        if user.get("role", "member") != "project_leader":
            return {"error": "Only project leaders can add tasks"}, 403

        project = accessible_project(project_id, user)
        if project is None or project["owner_id"] != str(user["_id"]):
            return {"error": "Project not found"}, 404
        data = request_object()
        if data is None:
            return {"error": "A JSON object is required"}, 400
        title = data.get("title", "").strip() if isinstance(data.get("title"), str) else ""
        if not title:
            return {"error": "Task title is required"}, 400
        if len(title) > 120:
            return {"error": "Task title must be 120 characters or fewer"}, 400
        assignee_id = data.get("assignee_id")
        if assignee_id is not None and (
            not isinstance(assignee_id, str)
            or assignee_id not in project.get("member_ids", [])
        ):
            return {"error": "Task assignee must be a project member"}, 400
        task = {
            "id": str(ObjectId()),
            "title": title,
            "completed": False,
            "assignee_id": assignee_id,
            "points": score_task(title)
        }
        database.projects.update_one(
            {"_id": project["_id"]},
            {"$push": {"tasks": task}},
        )
        return task, 201

    @app.patch("/api/projects/<project_id>/tasks/<task_id>")
    def update_project_task(project_id, task_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401

        project = accessible_project(project_id, user)
        if project is None:
            return {"error": "Project not found"}, 404
        is_leader = project["owner_id"] == str(user["_id"]) and user.get("role", "member") == "project_leader"
        data = request_object()
        if data is None:
            return {"error": "A JSON object is required"}, 400
        update = {}
        if "completed" in data:
            if not isinstance(data["completed"], bool):
                return {"error": "completed must be a boolean"}, 400
            update["completed"] = data["completed"]
        if "assignee_id" in data:
            if not is_leader:
                return {"error": "Only project leaders can assign tasks"}, 403
            assignee_id = data["assignee_id"]
            if assignee_id is not None and (
                not isinstance(assignee_id, str)
                or assignee_id not in project.get("member_ids", [])
            ):
                return {"error": "Task assignee must be a project member"}, 400
            update["assignee_id"] = assignee_id
        if "title" in data:
            if not is_leader:
                return {"error": "Only project leaders can rename tasks"}, 403
            title = data["title"].strip() if isinstance(data["title"], str) else ""
            if not title:
                return {"error": "Task title is required"}, 400
            if len(title) > 120:
                return {"error": "Task title must be 120 characters or fewer"}, 400
            update["title"] = title
        if not update:
            return {"error": "A task field is required"}, 400

        tasks = project.get("tasks", [])
        task = next((item for item in tasks if item["id"] == task_id), None)
        if task is None:
            return {"error": "Task not found"}, 404
        if (
            "completed" in update
            and not is_leader
            and task.get("assignee_id") != str(user["_id"])
        ):
            return {"error": "Only the assigned member can update task status"}, 403
        # A renamed task gets re-scored, unless it's already done
        if "title" in update and update["title"] != task["title"] and not update.get("completed", task["completed"]):
            update["points"] = score_task(update["title"])
        task.update(update)
        task_updates = {f"tasks.$.{field}": value for field, value in update.items()}
        result = database.projects.update_one(
            {"_id": project["_id"], "tasks.id": task_id},
            {"$set": task_updates},
        )
        if result.matched_count == 0:
            return {"error": "Task not found"}, 404
        return {"points": DEFAULT_POINTS, **task}

    @app.delete("/api/projects/<project_id>/tasks/<task_id>")
    def delete_project_task(project_id, task_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401

        project = accessible_project(project_id, user)
        if project is None:
            return {"error": "Project not found"}, 404
        is_leader = project["owner_id"] == str(user["_id"]) and user.get("role", "member") == "project_leader"
        if not is_leader:
            return {"error": "Only project leaders can delete tasks"}, 403

        result = database.projects.update_one(
            {"_id": project["_id"], "tasks.id": task_id},
            {"$pull": {"tasks": {"id": task_id}}},
        )
        if result.modified_count == 0:
            return {"error": "Task not found"}, 404
        return {"status": "deleted"}

    @app.route("/health/db")
    def db_health():
        database.command("ping")
        return {"status": "ok"}

    @app.post("/tasks")
    def create_task():
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        data = request.get_json(silent=True) or {}
        if not data.get("title"):
            return {"error": "title is required"}, 400
        title = data["title"].strip() if isinstance(data["title"], str) else ""
        if not title:
            return {"error": "title is required"}, 400
        completed = data.get("completed", False)
        if not isinstance(completed, bool):
            return {"error": "completed must be a boolean"}, 400
        points = score_task(title)
        result = database.tasks.insert_one({
            "title": title,
            "completed": completed,
            "points": points,
            "owner_id": str(user["_id"]),
        })
        return {"id": str(result.inserted_id), "title": title, "completed": completed, "points": points}, 201
    
    def serialize_task(task):
        return {
            "id": str(task["_id"]),
            "title": task["title"],
            "completed": task["completed"],
            "points": task.get("points", DEFAULT_POINTS),
        }

    @app.get("/tasks")
    def list_tasks():
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        user_id = str(user["_id"])
        tasks = [
            serialize_task(task)
            for task in database.tasks.find({"owner_id": user_id})
        ]
        projects = database.projects.find({"member_ids": user_id})
        for project in projects:
            for task in project.get("tasks", []):
                if task.get("assignee_id") == user_id:
                    tasks.append({
                        "id": f"project:{project['_id']}:{task['id']}",
                        "title": task["title"],
                        "completed": task["completed"],
                        "points": task.get("points", DEFAULT_POINTS),
                        "is_project_task": True,
                        "project_id": str(project["_id"]),
                        "project_task_id": task["id"],
                        "project_title": project["title"],
                    })
        return jsonify(tasks)

    def task_object_id(task_id):
        try:
            return ObjectId(task_id)
        except (InvalidId, TypeError):
            return None

    def update_task(task_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        data = request.get_json(silent=True) or {}
        update = {}

        if "title" in data:
            title = data["title"].strip() if isinstance(data["title"], str) else ""
            if not title:
                return {"error": "title is required"}, 400
            update["title"] = title

        if "completed" in data:
            if not isinstance(data["completed"], bool):
                return {"error": "completed must be a boolean"}, 400
            update["completed"] = data["completed"]

        if not update:
            return {"error": "title or completed is required"}, 400

        if task_id.startswith("project:"):
            project, task = assigned_project_task(task_id, user)
            if project is None:
                return {"error": "task not found"}, 404
            if "title" in update:
                return {"error": "Project task titles can only be changed by project leaders"}, 403
            result = database.projects.update_one(
                {
                    "_id": project["_id"],
                    "tasks": {
                        "$elemMatch": {
                            "id": task["id"],
                            "assignee_id": str(user["_id"]),
                        }
                    },
                },
                {"$set": {f"tasks.$.{field}": value for field, value in update.items()}},
            )
            if result.matched_count == 0:
                return {"error": "task not found"}, 404
            task.update(update)
            return {
                "id": task_id,
                "title": task["title"],
                "completed": task["completed"],
                "is_project_task": True,
                "project_id": str(project["_id"]),
                "project_task_id": task["id"],
                "project_title": project["title"],
            }

        object_id = task_object_id(task_id)
        if object_id is None:
            return {"error": "task not found"}, 404

        # A renamed task gets re-scored, unless it's already done
        if "title" in update:
            existing = database.tasks.find_one({"_id": object_id})
            if existing is None:
                return {"error": "task not found"}, 404
            done = update.get("completed", existing["completed"])
            if update["title"] != existing["title"] and not done:
                update["points"] = score_task(update["title"])

        result = database.tasks.find_one_and_update(
            {"_id": object_id, "owner_id": str(user["_id"])},
            {"$set": update},
            return_document=ReturnDocument.AFTER,
        )
        if result is None:
            return {"error": "task not found"}, 404
        return serialize_task(result)

    @app.patch("/tasks/<task_id>")
    @app.put("/tasks/<task_id>")
    def update_task_route(task_id):
        return update_task(task_id)

    @app.delete("/tasks/<task_id>")
    def delete_task(task_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        if task_id.startswith("project:"):
            project, task = assigned_project_task(task_id, user)
            if project is not None and task is not None:
                return {"error": "Project tasks must be unassigned or deleted from the project"}, 403
            return {"error": "task not found"}, 404
        object_id = task_object_id(task_id)
        if object_id is None:
            return {"error": "task not found"}, 404
        result = database.tasks.delete_one({
            "_id": object_id,
            "owner_id": str(user["_id"]),
        })
        if result.deleted_count == 0:
            return {"error": "task not found"}, 404
        return {"status": "deleted"}

    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=5001)