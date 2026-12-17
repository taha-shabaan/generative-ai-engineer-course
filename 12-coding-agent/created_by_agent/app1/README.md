# Fast Hello World Backend

A high-performance asynchronous REST API powered by **FastAPI** and **Uvicorn**.

## Features
- **Async & Non-blocking:** Built on Starlette and ASGI for sub-millisecond responses.
- **Auto OpenAPI/Swagger Docs:** Interactive documentation available out of the box at `/docs`.
- **CORS Enabled:** Ready to integrate with any frontend framework.
- **Type-safe:** Powered by Pydantic v2 schemas.

---

## Endpoints

| Method | Route | Description |
|---|---|---|
| `GET` | `/` | Returns `"Hello, World!"` with UTC timestamp |
| `GET` | `/hello/{name}` | Returns personalized greeting |
| `GET` | `/health` | Health check & uptime metrics |
| `GET` | `/docs` | Swagger interactive API documentation |
| `GET` | `/redoc` | ReDoc alternative documentation |

---

## Quickstart

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the Server
```bash
# Development mode with auto-reload
python main.py

# Or directly with Uvicorn
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. Production Multi-Worker Run
```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
```

---

## Verification / Curl Examples

```bash
# Hello World
curl -s http://localhost:8000/

# Personalized
curl -s http://localhost:8000/hello/Developer

# Health Check
curl -s http://localhost:8000/health
```

---

## Docker Deployment

```bash
# Build image
docker build -t fast-hello-backend .

# Run container
docker run -d -p 8000:8000 --name hello-api fast-hello-backend
```
