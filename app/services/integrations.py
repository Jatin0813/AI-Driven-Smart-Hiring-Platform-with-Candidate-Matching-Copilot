"""Optional, explicit-consent integrations using provider-neutral HTTP contracts."""

import json
import re

import requests

from app.core.config import settings


class IntegrationError(RuntimeError):
    """A configured external provider failed or returned an invalid response."""


def integration_status() -> dict[str, bool | str]:
    return {
        "ats_webhook_configured": bool(settings.ats_webhook_url),
        "transcription_configured": bool(settings.transcription_url),
        "llm_configured": bool(settings.llm_base_url and settings.llm_api_key.get_secret_value() and settings.llm_model),
        "email_mode": settings.email_mode,
    }


def sync_ats_webhook(payload: dict) -> dict:
    """POST an approved candidate payload to an explicitly configured ATS webhook."""
    if not settings.ats_webhook_url:
        raise IntegrationError("ATS webhook is not configured.")
    headers = {"Content-Type": "application/json"}
    token = settings.ats_webhook_token.get_secret_value()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.post(settings.ats_webhook_url, json=payload, headers=headers, timeout=15)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise IntegrationError("The configured ATS webhook did not accept the candidate record.") from exc
    try:
        result = response.json()
    except ValueError:
        result = {"http_status": response.status_code}
    return {"http_status": response.status_code, "response": result}


def transcribe_audio(audio: bytes, filename: str) -> str:
    """Send audio to an explicitly configured transcription endpoint."""
    if not settings.transcription_url:
        raise IntegrationError("Speech-to-text is not configured.")
    headers = {}
    token = settings.transcription_api_key.get_secret_value()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.post(
            settings.transcription_url, headers=headers,
            files={"file": (filename, audio, "application/octet-stream")}, timeout=60,
        )
        response.raise_for_status()
        body = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise IntegrationError("The configured transcription service failed.") from exc
    transcript = body.get("text") if isinstance(body, dict) else None
    if not isinstance(transcript, str) or not transcript.strip():
        raise IntegrationError("The transcription service returned no text.")
    return transcript.strip()


def generate_interview_questions(*, title: str, skills: list[str], count: int) -> list[dict[str, str]]:
    """Use an OpenAI-compatible chat endpoint without including candidate identifiers."""
    if not (settings.llm_base_url and settings.llm_api_key.get_secret_value() and settings.llm_model):
        raise IntegrationError("The optional LLM provider is not fully configured.")
    endpoint = settings.llm_base_url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"
    prompt = (
        "Return only a JSON array of objects with keys category and question. "
        f"Create {count} practical, fair interview questions for the role {title!r}. "
        f"Focus only on these job skills: {', '.join(skills) or 'general problem solving'}. "
        "Do not ask for age, gender, family status, disability, or other protected information."
    )
    try:
        response = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {settings.llm_api_key.get_secret_value()}", "Content-Type": "application/json"},
            json={"model": settings.llm_model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.3},
            timeout=30,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
        raise IntegrationError("The configured LLM provider failed to return questions.") from exc
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(content).strip(), flags=re.IGNORECASE)
    try:
        parsed = json.loads(content)
    except ValueError as exc:
        raise IntegrationError("The LLM response was not a JSON question list.") from exc
    if not isinstance(parsed, list):
        raise IntegrationError("The LLM response was not a question list.")
    cleaned = []
    for item in parsed[:count]:
        if isinstance(item, dict) and isinstance(item.get("question"), str) and item["question"].strip():
            cleaned.append({"category": str(item.get("category") or "Technical")[:80], "question": item["question"].strip()[:1200]})
    if not cleaned:
        raise IntegrationError("The LLM response did not include usable questions.")
    return cleaned
