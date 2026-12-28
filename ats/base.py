"""Bounded, TLS-only requests transport with safe errors and no write retries."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
import time
from urllib.parse import urljoin, urlparse

import requests

from .config import ATSSettings


class ATSClientError(Exception):
    """Safe to show in sync history; never stores provider bodies or credentials."""

    def __init__(self, code, message, *, retryable=False, ambiguous=False, status_code=None):
        super().__init__(message)
        self.code = code
        self.safe_message = message
        self.retryable = retryable
        self.ambiguous = ambiguous
        self.status_code = status_code

    def as_dict(self):
        return {"code": self.code, "message": self.safe_message, "retryable": self.retryable,
                "ambiguous": self.ambiguous, "status_code": self.status_code}


def required_id(value, label="external ID"):
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not str(value).strip():
        raise ATSClientError("invalid_response", f"Provider returned a missing or invalid {label}.")
    value = str(value).strip()
    if len(value) > 200 or not re.fullmatch(r"[A-Za-z0-9_.:@-]+", value):
        raise ATSClientError("invalid_response", f"Provider returned an invalid {label}.")
    return value


def recommendation_value(value):
    if value not in {"Selected", "Rejected"}:
        raise ATSClientError("invalid_recommendation", "Expected the persisted Selected or Rejected recommendation.")
    return value


def candidate_record(external_id, name, email=None, applications=None):
    return {"external_id": required_id(external_id), "name": str(name or "Unnamed candidate").strip(),
            "email": str(email).strip() if email else None, "applications": applications or []}


def application_record(external_id, role, status, **extra):
    return {"external_id": required_id(external_id, "application ID"),
            "role": str(role or "Unassigned role"), "status": str(status or "Unknown"), **extra}


class BaseATSClient:
    provider = "base"
    mode = "live"

    def __init__(self, settings=None, *, session=None, sleeper=None):
        self.settings = settings or ATSSettings()
        self.session = session or requests.Session()
        self.session.headers.update({"Accept": "application/json", "User-Agent": "RecruitmentCopilot/3"})
        self.sleeper = sleeper or time.sleep
        self.connected = False
        self._authenticated = False
        self.base_url = ""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.session.close()

    def requirements(self):
        return []

    def capabilities(self):
        configured = not self.requirements()
        return {"provider": self.provider, "mode": self.mode, "configured": configured,
                "connected": self.connected, "live_verified": self.connected,
                "implemented": True, "mock_tested": True, "list_candidates": configured,
                "create_candidate": False, "export_outcome": False, "reconcile_export": False,
                "requirements": self.requirements(), "notes": []}

    def require_config(self):
        missing = self.requirements()
        if missing:
            raise ATSClientError("not_configured", "Configure " + "; ".join(missing) + ".")

    def authenticate(self):
        self.require_config()

    def test_connection(self):
        raise ATSClientError("unsupported", "Connection testing is unavailable for this adapter.")

    def list_candidates(self):
        raise ATSClientError("unsupported", "Candidate import is unavailable for this adapter.")

    def create_candidate(self, data):
        raise ATSClientError("unsupported", "Candidate creation is unavailable for this adapter.")

    def export_outcome(self, application_id, recommendation, operation_id):
        raise ATSClientError("unsupported", "Outcome export is unavailable for this adapter.")

    def reconcile_export(self, application_id, recommendation, operation_id):
        return None

    def _url(self, path):
        url = urljoin(self.base_url.rstrip("/") + "/", path)
        root, target = urlparse(self.base_url), urlparse(url)
        if (target.scheme != "https" or target.netloc != root.netloc or target.username
                or target.password or target.fragment
                or not target.path.startswith(root.path.rstrip("/") + "/")):
            raise ATSClientError("unsafe_endpoint", "Provider endpoint or pagination link is outside the configured HTTPS API.")
        return url

    def _raw(self, method, url, **kwargs):
        """No payload/URL/exception text is placed in outward-facing errors."""
        method = method.upper()
        read = method in {"GET", "HEAD"}
        attempts = self.settings.read_retries + 1 if read else 1
        for attempt in range(attempts):
            try:
                response = self.session.request(method, url,
                    timeout=(self.settings.connect_timeout, self.settings.read_timeout),
                    verify=True, allow_redirects=False, **kwargs)
            except requests.RequestException:
                if read and attempt < attempts - 1:
                    self.sleeper(0.5 * (2 ** attempt))
                    continue
                raise ATSClientError("network_error", "ATS request could not be confirmed; check connectivity and retry safely.",
                                     retryable=read, ambiguous=not read) from None
            code = response.status_code
            if code in (429, 500, 502, 503, 504) and read and attempt < attempts - 1:
                delay = self._retry_delay(response.headers.get("Retry-After"), attempt)
                if delay <= 30:
                    self.sleeper(delay)
                    continue
            if not 200 <= code < 300:
                labels = {400: "Provider rejected the request; verify tenant field and stage mappings.",
                          401: "ATS authentication failed; renew the configured credential.",
                          403: "ATS permission denied; verify integration scopes and user permissions.",
                          404: "ATS target was not found; refresh the application relationship.",
                          409: "ATS target changed; refresh and review before exporting.",
                          422: "Provider validation failed; verify required tenant fields and mappings.",
                          429: "ATS rate limit reached; wait before retrying."}
                raise ATSClientError("http_error", labels.get(code, "ATS returned an unsuccessful response."),
                    status_code=code, retryable=code == 429 or (read and code >= 500),
                    ambiguous=not read and (code >= 500 or code in {408, 425}))
            return response
        raise ATSClientError("retry_exhausted", "ATS read retry limit reached.", retryable=True)

    @staticmethod
    def _retry_delay(value, attempt):
        if value:
            try:
                return max(0, float(value))
            except (TypeError, ValueError):
                try:
                    dt = parsedate_to_datetime(value)
                    return max(0, (dt - datetime.now(timezone.utc)).total_seconds())
                except (TypeError, ValueError, OverflowError):
                    pass
        return 0.5 * 2 ** attempt

    @staticmethod
    def body(response, *, write=False):
        if response.status_code == 204 or not response.content:
            return None
        try:
            data = response.json()
        except (ValueError, TypeError):
            raise ATSClientError("invalid_response", "ATS returned invalid JSON.", ambiguous=write) from None
        if not isinstance(data, (list, dict)):
            raise ATSClientError("invalid_response", "ATS returned an unexpected response shape.", ambiguous=write)
        return data

    def request(self, method, path, **kwargs):
        self.require_config()
        if not self._authenticated:
            self.authenticate()
            self._authenticated = True
        return self._raw(method, self._url(path), **kwargs)

    @staticmethod
    def records(data, *, key=None):
        rows = data.get(key) if isinstance(data, dict) and key else data
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ATSClientError("invalid_response", "ATS list response is missing its record array.")
        return rows

    def link_pages(self, path, params=None):
        """Harvest cursor links. Never replay initial filters alongside a cursor."""
        visited = set()
        for _ in range(self.settings.max_pages):
            marker = (path, repr(params))
            if marker in visited:
                raise ATSClientError("pagination_loop", "Provider pagination repeated a page.")
            visited.add(marker)
            response = self.request("GET", path, params=params)
            yield from self.records(self.body(response))
            path = response.links.get("next", {}).get("url")
            if not path:
                return
            self._url(path)  # Reject cross-origin before sending credentials.
            params = None
        raise ATSClientError("pagination_limit", "ATS import exceeded the configured page limit; narrow the import scope.")
