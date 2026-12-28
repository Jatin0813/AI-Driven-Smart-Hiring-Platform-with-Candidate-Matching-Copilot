"""Schema-constrained calls to the private llama.cpp child of the desktop launcher."""
import json
from typing import Any

import requests

from interview.config import LOCAL_MODEL, settings


class EvaluationUnavailable(RuntimeError):
    """A message safe to display without credentials or the submitted text."""


def complete(model: str, instruction: str, data: dict[str, Any], schema: dict[str, Any],
             *, max_tokens: int) -> dict[str, Any]:
    if model != LOCAL_MODEL or settings.evaluation_mode != "local":
        raise EvaluationUnavailable("This interview needs its original local AI. Start My Project with local AI enabled.")
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ],
        "temperature": 0.2, "max_tokens": max_tokens, "stream": False,
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "interview", "strict": True, "schema": schema,
        }},
    }
    try:
        with requests.Session() as client:
            # Never forward interview text through proxies, redirects or a cloud fallback.
            client.trust_env = False
            response = client.post(
                f"http://127.0.0.1:{settings.local_ai_port}/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.local_ai_token.get_secret_value()}"},
                json=body, timeout=(3, settings.model_timeout_seconds), allow_redirects=False,
            )
            if response.status_code != 200:
                raise EvaluationUnavailable("Local AI could not process this request. Check the project window and retry.")
            choice = response.json()["choices"][0]
            result = json.loads(choice["message"]["content"])
            if choice["finish_reason"] != "stop" or not isinstance(result, dict):
                raise ValueError("Incomplete response")
            return result
    except requests.RequestException as exc:
        raise EvaluationUnavailable("Local AI is unavailable. Restart My Project and retry.") from exc
    except (TypeError, ValueError, KeyError, IndexError) as exc:
        raise EvaluationUnavailable("Local AI returned an incomplete response. Please retry.") from exc
