"""Serve the offline Next.js export from its own public directory on loopback."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles


PUBLIC = Path(__file__).resolve().parents[1] / "web" / "out"


async def config(request):
    port = urlsplit(os.environ["API_BASE_URL"]).port
    return JSONResponse({"apiPort": port, "demo": os.environ.get("COPILOT_WORKSPACE") == "demo"},
                        headers={"Cache-Control": "no-store"})


async def health(request):
    # Keep the original launcher health probe compatible with either frontend.
    return PlainTextResponse("ok", status_code=200 if (PUBLIC / "index.html").is_file() else 503)


app = Starlette(routes=[
    Route("/_stcore/health", health),
    Route("/runtime-config.json", config),
    Mount("/", app=StaticFiles(directory=PUBLIC, html=True)),
])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


async def web_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path in {"/", "/index.html"}:
        response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(BaseHTTPMiddleware, dispatch=web_headers)
