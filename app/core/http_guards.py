"""Small single-process HTTP limits, opaque request IDs and redacted access logs."""
import hashlib
import logging
import os
import time
from collections import defaultdict, deque
from uuid import uuid4

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import settings

logger = logging.getLogger("copilot.http")


class HTTPGuards(BaseHTTPMiddleware):
    def __init__(self, app, max_bytes):
        super().__init__(app)
        self.max_bytes = max_bytes
        self.buckets = defaultdict(deque)

    async def dispatch(self, request, call_next):
        request_id = str(uuid4())
        request.state.request_id = request_id
        limit = int(os.getenv("HTTP_RATE_LIMIT_PER_MINUTE", str(settings.http_rate_limit_per_minute)))
        sensitive = request.method != "GET" and (
            request.url.path.startswith("/api/auth/") or request.url.path.startswith("/api/studio/")
            or request.url.path.startswith("/api/voice/")
            or request.url.path in {"/start-interview", "/submit-answer", "/final-report"})
        response = None
        if sensitive:
            peer = request.client.host if request.client else "local"
            key = peer if request.url.path.startswith("/api/auth/") else request.headers.get("authorization") or peer
            identity = hashlib.sha256(key.encode()).hexdigest()
            moment = time.monotonic()
            if len(self.buckets) > 10000:
                self.buckets = defaultdict(deque, {k: v for k, v in self.buckets.items() if v and v[-1] > moment - 60})
            bucket = self.buckets[identity]
            while bucket and bucket[0] <= moment - 60:
                bucket.popleft()
            if len(bucket) >= limit:
                response = JSONResponse({"detail": "Too many requests. Please wait a minute."}, 429,
                                        headers={"Retry-After": "60"})
            else:
                bucket.append(moment)
        if response is None:
            try:
                declared = int(request.headers.get("content-length", "0"))
            except ValueError:
                declared = self.max_bytes + 1
            if declared > self.max_bytes:
                response = JSONResponse({"detail": "Request body is too large."}, 413)
            elif request.method in {"POST", "PUT", "PATCH"}:
                body = bytearray()
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body) > self.max_bytes:
                        response = JSONResponse({"detail": "Request body is too large."}, 413)
                        break
                if response is None:
                    request._body = bytes(body)
        if response is None:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.headers.get("authorization") or sensitive:
            response.headers["Cache-Control"] = "no-store"
        # Do not log tokens, query strings, request bodies, candidate names, or email.
        route = request.scope.get("route")
        logger.info("request_id=%s method=%s route=%s status=%s", request_id, request.method,
                    getattr(route, "path", "unmatched"), response.status_code)
        return response
