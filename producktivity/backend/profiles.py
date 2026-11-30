"""Profile and account settings for the signed-in user.

  GET   /api/profile                          -> my profile, with stats
  PATCH /api/profile  { display_name?, bio?, avatar_color?, photo? }  -> my updated profile
  PATCH /api/account  { username?, email? }   -> { user } (same shape as login's user)
  POST  /api/account/password  { current_password, new_password }  -> { status: "updated" }

Profile fields live on the user document:
  display_name  shown instead of the username when set (up to 40 characters)
  bio           a short description (up to 160 characters)
  avatar_color  one of AVATAR_COLORS, used behind the initials when there is no photo
  photo         a small image saved as a data URL ("data:image/jpeg;base64,..."), or None

Errors come back as { "error": "...", "field": "<field name>" }, like signup.
"""

import re
from datetime import datetime

from flask import Blueprint, current_app, request
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

from auth import EMAIL_PATTERN, USERNAME_PATTERN, public_user
from friends import require_user

profile_bp = Blueprint("profile", __name__, url_prefix="/api")

DISPLAY_NAME_MAX = 40
BIO_MAX = 160
# The frontend shrinks photos to 256x256 before uploading, which is far below this
PHOTO_MAX_CHARS = 300_000
PHOTO_PATTERN = re.compile(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$")
AVATAR_COLORS = ["#1f5e63", "#2c7c80", "#f2a33a", "#d1603d", "#7a5cc2", "#3f7f3a", "#c2417a", "#4a6fa5"]
DEFAULT_AVATAR_COLOR = AVATAR_COLORS[0]


def db():
    return current_app.config["DB"]


def error(message, status, field=None):
    body = {"error": message}
    if field:
        body["field"] = field
    return body, status


def count_completed_tasks(user_id):
    """Personal tasks plus project tasks assigned to this user that are done."""
    personal = db().tasks.count_documents({"owner_id": user_id, "completed": True})
    assigned = 0
    for project in db().projects.find({"member_ids": user_id}, {"tasks": 1}):
        assigned += sum(
            1 for task in project.get("tasks", [])
            if task.get("assignee_id") == user_id and task.get("completed")
        )
    return personal + assigned


def profile_fields(doc):
    """The profile fields any friend may see."""
    return {
        "display_name": doc.get("display_name") or "",
        "bio": doc.get("bio") or "",
        "avatar_color": doc.get("avatar_color") or DEFAULT_AVATAR_COLOR,
        "photo": doc.get("photo"),
    }


def my_profile(doc):
    user_id = str(doc["_id"])
    created_at = doc.get("created_at")
    return {
        **public_user(doc),
        **profile_fields(doc),
        "created_at": created_at.isoformat() if isinstance(created_at, datetime) else None,
        "stats": {
            "tasks_completed": count_completed_tasks(user_id),
            "friends": db().friendships.count_documents({
                "status": "accepted",
                "$or": [{"requester_id": user_id}, {"recipient_id": user_id}],
            }),
            "projects": db().projects.count_documents({"member_ids": user_id}),
        },
    }


def request_data():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@profile_bp.get("/profile")
@require_user
def get_profile(user):
    return my_profile(user)


@profile_bp.patch("/profile")
@require_user
def update_profile(user):
    data = request_data()
    update = {}

    if "display_name" in data:
        name = data["display_name"]
        if not isinstance(name, str):
            return error("Display name must be text.", 400, "display_name")
        name = " ".join(name.split())
        if len(name) > DISPLAY_NAME_MAX:
            return error(f"Use {DISPLAY_NAME_MAX} characters or fewer.", 400, "display_name")
        update["display_name"] = name

    if "bio" in data:
        bio = data["bio"]
        if not isinstance(bio, str):
            return error("Bio must be text.", 400, "bio")
        bio = bio.strip()
        if len(bio) > BIO_MAX:
            return error(f"Keep your bio to {BIO_MAX} characters or fewer.", 400, "bio")
        update["bio"] = bio

    if "avatar_color" in data:
        if data["avatar_color"] not in AVATAR_COLORS:
            return error("Choose one of the available colors.", 400, "avatar_color")
        update["avatar_color"] = data["avatar_color"]

    if "photo" in data:
        photo = data["photo"]
        if photo is not None:
            if not isinstance(photo, str) or not PHOTO_PATTERN.match(photo):
                return error("Upload a PNG, JPEG or WebP image.", 400, "photo")
            if len(photo) > PHOTO_MAX_CHARS:
                return error("That photo is too large. Try a smaller image.", 400, "photo")
        update["photo"] = photo

    if not update:
        return error("Nothing to update.", 400)

    db().users.update_one({"_id": user["_id"]}, {"$set": update})
    user.update(update)
    return my_profile(user)


@profile_bp.patch("/account")
@require_user
def update_account(user):
    data = request_data()
    update = {}

    if "username" in data:
        username = (data["username"] or "").strip() if isinstance(data["username"], str) else ""
        if not USERNAME_PATTERN.match(username):
            return error("Use 3–20 letters, numbers, or underscores.", 400, "username")
        if username.lower() != user["username_lower"]:
            if db().users.find_one({"username_lower": username.lower()}):
                return error("That username is already taken.", 409, "username")
        update["username"] = username
        update["username_lower"] = username.lower()

    if "email" in data:
        email = (data["email"] or "").strip().lower() if isinstance(data["email"], str) else ""
        if not EMAIL_PATTERN.match(email):
            return error("That doesn't look like an email address.", 400, "email")
        if email != user["email"] and db().users.find_one({"email": email}):
            return error("That email is already registered.", 409, "email")
        update["email"] = email

    if not update:
        return error("Nothing to update.", 400)

    try:
        db().users.update_one({"_id": user["_id"]}, {"$set": update})
    except DuplicateKeyError:
        # Someone else took it at the same moment; the unique index caught it
        return error("That username or email is already taken.", 409)

    user.update(update)
    return {"user": public_user(user)}


@profile_bp.post("/account/password")
@require_user
def change_password(user):
    data = request_data()
    current = data.get("current_password") or ""
    new = data.get("new_password") or ""

    if not isinstance(current, str) or not check_password_hash(user["password_hash"], current):
        return error("Your current password is incorrect.", 400, "current_password")
    if not isinstance(new, str) or len(new) < 8 or not re.search(r"[A-Za-z]", new) or not re.search(r"\d", new):
        return error("Use at least 8 characters with a letter and a number.", 400, "new_password")
    if check_password_hash(user["password_hash"], new):
        return error("Choose a password you haven't used here.", 400, "new_password")

    db().users.update_one({"_id": user["_id"]}, {"$set": {"password_hash": generate_password_hash(new)}})
    return {"status": "updated"}
