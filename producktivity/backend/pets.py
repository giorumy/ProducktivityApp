"""Pet routes: every user can adopt a duck companion that grows as they earn points.

  GET   /api/pets/me                -> { pet: {...} | null }   (null until the user adopts a duck)
  POST  /api/pets  { name, color }  -> the new pet (409 if the user already has one)
  PATCH /api/pets/me { name?, color?, points? } -> the updated pet

A pet is one document in the "pets" collection:
  { owner_id, type, name, color, points, level, mood, last_points_at, created_at, updated_at }
"owner_id" is the user's id as a string, like every other id in the app, which is what
friends.py uses to list a friend's pets on their profile.

"points" is the most points the owner has ever had, so a pet never loses a level when a
task is unchecked or deleted. "level" and "mood" are saved on the document too, so friends
see them without any extra work.
"""

from datetime import datetime, timedelta, timezone
from math import isqrt

from flask import Blueprint, request

from friends import db, error, require_user

pets_bp = Blueprint("pets", __name__, url_prefix="/api")

PET_TYPE = "duck"
# Keep these keys in sync with src/pets/colors.ts
COLORS = ("yellow", "white", "orange", "pink", "lavender", "blue", "mint", "gray")
DEFAULT_COLOR = "yellow"
NAME_MAX = 20
POINTS_MAX = 1_000_000

# Level 1 starts at 0 points, level 2 at 25, level 3 at 100, level 4 at 225 ...
POINTS_UNIT = 25


def level_for_points(points):
    return isqrt(points // POINTS_UNIT) + 1


def level_start(level):
    return POINTS_UNIT * (level - 1) ** 2


def mood_for(last_points_at, now=None):
    """Happy while the owner keeps earning points, sadder the longer they stay away."""
    now = now or datetime.now(timezone.utc)
    if last_points_at is None:
        return "sad"
    if last_points_at.tzinfo is None:
        last_points_at = last_points_at.replace(tzinfo=timezone.utc)
    idle = now - last_points_at
    if idle < timedelta(days=1):
        return "happy"
    if idle < timedelta(days=3):
        return "content"
    if idle < timedelta(days=7):
        return "sleepy"
    return "sad"


def serialize(pet):
    level = pet["level"]
    return {
        "id": str(pet["_id"]),
        "type": pet["type"],
        "name": pet["name"],
        "color": pet["color"],
        "points": pet["points"],
        "level": level,
        "mood": pet["mood"],
        "level_start": level_start(level),
        "next_level_at": level_start(level + 1),
    }


def clean_name(value):
    if not isinstance(value, str) or not value.strip():
        return None, "Give your duck a name"
    name = value.strip()
    if len(name) > NAME_MAX:
        return None, f"A duck's name must be {NAME_MAX} characters or fewer"
    return name, None


def clean_color(value):
    if value not in COLORS:
        return None, "Pick one of the available colors"
    return value, None


def clean_points(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > POINTS_MAX:
        return None, "points must be a whole number of 0 or more"
    return value, None


def request_object():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


@pets_bp.get("/pets/me")
@require_user
def my_pet(user):
    pet = db().pets.find_one({"owner_id": str(user["_id"])})
    if pet is None:
        return {"pet": None}
    # The mood fades with time, so refresh it whenever the owner looks at their duck
    mood = mood_for(pet.get("last_points_at"))
    if mood != pet["mood"]:
        db().pets.update_one({"_id": pet["_id"]}, {"$set": {"mood": mood}})
        pet["mood"] = mood
    return {"pet": serialize(pet)}


@pets_bp.post("/pets")
@require_user
def adopt_pet(user):
    data = request_object()
    if data is None:
        return error("A JSON object is required", 400)
    name, problem = clean_name(data.get("name"))
    if problem:
        return error(problem, 400)
    color, problem = clean_color(data.get("color", DEFAULT_COLOR))
    if problem:
        return error(problem, 400)
    points, problem = clean_points(data.get("points", 0))
    if problem:
        return error(problem, 400)

    now = datetime.now(timezone.utc)
    pet = {
        "owner_id": str(user["_id"]),
        "type": PET_TYPE,
        "name": name,
        "color": color,
        "points": points,
        "level": level_for_points(points),
        "mood": "happy",
        "last_points_at": now,
        "created_at": now,
        "updated_at": now,
    }
    # Insert only if this user has no pet yet, so two quick requests can't make two ducks
    fields = {key: value for key, value in pet.items() if key != "owner_id"}
    result = db().pets.update_one({"owner_id": pet["owner_id"]}, {"$setOnInsert": fields}, upsert=True)
    if result.upserted_id is None:
        return error("You already have a duck", 409)
    pet["_id"] = result.upserted_id
    return serialize(pet), 201


@pets_bp.patch("/pets/me")
@require_user
def update_pet(user):
    pet = db().pets.find_one({"owner_id": str(user["_id"])})
    if pet is None:
        return error("You don't have a duck yet", 404)
    data = request_object()
    if data is None:
        return error("A JSON object is required", 400)

    update = {}
    if "name" in data:
        update["name"], problem = clean_name(data["name"])
        if problem:
            return error(problem, 400)
    if "color" in data:
        update["color"], problem = clean_color(data["color"])
        if problem:
            return error(problem, 400)
    if "points" in data:
        points, problem = clean_points(data["points"])
        if problem:
            return error(problem, 400)
        if points > pet["points"]:
            update["points"] = points
            update["level"] = level_for_points(points)
            update["last_points_at"] = datetime.now(timezone.utc)
    if not data:
        return error("A pet field is required", 400)

    pet.update(update)
    pet["mood"] = mood_for(pet.get("last_points_at"))
    update["mood"] = pet["mood"]
    update["updated_at"] = datetime.now(timezone.utc)
    db().pets.update_one({"_id": pet["_id"]}, {"$set": update})
    return serialize(pet)
