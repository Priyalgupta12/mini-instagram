# Mini Instagram

A full-stack photo-sharing app with a React frontend and a **Python Flask API** backed by SQLite. Python handles authentication, social interactions, feed/search APIs, safe image uploads, image optimization, and sample data.

## Stack

- React 18 frontend
- Python 3.9+ / Flask REST API
- SQLite with indexed queries and foreign-key enforcement
- Pillow image validation, orientation correction, resizing, and WebP conversion
- JWT authentication compatible with the existing React client

## Run locally

### 1. Install Python dependencies and start the API

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
python -m pip install -r requirements.txt
cp env.example .env
```

Set a private, random `JWT_SECRET` and `FLASK_SECRET_KEY` in `.env`, then run:

```bash
python app.py
```

The API listens on `http://localhost:5000`. The SQLite database is created automatically. The existing React app proxies `/api` requests to this port.

### 2. Start the frontend

In another terminal:

```bash
cd frontend
npm install
npm start
```

Open `http://localhost:3000`.

## Python utilities

Seed a demo database without deleting existing data:

```bash
cd backend
python scripts/seed.py --posts-per-user 3
```

Seed scripts create seven demo accounts (`alice@example.com`, `bob@example.com`, and so on) with the shared demo password `password123`. Add `--reset` only when you intentionally want to erase the local database contents first. Use a disposable development database; never run destructive seeding against real user data.

Optimize one image or a directory of photos:

```bash
python scripts/optimize_images.py ./photo.jpg --width 1080 --height 1080 --quality 82
python scripts/optimize_images.py ./photos --output ./photos/optimized
```

Uploads are validated and converted to optimized WebP automatically by the Flask API. The CLI optimizer is useful for preparing existing assets in bulk.

## Environment variables

- `PORT`: API port (default `5000`)
- `JWT_SECRET`: signing key for API access tokens; set a long random value
- `FLASK_SECRET_KEY`: Flask secret key
- `CORS_ORIGINS`: comma-separated allowed frontend origins (default `http://localhost:3000` when using the example configuration)
- `DATABASE_PATH`: optional SQLite database path

## API

- `POST /api/auth/signup`, `POST /api/auth/login`
- `GET /api/feed`
- `POST /api/posts`, `GET /api/posts/<id>`
- `POST /api/posts/<id>/like`, `/unlike`, `/comment`
- `GET /api/users/<id>`, `POST /api/users/<id>/follow`, `/unfollow`
- `GET /api/explore/posts`, `/search?q=...`, `/suggestions`
- `GET /api/health`

## Tests

```bash
cd backend
python -m unittest discover -s tests -v
```

This is a learning project. Before public deployment, configure HTTPS, production secrets, a strict CORS allowlist, persistent media storage, request limits, and moderation controls.
