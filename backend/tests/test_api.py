"""Integration tests for the Flask API contract and core social flows."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

import bcrypt
from PIL import Image

from app import create_app
from database import initialize_database


class ApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.database_path = root / "test.sqlite3"
        self.upload_path = root / "uploads"
        initialize_database(self.database_path)
        self.app = create_app({
            "TESTING": True,
            "DATABASE": str(self.database_path),
            "UPLOAD_FOLDER": str(self.upload_path),
            "JWT_SECRET": "unit-test-secret",
            "MAX_CONTENT_LENGTH": 1024 * 1024,
        })
        self.client = self.app.test_client()
        with self.app.app_context():
            from flask import g
            connection = __import__("app").db()
            password_hash = bcrypt.hashpw(b"password123", bcrypt.gensalt()).decode("ascii")
            connection.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                ("test_user", "test@example.com", password_hash),
            )
            connection.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                ("friend_user", "friend@example.com", password_hash),
            )
            connection.commit()
            g.pop("db").close()
        response = self.client.post("/api/auth/login", json={"email": "test@example.com", "password": "password123"})
        self.assertEqual(response.status_code, 200)
        self.token = response.json["token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_health_is_public(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "ok")

    def test_protected_routes_require_bearer_token(self) -> None:
        self.assertEqual(self.client.get("/api/feed").status_code, 401)
        self.assertEqual(self.client.get("/api/explore/posts").status_code, 401)

    def test_signup_validation_and_duplicate_email(self) -> None:
        invalid = self.client.post("/api/auth/signup", json={"username": "ab", "email": "new@example.com", "password": "short"})
        self.assertEqual(invalid.status_code, 400)
        valid = self.client.post("/api/auth/signup", json={"username": "new_user", "email": "new@example.com", "password": "password123"})
        self.assertEqual(valid.status_code, 201)
        self.assertIn("userId", __import__("jwt").decode(valid.json["token"], options={"verify_signature": False}))
        duplicate = self.client.post("/api/auth/signup", json={"username": "other_user", "email": "new@example.com", "password": "password123"})
        self.assertEqual(duplicate.status_code, 409)

    def create_post(self, caption: str = "test moment") -> dict:
        image_bytes = io.BytesIO()
        Image.new("RGB", (40, 30), color=(200, 80, 60)).save(image_bytes, format="JPEG")
        image_bytes.seek(0)
        response = self.client.post(
            "/api/posts", headers=self.headers,
            data={"caption": caption, "image": (image_bytes, "moment.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 201, response.json)
        return response.json["post"]

    def test_upload_converts_image_to_webp_and_serves_it(self) -> None:
        post = self.create_post()
        self.assertTrue(post["image_url"].endswith(".webp"))
        image_response = self.client.get(post["image_url"])
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(image_response.mimetype, "image/webp")

    def test_rejects_non_image_upload(self) -> None:
        response = self.client.post(
            "/api/posts", headers=self.headers,
            data={"caption": "no", "image": (io.BytesIO(b"not an image"), "file.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)

    def test_like_unlike_and_comment_round_trip(self) -> None:
        post = self.create_post()
        post_id = post["id"]
        liked = self.client.post(f"/api/posts/{post_id}/like", headers=self.headers)
        self.assertEqual(liked.status_code, 200)
        duplicate = self.client.post(f"/api/posts/{post_id}/like", headers=self.headers)
        self.assertEqual(duplicate.status_code, 400)
        comment = self.client.post(f"/api/posts/{post_id}/comment", headers=self.headers, json={"comment": "Lovely"})
        self.assertEqual(comment.status_code, 201)
        detail = self.client.get(f"/api/posts/{post_id}", headers=self.headers)
        self.assertEqual(detail.json["post"]["likesCount"], 1)
        self.assertTrue(detail.json["post"]["isLiked"])
        self.assertEqual(detail.json["post"]["comments"][0]["comment"], "Lovely")
        unliked = self.client.post(f"/api/posts/{post_id}/unlike", headers=self.headers)
        self.assertEqual(unliked.status_code, 200)

    def test_follow_profile_feed_and_search(self) -> None:
        friend_token_response = self.client.post("/api/auth/login", json={"email": "friend@example.com", "password": "password123"})
        friend_token = friend_token_response.json["token"]
        friend_headers = {"Authorization": f"Bearer {friend_token}"}
        friend_post = self.client.post(
            "/api/posts", headers=friend_headers,
            data={"caption": "A searchable sunset", "image": (self.image_file(), "sunset.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(friend_post.status_code, 201)

        followed = self.client.post("/api/users/2/follow", headers=self.headers)
        self.assertEqual(followed.status_code, 200)
        profile = self.client.get("/api/users/2", headers=self.headers)
        self.assertTrue(profile.json["user"]["isFollowing"])
        self.assertEqual(len(profile.json["posts"]), 1)
        feed = self.client.get("/api/feed", headers=self.headers)
        self.assertEqual(len(feed.json["posts"]), 1)
        search = self.client.get("/api/explore/search?q=sunset", headers=self.headers)
        self.assertEqual(len(search.json["posts"]), 1)
        self.assertEqual(search.json["posts"][0]["caption"], "A searchable sunset")

    @staticmethod
    def image_file() -> io.BytesIO:
        buffer = io.BytesIO()
        Image.new("RGB", (40, 30), color=(50, 100, 160)).save(buffer, format="JPEG")
        buffer.seek(0)
        return buffer

    def test_explore_and_suggestions_return_expected_shapes(self) -> None:
        self.create_post()
        explore = self.client.get("/api/explore/posts", headers=self.headers)
        self.assertEqual(explore.status_code, 200)
        self.assertIn("likesCount", explore.json["posts"][0])
        self.assertIn("isLiked", explore.json["posts"][0])
        self.assertEqual(self.client.get("/api/explore/suggestions", headers=self.headers).status_code, 200)

    def test_missing_post_is_not_found(self) -> None:
        response = self.client.get("/api/posts/9999", headers=self.headers)
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
