import os
from datetime import date, datetime, timezone

import jwt

from bson import ObjectId
from bson.errors import InvalidId
from flask import Flask, jsonify, request
from flask_cors import CORS
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from auth import auth_bp


def create_app(database=None):
    app = Flask(__name__)

    if database is None:
        from db import db as database
    app.config["DB"] = database

    # Let the React dev server (Vite, port 5173) call this API
    CORS(app, origins=os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").split(","))

    # No two users can share a username or email
    database.users.create_index("username_lower", unique=True)
    database.users.create_index("email", unique=True)
    database.projects.create_index("owner_id")
    database.projects.create_index("member_ids")
    database.project_point_awards.create_index(
        [("project_id", 1), ("task_id", 1)],
        unique=True,
    )
    database.project_point_awards.create_index("user_id")

    app.register_blueprint(auth_bp)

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
        tasks = project.get("tasks", [])
        completer_ids = [
            ObjectId(task["completed_by_id"])
            for task in tasks
            if task.get("completed_by_id")
        ]
        completer_names = {
            str(member["_id"]): member["username"]
            for member in database.users.find({"_id": {"$in": completer_ids}}, {"username": 1})
        }
        serialized_tasks = [
            {
                "id": task["id"],
                "title": task["title"],
                "completed": task.get("completed", False),
                "completed_by": completer_names.get(task.get("completed_by_id")),
            }
            for task in tasks
        ]
        return {
            "id": str(project["_id"]),
            "title": project["title"],
            "description": project.get("description", ""),
            "owner_id": project["owner_id"],
            "members": members,
            "tasks": serialized_tasks,
            "start_date": project["start_date"],
            "due_date": project["due_date"],
            "completed": project_is_complete(project),
        }

    def project_is_complete(project):
        tasks = project.get("tasks", [])
        return bool(tasks) and all(task.get("completed", False) for task in tasks)

    def project_points_for(user_id):
        return sum(
            award.get("points", 0)
            for award in database.project_point_awards.find({"user_id": user_id}, {"points": 1})
        )

    def record_project_task_award(project_id, task_id, user_id):
        award = {
            "project_id": project_id,
            "task_id": task_id,
            "user_id": user_id,
            "points": 10,
            "created_at": datetime.now(timezone.utc),
        }
        try:
            result = database.project_point_awards.update_one(
                {"project_id": project_id, "task_id": task_id},
                {"$setOnInsert": award},
                upsert=True,
            )
        except DuplicateKeyError:
            return False
        return result.upserted_id is not None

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

    @app.get("/api/projects/points")
    def get_project_points():
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401
        return {"project_points": project_points_for(str(user["_id"]))}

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
        if "completed" in data:
            return {"error": "Project completion is determined by its tasks"}, 400
        for field in ("start_date", "due_date"):
            if field in data:
                if not valid_project_date(data[field]):
                    return {"error": "Valid start and due dates are required"}, 400
                update[field] = data[field]
        if not update:
            return {"error": "A project field is required"}, 400

        start_date = update.get("start_date", project["start_date"])
        due_date = update.get("due_date", project["due_date"])
        if start_date > due_date:
            return {"error": "Due date must be on or after the start date"}, 400

        database.projects.update_one({"_id": object_id}, {"$set": update})
        project.update(update)
        return serialize_project(project)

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
        member_object_id = project_object_id(member_id)
        if member_object_id is None:
            return {"error": "Project member not found"}, 404
        member_id = str(member_object_id)
        if member_id == project["owner_id"]:
            return {"error": "The project owner cannot be removed"}, 400

        result = database.projects.update_one(
            {"_id": project["_id"], "member_ids": member_id},
            {"$pull": {"member_ids": member_id}},
        )
        if result.modified_count == 0:
            return {"error": "Project member not found"}, 404
        project["member_ids"] = [item for item in project.get("member_ids", []) if item != member_id]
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
        task = {"id": str(ObjectId()), "title": title, "completed": False}
        database.projects.update_one(
            {"_id": project["_id"]},
            {
                "$push": {"tasks": task},
                "$set": {"completed": False},
            },
        )
        return {**task, "completed_by": None}, 201

    @app.patch("/api/projects/<project_id>/tasks/<task_id>")
    def update_project_task(project_id, task_id):
        user = authenticated_user()
        if user is None:
            return {"error": "Authentication required"}, 401

        project = accessible_project(project_id, user)
        if project is None:
            return {"error": "Project not found"}, 404
        data = request_object()
        if data is None:
            return {"error": "A JSON object is required"}, 400
        if "completed" in data and not isinstance(data["completed"], bool):
            return {"error": "completed must be a boolean"}, 400

        task = next((item for item in project.get("tasks", []) if item["id"] == task_id), None)
        if task is None:
            return {"error": "Task not found"}, 404

        is_leader = project["owner_id"] == str(user["_id"]) and user.get("role", "member") == "project_leader"
        title = None
        if "title" in data:
            if not is_leader:
                return {"error": "Only project leaders can rename tasks"}, 403
            title = data["title"].strip() if isinstance(data["title"], str) else ""
            if not title:
                return {"error": "Task title is required"}, 400
            if len(title) > 120:
                return {"error": "Task title must be 120 characters or fewer"}, 400

        if "title" not in data and "completed" not in data:
            return {"error": "A task field is required"}, 400

        if title is not None:
            database.projects.update_one(
                {
                    "_id": project["_id"],
                    "member_ids": str(user["_id"]),
                    "tasks.id": task_id,
                },
                {"$set": {"tasks.$.title": title}},
            )

        award_user_id = None
        points_awarded = 0
        if "completed" in data:
            if data["completed"]:
                completion_result = database.projects.update_one(
                    {
                        "_id": project["_id"],
                        "member_ids": str(user["_id"]),
                        "tasks": {
                            "$elemMatch": {
                                "id": task_id,
                                "completed": {"$ne": True},
                            }
                        },
                    },
                    {"$set": {
                        "tasks.$.completed": True,
                        "tasks.$.completed_by_id": str(user["_id"]),
                    }},
                )
                if completion_result.modified_count:
                    award_user_id = str(user["_id"])
            else:
                database.projects.update_one(
                    {
                        "_id": project["_id"],
                        "member_ids": str(user["_id"]),
                        "tasks.id": task_id,
                    },
                    {
                        "$set": {"tasks.$.completed": False},
                        "$unset": {"tasks.$.completed_by_id": ""},
                    },
                )

        updated_project = database.projects.find_one({"_id": project["_id"]})
        task = next((item for item in updated_project.get("tasks", []) if item["id"] == task_id), None)
        if task is None:
            return {"error": "Task not found"}, 404
        project_completed = project_is_complete(updated_project)
        database.projects.update_one(
            {"_id": project["_id"]},
            {"$set": {"completed": project_completed}},
        )
        updated_project["completed"] = project_completed
        if data.get("completed") is True:
            award_user_id = award_user_id or task.get("completed_by_id")
            if award_user_id:
                award_created = record_project_task_award(str(project["_id"]), task_id, award_user_id)
                if award_created and award_user_id == str(user["_id"]):
                    points_awarded = 10

        serialized_project = serialize_project(updated_project)
        serialized_task = next(item for item in serialized_project["tasks"] if item["id"] == task_id)
        return {
            "task": serialized_task,
            "project_completed": serialized_project["completed"],
            "points_awarded": points_awarded,
            "project_points": project_points_for(str(user["_id"])),
        }

    @app.route("/health/db")
    def db_health():
        database.command("ping")
        return {"status": "ok"}

    @app.post("/tasks")
    def create_task():
        data = request.get_json(silent=True) or {}
        if not data.get("title"):
            return {"error": "title is required"}, 400
        title = data["title"].strip() if isinstance(data["title"], str) else ""
        if not title:
            return {"error": "title is required"}, 400
        completed = data.get("completed", False)
        if not isinstance(completed, bool):
            return {"error": "completed must be a boolean"}, 400
        result = database.tasks.insert_one({"title": title, "completed": completed})
        return {"id": str(result.inserted_id), "title": title, "completed": completed}, 201

    @app.get("/tasks")
    def list_tasks():
        tasks = [
            {"id": str(t["_id"]), "title": t["title"], "completed": t["completed"]}
            for t in database.tasks.find()
        ]
        return jsonify(tasks)

    def task_object_id(task_id):
        try:
            return ObjectId(task_id)
        except (InvalidId, TypeError):
            return None

    def update_task(task_id):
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

        object_id = task_object_id(task_id)
        if object_id is None:
            return {"error": "task not found"}, 404

        result = database.tasks.find_one_and_update(
            {"_id": object_id},
            {"$set": update},
            return_document=ReturnDocument.AFTER,
        )
        if result is None:
            return {"error": "task not found"}, 404
        return {"id": str(result["_id"]), "title": result["title"], "completed": result["completed"]}

    @app.patch("/tasks/<task_id>")
    @app.put("/tasks/<task_id>")
    def update_task_route(task_id):
        return update_task(task_id)

    @app.delete("/tasks/<task_id>")
    def delete_task(task_id):
        object_id = task_object_id(task_id)
        if object_id is None:
            return {"error": "task not found"}, 404
        result = database.tasks.delete_one({"_id": object_id})
        if result.deleted_count == 0:
            return {"error": "task not found"}, 404
        return {"status": "deleted"}

    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=5001)