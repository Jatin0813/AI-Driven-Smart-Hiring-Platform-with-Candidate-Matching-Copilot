"""ATS adapters. Demo operations never make network requests."""

from .base import ATSClientError
from .factory import get_client

__all__ = ["ATSClientError", "get_client"]
