# Mini Instagram

A lightweight, full-stack photo-sharing app built with React, Express, SQLite, and Python utilities.

## Highlights

- Responsive photo feed with instant like feedback
- Explore, search, profiles, follows, and post comments
- Drag-and-drop photo sharing with a live preview and upload validation
- JWT-based authentication and a local SQLite database
- Python database seeding and image optimization utilities
- Responsive navigation, accessible controls, and a system-aware dark theme

## Requirements

- Node.js 16 or newer and npm
- Python 3.9 or newer
- Pillow for image optimization
- A modern browser

## Run locally

Open two terminals from the project root.

### 1. Start the API

```bash
cd backend
npm install
python3 -m pip install -r requirements.txt
```

Create `backend/.env` (copy `env.example`) and set a unique secret:

```env
PORT=5000
JWT_SECRET=replace-this-with-a-long-random-secret
```

Then start the API:

```bash
npm start
```

The API listens on `http://localhost:5000`. SQLite creates its database automatically; uploaded images are stored in `backend/uploads`.

### 2. Start the React app

In a second terminal:

```bash
cd frontend
npm install
npm start
```

Open `http://localhost:3000`. The development server proxies API requests to port 5000.

## Python utilities

Seed the SQLite database with Python:

```bash
cd backend
npm run seed:python
# or: python3 scripts/seed.py --posts-per-user 5
```

Optimize a photo into a centered 1080×1080 JPEG:

```bash
cd backend
python3 scripts/optimize_images.py ./photo.jpg --output ./photo-optimized.jpg --width 1080 --height 1080 --quality 82
```

Optimize every JPEG, PNG, and WebP image in a directory:

```bash
python3 scripts/optimize_images.py ./uploads --output ./uploads/optimized --width 1080 --height 1080 --quality 82
```

## Optional configuration

- `PORT` changes the backend listening port.
- `JWT_SECRET` should be a long, random value and must be kept private.
- `REACT_APP_API_ORIGIN` sets the origin used to display uploaded images when the API is hosted somewhere other than `http://localhost:5000`.

## Useful commands

| Directory | Command | Purpose |
| --- | --- | --- |
| `backend` | `npm start` | Start the API server |
| `backend` | `npm run dev` | Start the API with automatic restarts |
| `backend` | `npm run seed` | Load sample data with Node.js |
| `backend` | `npm run seed:python` | Load sample data with Python |
| `backend` | `npm run images:optimize -- <source>` | Optimize image(s) with Python |
| `frontend` | `npm start` | Run the React development server |
| `frontend` | `npm run build` | Create a production build |

## Notes

This project is intended for local development and learning. Before deploying publicly, configure production-grade secret management, CORS allowlists, persistent media storage, HTTPS, and appropriate upload/content moderation controls.
