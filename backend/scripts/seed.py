#!/usr/bin/env python3
"""Seed a local demo database. Existing application data is preserved by default."""

from __future__ import annotations

import argparse
import random
import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import bcrypt
from database import DATABASE_PATH, initialize_database

USERS = [
    ("alice_wonder", "alice@example.com"),
    ("bob_photographer", "bob@example.com"),
    ("charlie_travel", "charlie@example.com"),
    ("diana_fashion", "diana@example.com"),
    ("emma_art", "emma@example.com"),
    ("frank_foodie", "frank@example.com"),
    ("grace_nature", "grace@example.com"),
]
CAPTIONS = [
    "A beautiful moment worth keeping.", "Exploring somewhere new today.",
    "Good light, good company.", "Small moments make the best stories.",
    "A little inspiration for your feed.", "Collecting moments, not things.",
]
COMMENTS = ["Love this!", "Great moment!", "Beautiful!", "Amazing shot!", "Keep sharing!"]


def seed(database_path: Path, posts_per_user: int, reset: bool = False, seed_value: int = 17) -> dict[str, int]:
    """Add predictable demo content. Destructive reset requires an explicit flag."""
    random.seed(seed_value)
    initialize_database(database_path)
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        if reset:
            connection.execute("BEGIN IMMEDIATE")
            for table in ("comments", "likes", "follows", "posts", "users"):
                connection.execute(f"DELETE FROM {table}")
            connection.commit()

        user_ids: list[int] = []
        for username, email in USERS:
            existing = connection.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if existing:
                user_id = existing["id"]
            else:
                # bcrypt hashes are compatible with bcryptjs used by legacy clients.
                password_hash = bcrypt.hashpw(b"password123", bcrypt.gensalt(rounds=12)).decode("ascii")
                cursor = connection.execute(
                    "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                    (username, email, password_hash),
                )
                user_id = cursor.lastrowid
            user_ids.append(user_id)

        post_count = 0
        for index, user_id in enumerate(user_ids):
            current_count = connection.execute("SELECT COUNT(*) FROM posts WHERE user_id = ?", (user_id,)).fetchone()[0]
            for post_index in range(current_count, posts_per_user):
                image_id = index * 100 + post_index + 1
                connection.execute(
                    "INSERT INTO posts (user_id, image_url, caption) VALUES (?, ?, ?)",
                    (user_id, f"https://picsum.photos/800/800?random={image_id}", random.choice(CAPTIONS)),
                )
                post_count += 1

        for follower_id in user_ids:
            others = [candidate for candidate in user_ids if candidate != follower_id]
            for following_id in random.sample(others, min(3, len(others))):
                connection.execute(
                    "INSERT OR IGNORE INTO follows (follower_id, following_id) VALUES (?, ?)",
                    (follower_id, following_id),
                )

        posts = connection.execute("SELECT id, user_id FROM posts").fetchall()
        likes_added = 0
        comments_added = 0
        for post in posts:
            eligible = [user_id for user_id in user_ids if user_id != post["user_id"]]
            for user_id in random.sample(eligible, min(3, len(eligible))):
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO likes (user_id, post_id) VALUES (?, ?)", (user_id, post["id"])
                )
                likes_added += cursor.rowcount
            for user_id in random.sample(eligible, min(2, len(eligible))):
                connection.execute(
                    "INSERT INTO comments (user_id, post_id, comment) VALUES (?, ?, ?)",
                    (user_id, post["id"], random.choice(COMMENTS)),
                )
                comments_added += 1

        connection.commit()
        return {"users": len(user_ids), "posts_added": post_count, "likes_added": likes_added, "comments_added": comments_added}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Add sample accounts and posts to Mini Instagram")
    parser.add_argument("--posts-per-user", type=int, default=3, help="target number of posts for each demo account")
    parser.add_argument("--database", type=Path, default=DATABASE_PATH, help="database path (defaults to the app database)")
    parser.add_argument("--reset", action="store_true", help="WARNING: delete all existing users, posts, likes, and comments first")
    parser.add_argument("--random-seed", type=int, default=17, help="seed for reproducible captions and relationships")
    args = parser.parse_args()
    if args.posts_per_user < 0:
        parser.error("--posts-per-user must be zero or greater")
    summary = seed(args.database, args.posts_per_user, args.reset, args.random_seed)
    print("Demo data ready:", ", ".join(f"{key}={value}" for key, value in summary.items()))
    print("Demo account password: password123")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
