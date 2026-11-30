"""Fill the database with dummy data for demos (well over 100 items).

Run from producktivity/backend, with your .env set up:
    python seed.py            # replace old dummy data with fresh dummy data
    python seed.py --remove   # delete the dummy data only

Every dummy document has "seed": True, so this script never touches real accounts.
All dummy users log in with their email (for example maya_lin@example.com)
and the password duckpond123.
"""

import random
import sys
from datetime import date, datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from pets import COLORS, PET_TYPE, level_for_points, mood_for

PASSWORD = "duckpond123"
FIRST = ["maya", "leo", "sofia", "noah", "amara", "lucas", "zara", "ethan", "lina", "omar_b",
         "chloe", "mateo", "aisha", "liam", "nina", "kai", "elena", "jonah", "rosa", "yusuf",
         "ivy", "diego", "hana", "sam", "priya", "theo", "lucia", "felix", "maria", "adam",
         "jade", "ravi", "emma", "tariq", "grace", "hugo", "leila", "max", "nora", "ben"]
LAST = ["lin", "cruz", "patel", "kim", "rossi", "ali", "nguyen", "silva", "brown", "haddad"]
PROJECTS = [
    ("CEN3031 Semester Project", "Build and ship our team web app."),
    ("Calculus II Study Plan", "Cover every chapter before the final."),
    ("Club Website Redesign", "New pages and a cleaner look for the club site."),
    ("Hackathon Prep", "Pick an idea and build a working demo."),
    ("Research Poster", "Collect results and design the poster."),
    ("Spring Internship Hunt", "Apply to 20 internships and prep for interviews."),
    ("Marathon Training", "Train 4 days a week until race day."),
    ("Portfolio Website", "Show my best projects in one place."),
    ("Data Structures Review", "Practice trees, graphs and hashing."),
    ("Intramural Soccer Season", "Schedule practices and track games."),
    ("Mobile App Prototype", "Design screens and test them with users."),
    ("Thesis Literature Review", "Read and summarize 30 papers."),
]
PET_NAMES = ["Quackers", "Waddles", "Puddle", "Biscuit", "Nugget", "Bubbles", "Sunny", "Pip", "Mochi", "Dilly",
             "Pebbles", "Clementine", "Ducky", "Noodle", "Marshmallow", "Pancake", "Squeak", "Toast", "Pudding", "Fluff"]
TASKS = ["Write the outline", "Meet with the team", "Draft the first version", "Review feedback",
         "Fix open issues", "Write tests", "Prepare slides", "Practice the demo", "Read chapter notes",
         "Make a schedule", "Collect data", "Final check before submitting"]


def make_users(rng):
    password_hash = generate_password_hash(PASSWORD)
    now = datetime.now(timezone.utc)
    users = []
    for i, first in enumerate(FIRST):
        username = f"{first}_{LAST[i % len(LAST)]}" if "_" not in first else first
        users.append({
            "username": username,
            "username_lower": username.lower(),
            "email": f"{username.lower()}@example.com",
            "password_hash": password_hash,
            # About 1 in 5 dummy users is a project leader
            "role": "project_leader" if i % 5 == 0 else "member",
            "created_at": now - timedelta(days=rng.randint(5, 90)),
            "seed": True,
        })
    return users


def make_pets(rng, users):
    """One duck per dummy user, so every friend profile has a pet to show."""
    now = datetime.now(timezone.utc)
    pets = []
    for user in users:
        points = rng.randint(0, 700)
        last_points_at = now - timedelta(hours=rng.randint(1, 240))
        pets.append({
            "owner_id": str(user["_id"]),
            "type": PET_TYPE,
            "name": rng.choice(PET_NAMES),
            "color": rng.choice(COLORS),
            "points": points,
            "level": level_for_points(points),
            "mood": mood_for(last_points_at, now),
            "last_points_at": last_points_at,
            "created_at": user["created_at"],
            "updated_at": now,
            "seed": True,
        })
    return pets


def make_projects(rng, users):
    leaders = [u for u in users if u["role"] == "project_leader"]
    members = [u for u in users if u["role"] == "member"]
    start = date(2026, 11, 1)
    projects = []
    for i, (title, description) in enumerate(PROJECTS):
        owner = leaders[i % len(leaders)]
        team = rng.sample(members, rng.randint(4, 8))
        begin = start + timedelta(days=rng.randint(0, 20))
        task_titles = rng.sample(TASKS, rng.randint(4, 7))
        done = rng.randint(0, len(task_titles))
        projects.append({
            "title": title,
            "description": description,
            "owner_id": str(owner["_id"]),
            "member_ids": [str(owner["_id"])] + [str(m["_id"]) for m in team],
            "tasks": [
                {"id": str(rng.getrandbits(96).to_bytes(12, "big").hex()), "title": t, "completed": n < done}
                for n, t in enumerate(task_titles)
            ],
            "start_date": begin.isoformat(),
            "due_date": (begin + timedelta(days=rng.randint(14, 60))).isoformat(),
            "completed": done == len(task_titles),
            "seed": True,
        })
    return projects


def make_friendships(rng, users, accepted=35, pending=15):
    ids = [str(u["_id"]) for u in users]
    pairs = set()
    friendships = []
    now = datetime.now(timezone.utc)
    while len(friendships) < accepted + pending:
        a, b = rng.sample(ids, 2)
        pair = ":".join(sorted([a, b]))
        if pair in pairs:
            continue
        pairs.add(pair)
        created = now - timedelta(days=rng.randint(1, 30))
        doc = {
            "pair": pair,
            "requester_id": a,
            "recipient_id": b,
            "status": "accepted" if len(friendships) < accepted else "pending",
            "created_at": created,
            "seed": True,
        }
        if doc["status"] == "accepted":
            doc["accepted_at"] = created + timedelta(hours=rng.randint(1, 48))
        friendships.append(doc)
    return friendships


def remove_seed_data(db):
    seed_ids = [str(u["_id"]) for u in db.users.find({"seed": True}, {"_id": 1})]
    removed = {
        "friendships": db.friendships.delete_many({
            "$or": [{"seed": True}, {"requester_id": {"$in": seed_ids}}, {"recipient_id": {"$in": seed_ids}}],
        }).deleted_count,
        "projects": db.projects.delete_many({"seed": True}).deleted_count,
        "pets": db.pets.delete_many({"$or": [{"seed": True}, {"owner_id": {"$in": seed_ids}}]}).deleted_count,
        "users": db.users.delete_many({"seed": True}).deleted_count,
    }
    # Take dummy users out of any real projects they were added to
    if seed_ids:
        db.projects.update_many({}, {"$pull": {"member_ids": {"$in": seed_ids}}})
    return removed


def seed(db, rng_seed=42):
    """Replace dummy data with a fresh set. Returns how many items were added."""
    rng = random.Random(rng_seed)
    remove_seed_data(db)

    users = make_users(rng)
    taken = {u["username_lower"] for u in db.users.find({}, {"username_lower": 1})}
    users = [u for u in users if u["username_lower"] not in taken]
    for user, result_id in zip(users, db.users.insert_many(users).inserted_ids):
        user["_id"] = result_id

    projects = make_projects(rng, users)
    db.projects.insert_many(projects)
    friendships = make_friendships(rng, users)
    db.friendships.insert_many(friendships)
    pets = make_pets(rng, users)  # last, so the other dummy data stays exactly as before
    if pets:
        db.pets.insert_many(pets)

    task_count = sum(len(p["tasks"]) for p in projects)
    return {
        "users": len(users),
        "projects": len(projects),
        "project_tasks": task_count,
        "friendships": len(friendships),
        "pets": len(pets),
        "total": len(users) + len(projects) + task_count + len(friendships) + len(pets),
    }


if __name__ == "__main__":
    from db import db as database

    if "--remove" in sys.argv:
        print("Removed dummy data:", remove_seed_data(database))
    else:
        counts = seed(database)
        print("Added dummy data:", counts)
        print(f"Log in as any dummy user, e.g. maya_lin@example.com / {PASSWORD}")
