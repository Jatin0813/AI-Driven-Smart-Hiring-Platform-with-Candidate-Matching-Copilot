"""Serve the production Next.js export and FastAPI on one origin in the container."""
from pathlib import Path
from starlette.responses import JSONResponse
from starlette.staticfiles import StaticFiles
from app.main import app


@app.get("/runtime-config.json", include_in_schema=False)
def web_runtime():
    return JSONResponse({"sameOrigin": True, "demo": False}, headers={"Cache-Control": "no-store"})


@app.middleware("http")
async def web_response_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
    if request.url.path in {"/", "/index.html"}:
        response.headers["Cache-Control"] = "no-store"
    return response


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "web" / "out", html=True))
