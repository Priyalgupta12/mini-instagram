#!/usr/bin/env python3
"""Seed the Mini Instagram SQLite database using the standard library.

This script is intentionally independent of Node dependencies. Run it from
any directory: python3 backend/scripts/seed.py
"""

import argparse
import random
import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
DATABASE_PATH = BACKEND_DIR / "database" / "instagram.db"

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
    "A beautiful moment worth keeping.",
    "Exploring somewhere new today.",
    "Good light, good company.",
    "Small moments make the best stories.",
    "A little inspiration for your feed.",
]


def initialize(connection: sqlite3.Connection) -> None:
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            image_url TEXT NOT NULL,
            caption TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS follows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            follower_id INTEGER NOT NULL,
            following_id INTEGER NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(follower_id, following_id)
        );
        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            post_id INTEGER NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, post_id)
        );
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            post_id INTEGER NOT NULL,
            comment TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
        );
    """)


def password_placeholder() -> str:
    # bcrypt-compatible hashes are not required for demo accounts; this is a
    # deliberate placeholder that Node's bcryptjs login should replace when a
    # real account is created.
    return "$2a$10$placeholder.SeedAccountsNeedReset."


def seed(connection: sqlite3.Connection, count: int) -> None:
    connection.execute("PRAGMA foreign_keys = ON")
    initialize(connection)
    connection.executescript("""
        DELETE FROM comments;
        DELETE FROM likes;
        DELETE FROM follows;
        DELETE FROM posts;
        DELETE FROM users;
    """)

    user_ids = []
    for username, email in USERS:
        cursor = connection.execute(
            "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
            (username, email, password_placeholder()),
        )
        user_ids.append(cursor.lastrowid)

    post_ids = []
    for index, user_id in enumerate(user_ids):
        for post_index in range(count):
            image_number = (index * 100) + post_index + 1
            image_url = f"https://picsum.photos/800/800?random={image_number}"
            cursor = connection.execute(
                "INSERT INTO posts (user_id, image_url, caption) VALUES (?, ?, ?)",
                (user_id, image_url, random.choice(CAPTIONS)),
            )
            post_ids.append(cursor.lastrowid)

    for follower_id in user_ids:
        candidates = [uid for uid in user_ids if uid != follower_id]
        for following_id in random.sample(candidates, k=min(3, len(candidates))):
            connection.execute(
                "INSERT OR IGNORE INTO follows (follower_id, following_id) VALUES (?, ?)",
                (follower_id, following_id),
            )

    for post_id in post_ids:
        owner = connection.execute("SELECT user_id FROM posts WHERE id = ?", (post_id,)).fetchone()[0]
        likers = [uid for uid in user_ids if uid != owner]
        for user_id in random.sample(likers, k=min(random.randint(2, 5), len(likers))):
            connection.execute(
                "INSERT OR IGNORE INTO likes (user_id, post_id) VALUES (?, ?)",
                (user_id, post_id),
            )
        for user_id in random.sample(likers, k=min(random.randint(0, 3), len(likers))):
            connection.execute(
                "INSERT INTO comments (user_id, post_id, comment) VALUES (?, ?, ?)",
                (user_id, post_id, random.choice(["Love this!", "Great moment!", "Beautiful!", "Amazing shot!"])),
            )

    connection.commit()
    print(f"Seeded {len(user_ids)} users and {len(post_ids)} posts in {DATABASE_PATH}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the Mini Instagram SQLite database")
    parser.add_argument("--posts-per-user", "-p", type=int, default=3, help="number of posts per demo user")
    parser.add_argument("--database", type=Path, help="optional alternate SQLite database path")
    args = parser.parse_args()

    if args.posts_per_user < 0:
        parser.error("--posts-per-user must be zero or greater")

    database_path = args.database or DATABASE_PATH
    database_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(database_path) as connection:
        seed(connection, args.posts_per_user)
    return 0


if __name__ == "__main":
    raise SystemExit(main())
