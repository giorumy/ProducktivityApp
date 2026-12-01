"""Friend routes: find users, send and answer friend requests, see a friend's profile.

  GET    /api/users/search?q=<text>             -> [{ id, username, role, status }]
  GET    /api/friends                           -> [{ id, username, role }]
  GET    /api/friends/requests                  -> { incoming: [...], outgoing: [...] }
  POST   /api/friends/requests  { username }    -> the new request
  POST   /api/friends/requests/<id>/accept      -> the new friend
  POST   /api/friends/requests/<id>/decline     -> { status: "declined" }
  DELETE /api/friends/requests/<id>             -> { status: "cancelled" } (sender only)
  DELETE /api/friends/<user_id>                 -> { status: "removed" }
  GET    /api/friends/<user_id>                 -> friend's profile: bio, photo, projects with progress and pets

A friendship is one document in the "friendships" collection:
  { pair, requester_id, recipient_id, status: "pending" | "accepted", created_at }
"pair" is both user ids sorted and joined, so two people can only have one friendship.

Pets: a friend's profile lists the documents in the "pets" collection whose
"owner_id" is the friend's id. Until pets are built, that list is empty.
"""

import os
import re
from datetime import datetime, timezone

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from flask import Blueprint, current_app, jsonify, request

friends_bp = Blueprint("friends", __name__, url_prefix="/api")

SEARCH_LIMIT = 10


def db():
    return current_app.config["DB"]


def error(message, status):
    return {"error": message}, status


def current_user():
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return None
    try:
        payload = jwt.decode(authorization[7:], os.environ["JWT_SECRET"], algorithms=["HS256"])
        user_id = ObjectId(payload["sub"])
    except (jwt.PyJWTError, KeyError, TypeError, InvalidId):
        return None
    return db().users.find_one({"_id": user_id})


def to_object_id(value):
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


def pair_key(a, b):
    return ":".join(sorted([a, b]))


def public_user(doc):
    return {
        "id": str(doc["_id"]),
        "username": doc["username"],
        "role": doc.get("role", "member"),
        # Profile fields from profile.py; the photo is only sent with a full profile
        "display_name": doc.get("display_name") or "",
        "avatar_color": doc.get("avatar_color") or "#1f5e63",
    }


def friendship_between(a, b):
    return db().friendships.find_one({"pair": pair_key(a, b)})


def status_for(me, other, friendship):
    """How `me` relates to `other`: none, friends, request_sent or request_received."""
    if friendship is None:
        return "none"
    if friendship["status"] == "accepted":
        return "friends"
    return "request_sent" if friendship["requester_id"] == me else "request_received"


def serialize_request(friendship, other_user):
    return {
        "id": str(friendship["_id"]),
        "user": public_user(other_user),
        "created_at": friendship["created_at"].isoformat(),
    }


def users_by_id(ids):
    object_ids = [to_object_id(i) for i in ids]
    found = db().users.find({"_id": {"$in": [o for o in object_ids if o]}})
    return {str(u["_id"]): u for u in found}


def require_user(view):
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return error("Authentication required", 401)
        return view(user, *args, **kwargs)

    wrapper.__name__ = view.__name__
    return wrapper


@friends_bp.get("/users/search")
@require_user
def search_users(user):
    query = (request.args.get("q") or "").strip()
    if len(query) < 2:
        return error("Type at least 2 characters to search", 400)

    me = str(user["_id"])
    pattern = "^" + re.escape(query.lower())
    matches = list(
        db().users.find({"username_lower": {"$regex": pattern}, "_id": {"$ne": user["_id"]}})
        .sort("username_lower", 1)
        .limit(SEARCH_LIMIT)
    )
    pairs = [pair_key(me, str(m["_id"])) for m in matches]
    friendships = {f["pair"]: f for f in db().friendships.find({"pair": {"$in": pairs}})}

    results = []
    for match in matches:
        other = str(match["_id"])
        results.append({**public_user(match), "status": status_for(me, other, friendships.get(pair_key(me, other)))})
    return jsonify(results)


@friends_bp.get("/friends")
@require_user
def list_friends(user):
    me = str(user["_id"])
    accepted = db().friendships.find({
        "status": "accepted",
        "$or": [{"requester_id": me}, {"recipient_id": me}],
    })
    friend_ids = [f["recipient_id"] if f["requester_id"] == me else f["requester_id"] for f in accepted]
    people = users_by_id(friend_ids)
    friends = sorted((public_user(people[i]) for i in friend_ids if i in people), key=lambda u: u["username"].lower())
    return jsonify(friends)


@friends_bp.get("/friends/requests")
@require_user
def list_requests(user):
    me = str(user["_id"])
    pending = list(db().friendships.find({
        "status": "pending",
        "$or": [{"requester_id": me}, {"recipient_id": me}],
    }).sort("created_at", -1))
    people = users_by_id([f["requester_id"] for f in pending] + [f["recipient_id"] for f in pending])

    incoming, outgoing = [], []
    for f in pending:
        if f["recipient_id"] == me and f["requester_id"] in people:
            incoming.append(serialize_request(f, people[f["requester_id"]]))
        elif f["requester_id"] == me and f["recipient_id"] in people:
            outgoing.append(serialize_request(f, people[f["recipient_id"]]))
    return {"incoming": incoming, "outgoing": outgoing}


@friends_bp.post("/friends/requests")
@require_user
def send_request(user):
    data = request.get_json(silent=True)
    username = data.get("username") if isinstance(data, dict) else None
    if not isinstance(username, str) or not username.strip():
        return error("A username is required", 400)

    other = db().users.find_one({"username_lower": username.strip().lower()})
    if other is None:
        return error("No user found with that username", 404)
    if other["_id"] == user["_id"]:
        return error("You can't send a friend request to yourself", 400)

    me, them = str(user["_id"]), str(other["_id"])
    existing = friendship_between(me, them)
    if existing is not None:
        status = status_for(me, them, existing)
        if status == "friends":
            return error("You are already friends", 409)
        if status == "request_sent":
            return error("You already sent this person a request", 409)
        return error("This person already sent you a request. Accept it instead.", 409)

    friendship = {
        "pair": pair_key(me, them),
        "requester_id": me,
        "recipient_id": them,
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
    }
    friendship["_id"] = db().friendships.insert_one(friendship).inserted_id
    return serialize_request(friendship, other), 201


def pending_request_for(user, request_id):
    """A pending request that was sent TO this user."""
    object_id = to_object_id(request_id)
    if object_id is None:
        return None
    return db().friendships.find_one({
        "_id": object_id,
        "recipient_id": str(user["_id"]),
        "status": "pending",
    })


@friends_bp.post("/friends/requests/<request_id>/accept")
@require_user
def accept_request(user, request_id):
    friendship = pending_request_for(user, request_id)
    if friendship is None:
        return error("Friend request not found", 404)
    db().friendships.update_one(
        {"_id": friendship["_id"]},
        {"$set": {"status": "accepted", "accepted_at": datetime.now(timezone.utc)}},
    )
    requester = db().users.find_one({"_id": to_object_id(friendship["requester_id"])})
    if requester is None:
        return error("That user no longer exists", 404)
    return public_user(requester)


@friends_bp.post("/friends/requests/<request_id>/decline")
@require_user
def decline_request(user, request_id):
    friendship = pending_request_for(user, request_id)
    if friendship is None:
        return error("Friend request not found", 404)
    db().friendships.delete_one({"_id": friendship["_id"]})
    return {"status": "declined"}


@friends_bp.delete("/friends/requests/<request_id>")
@require_user
def cancel_request(user, request_id):
    object_id = to_object_id(request_id)
    result = db().friendships.delete_one({
        "_id": object_id,
        "requester_id": str(user["_id"]),
        "status": "pending",
    }) if object_id else None
    if result is None or result.deleted_count == 0:
        return error("Friend request not found", 404)
    return {"status": "cancelled"}


@friends_bp.delete("/friends/<friend_id>")
@require_user
def remove_friend(user, friend_id):
    result = db().friendships.delete_one({
        "pair": pair_key(str(user["_id"]), friend_id),
        "status": "accepted",
    })
    if result.deleted_count == 0:
        return error("Friend not found", 404)
    return {"status": "removed"}


def serialize_pet(pet):
    data = {key: value for key, value in pet.items() if key not in ("_id", "owner_id")}
    for key, value in data.items():
        if isinstance(value, (ObjectId, datetime)):
            data[key] = str(value)
    return {"id": str(pet["_id"]), **data}


@friends_bp.get("/friends/<friend_id>")
@require_user
def friend_profile(user, friend_id):
    friendship = db().friendships.find_one({
        "pair": pair_key(str(user["_id"]), friend_id),
        "status": "accepted",
    })
    friend = db().users.find_one({"_id": to_object_id(friend_id)}) if friendship else None
    if friend is None:
        return error("Friend not found", 404)

    projects = []
    for project in db().projects.find({"member_ids": friend_id}).sort("due_date", 1):
        tasks = project.get("tasks", [])
        done = sum(1 for task in tasks if task.get("completed"))
        projects.append({
            "id": str(project["_id"]),
            "title": project["title"],
            "due_date": project.get("due_date"),
            "completed": project.get("completed", False),
            "tasks_done": done,
            "tasks_total": len(tasks),
        })

    pets = [serialize_pet(p) for p in db().pets.find({"owner_id": friend_id})]
    return {
        **public_user(friend),
        "bio": friend.get("bio") or "",
        "photo": friend.get("photo"),
        "friends_since": (friendship.get("accepted_at") or friendship["created_at"]).isoformat(),
        "projects": projects,
        "pets": pets,
    }
