"""Flask API for Mini Instagram; keeps the existing React API contract."""

from __future__ import annotations

import os
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable

import bcrypt
import jwt
from flask import Flask, current_app, g, jsonify, request, send_from_directory
from flask_cors import CORS
from PIL import Image, ImageOps, UnidentifiedImageError

from database import DATABASE_PATH, initialize_database

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._]{3,30}$")
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}
MAX_CAPTION_LENGTH = 500
MAX_COMMENT_LENGTH = 500


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY", "local-development-only"),
        JWT_SECRET=os.environ.get("JWT_SECRET", "local-development-jwt-secret-change-me"),
        DATABASE=str(DATABASE_PATH),
        UPLOAD_FOLDER=str(Path(__file__).resolve().parent / "uploads"),
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        JWT_TTL_DAYS=7,
    )
    if test_config:
        app.config.update(test_config)

    origins = os.environ.get("CORS_ORIGINS", "*").split(",")
    CORS(app, resources={r"/api/*": {"origins": [origin.strip() for origin in origins]}})
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    initialize_database(app.config["DATABASE"])

    @app.teardown_appcontext
    def close_database(_error: BaseException | None = None) -> None:
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    @app.errorhandler(413)
    def request_too_large(_error: Exception):
        return jsonify(error="Image is too large; maximum upload size is 10 MB"), 413

    @app.errorhandler(404)
    def route_not_found(_error: Exception):
        if request.path.startswith("/api/"):
            return jsonify(error="Resource not found"), 404
        return "Not found", 404

    @app.get("/api/health")
    def health():
        return jsonify(status="ok", service="mini-instagram-api")

    @app.post("/api/auth/signup")
    def signup():
        payload = json_payload()
        username = str(payload.get("username", "")).strip()
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        if not username or not email or not password:
            return jsonify(error="All fields are required"), 400
        if not USERNAME_PATTERN.fullmatch(username):
            return jsonify(error="Username must be 3–30 characters using letters, numbers, dots, or underscores"), 400
        if len(password) < 8:
            return jsonify(error="Password must be at least 8 characters"), 400
        if len(password) > 72:
            return jsonify(error="Password must be 72 characters or fewer"), 400
        if "@" not in email or len(email) > 254:
            return jsonify(error="Please enter a valid email address"), 400

        try:
            encoded = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")
            cursor = db().execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                (username, email, encoded),
            )
            db().commit()
        except sqlite3.IntegrityError:
            db().rollback()
            return jsonify(error="Username or email already exists"), 409
        user = {"id": cursor.lastrowid, "username": username, "email": email}
        return jsonify(message="User created successfully", token=make_token(user), user=user), 201

    @app.post("/api/auth/login")
    def login():
        payload = json_payload()
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        if not email or not password:
            return jsonify(error="Email and password are required"), 400
        user = db().execute("SELECT id, username, email, password FROM users WHERE lower(email) = ?", (email,)).fetchone()
        if not user or not verify_password(password, user["password"]):
            return jsonify(error="Invalid credentials"), 401
        public_user = {"id": user["id"], "username": user["username"], "email": user["email"]}
        return jsonify(message="Login successful", token=make_token(public_user), user=public_user)

    @app.get("/api/feed")
    @authenticated
    def feed():
        user_id = g.user["userId"]
        posts = db().execute(
            """SELECT p.*, u.username, u.id AS user_id,
                      (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likesCount,
                      EXISTS(SELECT 1 FROM likes l WHERE l.user_id = ? AND l.post_id = p.id) AS isLiked,
                      (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS commentsCount
               FROM posts p JOIN users u ON u.id = p.user_id
               WHERE p.user_id = ? OR p.user_id IN
                    (SELECT following_id FROM follows WHERE follower_id = ?)
               ORDER BY p.created_at DESC, p.id DESC LIMIT 100""",
            (user_id, user_id, user_id),
        ).fetchall()
        return jsonify(posts=attach_recent_comments(posts))

    @app.post("/api/posts")
    @authenticated
    def create_post():
        upload = request.files.get("image")
        if upload is None or not upload.filename:
            return jsonify(error="Image is required"), 400
        caption = request.form.get("caption", "").strip()
        if len(caption) > MAX_CAPTION_LENGTH:
            return jsonify(error=f"Caption must be {MAX_CAPTION_LENGTH} characters or fewer"), 400

        filename = f"{uuid.uuid4().hex}.webp"
        output_path = Path(current_app.config["UPLOAD_FOLDER"]) / filename
        try:
            with Image.open(upload.stream) as image:
                if image.format not in ALLOWED_IMAGE_FORMATS:
                    return jsonify(error="Only JPEG, PNG, GIF, and WebP images are allowed"), 400
                if getattr(image, "is_animated", False):
                    image.seek(0)
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                image.save(output_path, "WEBP", quality=84, method=6)
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            return jsonify(error="The uploaded file is not a valid image"), 400

        image_url = f"/uploads/{filename}"
        try:
            cursor = db().execute(
                "INSERT INTO posts (user_id, image_url, caption) VALUES (?, ?, ?)",
                (g.user["userId"], image_url, caption),
            )
            db().commit()
        except sqlite3.Error:
            db().rollback()
            output_path.unlink(missing_ok=True)
            current_app.logger.exception("Unable to save uploaded post")
            return jsonify(error="Internal server error"), 500
        post = db().execute("SELECT * FROM posts WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return jsonify(message="Post created successfully", post=dict(post)), 201

    @app.get("/api/posts/<int:post_id>")
    @authenticated
    def get_post(post_id: int):
        post = post_details(post_id, g.user["userId"])
        if post is None:
            return jsonify(error="Post not found"), 404
        comments = db().execute(
            """SELECT c.id, c.user_id, c.post_id, c.comment, c.created_at, u.username
               FROM comments c JOIN users u ON u.id = c.user_id
               WHERE c.post_id = ? ORDER BY c.created_at ASC, c.id ASC""",
            (post_id,),
        ).fetchall()
        post["comments"] = [dict(comment) for comment in comments]
        return jsonify(post=post)

    @app.post("/api/posts/<int:post_id>/like")
    @authenticated
    def like_post(post_id: int):
        if not post_exists(post_id):
            return jsonify(error="Post not found"), 404
        try:
            db().execute("INSERT INTO likes (user_id, post_id) VALUES (?, ?)", (g.user["userId"], post_id))
            db().commit()
        except sqlite3.IntegrityError:
            db().rollback()
            return jsonify(error="Post already liked"), 400
        return jsonify(message="Post liked successfully")

    @app.post("/api/posts/<int:post_id>/unlike")
    @authenticated
    def unlike_post(post_id: int):
        if not post_exists(post_id):
            return jsonify(error="Post not found"), 404
        cursor = db().execute("DELETE FROM likes WHERE user_id = ? AND post_id = ?", (g.user["userId"], post_id))
        db().commit()
        if cursor.rowcount == 0:
            return jsonify(error="Post not liked"), 400
        return jsonify(message="Post unliked successfully")

    @app.post("/api/posts/<int:post_id>/comment")
    @authenticated
    def add_comment(post_id: int):
        payload = json_payload()
        comment = str(payload.get("comment", "")).strip()
        if not comment:
            return jsonify(error="Comment text is required"), 400
        if len(comment) > MAX_COMMENT_LENGTH:
            return jsonify(error=f"Comment must be {MAX_COMMENT_LENGTH} characters or fewer"), 400
        if not post_exists(post_id):
            return jsonify(error="Post not found"), 404
        cursor = db().execute(
            "INSERT INTO comments (user_id, post_id, comment) VALUES (?, ?, ?)",
            (g.user["userId"], post_id, comment),
        )
        db().commit()
        result = db().execute(
            "SELECT c.*, u.username FROM comments c JOIN users u ON u.id = c.user_id WHERE c.id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return jsonify(message="Comment added successfully", comment=dict(result)), 201

    @app.get("/api/users/<int:user_id>")
    @authenticated
    def get_user(user_id: int):
        user = db().execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            return jsonify(error="User not found"), 404
        viewer_id = g.user["userId"]
        details = dict(user)
        details["followerCount"] = db().execute(
            "SELECT COUNT(*) FROM follows WHERE following_id = ?", (user_id,)
        ).fetchone()[0]
        details["followingCount"] = db().execute(
            "SELECT COUNT(*) FROM follows WHERE follower_id = ?", (user_id,)
        ).fetchone()[0]
        if viewer_id == user_id:
            details["isFollowing"] = None
        else:
            details["isFollowing"] = bool(db().execute(
                "SELECT 1 FROM follows WHERE follower_id = ? AND following_id = ?", (viewer_id, user_id)
            ).fetchone())
        posts = db().execute(
            "SELECT * FROM posts WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,)
        ).fetchall()
        return jsonify(user=details, posts=[dict(post) for post in posts])

    @app.post("/api/users/<int:user_id>/follow")
    @authenticated
    def follow_user(user_id: int):
        viewer_id = g.user["userId"]
        if viewer_id == user_id:
            return jsonify(error="Cannot follow yourself"), 400
        if not user_exists(user_id):
            return jsonify(error="User not found"), 404
        try:
            db().execute("INSERT INTO follows (follower_id, following_id) VALUES (?, ?)", (viewer_id, user_id))
            db().commit()
        except sqlite3.IntegrityError:
            db().rollback()
            return jsonify(error="Already following this user"), 400
        return jsonify(message="Successfully followed user")

    @app.post("/api/users/<int:user_id>/unfollow")
    @authenticated
    def unfollow_user(user_id: int):
        cursor = db().execute(
            "DELETE FROM follows WHERE follower_id = ? AND following_id = ?", (g.user["userId"], user_id)
        )
        db().commit()
        if cursor.rowcount == 0:
            return jsonify(error="Not following this user"), 400
        return jsonify(message="Successfully unfollowed user")

    @app.get("/api/explore/posts")
    @authenticated
    def explore_posts():
        viewer_id = g.user["userId"]
        rows = db().execute(
            """SELECT p.*, u.username, u.id AS user_id,
                      (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likesCount,
                      EXISTS(SELECT 1 FROM likes l WHERE l.user_id = ? AND l.post_id = p.id) AS isLiked,
                      (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS commentsCount
               FROM posts p JOIN users u ON u.id = p.user_id
               ORDER BY RANDOM() LIMIT 100""",
            (viewer_id,),
        ).fetchall()
        return jsonify(posts=[normalize_post(row) for row in rows])

    @app.get("/api/explore/search")
    @authenticated
    def search():
        query = request.args.get("q", "").strip()
        if not query:
            return jsonify(users=[], posts=[])
        term = f"%{escape_like(query)}%"
        viewer_id = g.user["userId"]
        users = db().execute(
            """SELECT u.id, u.username, u.email, u.created_at,
                      (SELECT COUNT(*) FROM follows f WHERE f.following_id = u.id) AS followerCount,
                      EXISTS(SELECT 1 FROM follows f WHERE f.follower_id = ? AND f.following_id = u.id) AS isFollowing
               FROM users u WHERE (u.username LIKE ? ESCAPE '\\' OR u.email LIKE ? ESCAPE '\\')
                 AND u.id != ? ORDER BY u.username LIMIT 20""",
            (viewer_id, term, term, viewer_id),
        ).fetchall()
        posts = db().execute(
            """SELECT p.*, u.username, u.id AS user_id,
                      (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likesCount,
                      EXISTS(SELECT 1 FROM likes l WHERE l.user_id = ? AND l.post_id = p.id) AS isLiked,
                      (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS commentsCount
               FROM posts p JOIN users u ON u.id = p.user_id
               WHERE p.caption LIKE ? ESCAPE '\\' OR u.username LIKE ? ESCAPE '\\'
               ORDER BY p.created_at DESC LIMIT 20""",
            (viewer_id, term, term),
        ).fetchall()
        return jsonify(users=[normalize_user(row) for row in users], posts=[normalize_post(row) for row in posts])

    @app.get("/api/explore/suggestions")
    @authenticated
    def suggestions():
        viewer_id = g.user["userId"]
        users = db().execute(
            """SELECT u.id, u.username, u.email,
                      (SELECT COUNT(*) FROM follows f WHERE f.following_id = u.id) AS followerCount,
                      (SELECT mutual.username FROM follows mine
                       JOIN follows mutual_link ON mutual_link.follower_id = mine.follower_id
                       JOIN users mutual ON mutual.id = mutual_link.follower_id
                       WHERE mine.following_id = u.id AND mutual_link.following_id = ?
                         AND mine.follower_id != ? LIMIT 1) AS mutualFollower
               FROM users u WHERE u.id != ?
                 AND NOT EXISTS (SELECT 1 FROM follows f WHERE f.follower_id = ? AND f.following_id = u.id)
               ORDER BY RANDOM() LIMIT 5""",
            (viewer_id, viewer_id, viewer_id, viewer_id),
        ).fetchall()
        return jsonify(suggestions=[dict(user) for user in users])

    @app.get("/uploads/<path:filename>")
    def uploaded_image(filename: str):
        return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename, max_age=86400)

    return app


def db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(current_app.config["DATABASE"])
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        g.db = connection
    return g.db


def json_payload() -> dict[str, Any]:
    value = request.get_json(silent=True)
    return value if isinstance(value, dict) else {}


def make_token(user: dict[str, Any]) -> str:
    expiry = datetime.now(timezone.utc) + timedelta(days=current_app.config["JWT_TTL_DAYS"])
    return jwt.encode(
        {"userId": user["id"], "username": user["username"], "exp": expiry},
        current_app.config["JWT_SECRET"],
        algorithm="HS256",
    )


def authenticated(view: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any):
        header = request.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return jsonify(error="Access token required"), 401
        try:
            g.user = jwt.decode(token, current_app.config["JWT_SECRET"], algorithms=["HS256"])
            if not isinstance(g.user.get("userId"), int) or not g.user.get("username"):
                raise jwt.InvalidTokenError("Missing user claims")
        except jwt.ExpiredSignatureError:
            return jsonify(error="Invalid or expired token"), 403
        except jwt.InvalidTokenError:
            return jsonify(error="Invalid or expired token"), 403
        return view(*args, **kwargs)
    return wrapped


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return False


def post_exists(post_id: int) -> bool:
    return db().execute("SELECT 1 FROM posts WHERE id = ?", (post_id,)).fetchone() is not None


def user_exists(user_id: int) -> bool:
    return db().execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is not None


def normalize_post(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    if "isLiked" in result:
        result["isLiked"] = bool(result["isLiked"])
    return result


def normalize_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    if "isFollowing" in result:
        result["isFollowing"] = bool(result["isFollowing"])
    return result


def attach_recent_comments(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    result = [normalize_post(row) for row in rows]
    if not result:
        return result
    placeholders = ",".join("?" for _ in result)
    comments = db().execute(
        f"""SELECT id, post_id, user_id, comment, created_at, username FROM (
                 SELECT c.id, c.post_id, c.user_id, c.comment, c.created_at, u.username,
                        ROW_NUMBER() OVER (PARTITION BY c.post_id ORDER BY c.created_at DESC, c.id DESC) AS position
                 FROM comments c JOIN users u ON u.id = c.user_id
                 WHERE c.post_id IN ({placeholders})
             ) WHERE position <= 2 ORDER BY post_id, created_at ASC, id ASC""",
        tuple(post["id"] for post in result),
    ).fetchall()
    by_post: dict[int, list[dict[str, Any]]] = {}
    for comment in comments:
        by_post.setdefault(comment["post_id"], []).append(dict(comment))
    for post in result:
        post["recentComments"] = by_post.get(post["id"], [])
    return result


def post_details(post_id: int, viewer_id: int) -> dict[str, Any] | None:
    row = db().execute(
        """SELECT p.*, u.username, u.id AS user_id,
                  (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likesCount,
                  EXISTS(SELECT 1 FROM likes l WHERE l.user_id = ? AND l.post_id = p.id) AS isLiked,
                  (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS commentsCount
           FROM posts p JOIN users u ON u.id = p.user_id WHERE p.id = ?""",
        (viewer_id, post_id),
    ).fetchone()
    return normalize_post(row) if row else None


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0").lower() in {"1", "true", "yes"}
    app.run(host="0.0.0.0", port=port, debug=debug)
