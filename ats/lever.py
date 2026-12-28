"""Lever Data API: contacts are people, opportunities are export targets."""

from .base import ATSClientError, BaseATSClient, application_record, candidate_record, recommendation_value, required_id
from .config import secret


class LeverClient(BaseATSClient):
    provider = "lever"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.base_url = self.settings.lever_base_url.rstrip("/")

    def requirements(self):
        return [] if secret(self.settings.lever_api_key) or secret(self.settings.lever_access_token) else ["ATS_LEVER_API_KEY or ATS_LEVER_ACCESS_TOKEN"]

    def authenticate(self):
        self.require_config()
        if secret(self.settings.lever_access_token):
            self.session.headers["Authorization"] = "Bearer " + secret(self.settings.lever_access_token)
        else:
            self.session.auth = (secret(self.settings.lever_api_key), "")

    def capabilities(self):
        result = super().capabilities()
        mapped = bool(self.settings.lever_selected_stage_id and self.settings.lever_rejected_archive_reason_id)
        result.update(create_candidate=result["configured"], export_outcome=result["configured"] and mapped,
                      reconcile_export=result["configured"] and mapped)
        result["notes"] = ["API key uses HTTP Basic (key, empty password); OAuth uses bearer authentication.",
            "Outcome updates one opportunity, not every opportunity for the contact.",
            "Selected stage must be a next interview step; rejected archive reason must not be Hired.",
            "Require opportunities read/write plus stages, archive reasons, applications and postings read permissions."]
        if not mapped:
            result["notes"].append("Export needs ATS_LEVER_SELECTED_STAGE_ID and ATS_LEVER_REJECTED_ARCHIVE_REASON_ID.")
        return result

    def pages(self, path, params=None):
        params = {"limit": 100, **(params or {})}
        seen = set()
        for _ in range(self.settings.max_pages):
            body = self.body(self.request("GET", path, params=params))
            yield from self.records(body, key="data")
            if not body.get("hasNext", False):
                return
            offset = body.get("next")
            if not isinstance(offset, str) or not offset or offset in seen:
                raise ATSClientError("invalid_pagination", "Lever returned an invalid or repeated next-page cursor.")
            seen.add(offset)
            params = {**params, "offset": offset}
        raise ATSClientError("pagination_limit", "Lever import exceeded the configured page limit.")

    def test_connection(self):
        self.records(self.body(self.request("GET", "opportunities", params={"limit": 1})), key="data")
        self.connected = True
        return {"ok": True, "provider": self.provider, "mode": "live", "connected": True,
                "live_verified": True, "message": "Opportunity read access verified now; write permissions have not been tested."}

    @staticmethod
    def _one(body):
        if not isinstance(body, dict) or not isinstance(body.get("data"), dict):
            raise ATSClientError("invalid_response", "Lever returned an invalid single-record response.")
        return body["data"]

    def _opportunity(self, value):
        uid = required_id(value, "opportunity ID")
        row = self._one(self.body(self.request("GET", f"opportunities/{uid}")))
        if required_id(row.get("id")) != uid:
            raise ATSClientError("invalid_response", "Lever returned a different opportunity than requested.")
        return row

    def list_candidates(self):
        candidates = {}
        for row in self.pages("opportunities", {"expand": ["applications", "stage"]}):
            cid = required_id(row.get("contact"), "contact ID")
            emails = row.get("emails") or []
            person = candidates.setdefault(cid, candidate_record(cid, row.get("name"), emails[0] if emails else None))
            roles = []
            for app in row.get("applications") or []:
                if isinstance(app, dict):
                    posting = app.get("posting")
                    if isinstance(posting, dict):
                        roles.append(posting.get("text") or posting.get("name") or "")
                    elif app.get("posting"):
                        posting = self._one(self.body(self.request("GET", f"postings/{required_id(app['posting'])}")))
                        roles.append(posting.get("text") or "")
            stage = row.get("stage")
            status = stage.get("text") if isinstance(stage, dict) else stage
            if row.get("archivedAt") or row.get("archived"):
                status = "Archived"
            person["applications"].append(application_record(row.get("id"),
                "; ".join(filter(None, roles)) or "Unassigned opportunity", status, target_type="opportunity"))
        return list(candidates.values())

    def create_candidate(self, data):
        name = str(data.get("name") or "").strip()
        if not name:
            raise ATSClientError("invalid_input", "Lever opportunity creation requires a name.")
        payload = {"name": name}
        if data.get("email"):
            payload["emails"] = [str(data["email"])]
        body = self.body(self.request("POST", "opportunities", json=payload), write=True)
        try:
            row = self._one(body)
            return candidate_record(row.get("contact"), row.get("name") or name, data.get("email"),
                [application_record(row.get("id"), "Unassigned opportunity", row.get("stage"), target_type="opportunity")])
        except ATSClientError:
            raise ATSClientError("invalid_response", "Lever creation could not be confirmed; reconcile before creating again.", ambiguous=True) from None

    def _mapping(self, recommendation):
        if recommendation == "Selected":
            target = self.settings.lever_selected_stage_id
            if not target:
                raise ATSClientError("not_configured", "Configure ATS_LEVER_SELECTED_STAGE_ID.")
            rows = list(self.pages("stages"))
            match = [row for row in rows if str(row.get("id")) == target]
            if len(match) != 1 or str(match[0].get("text", "")).lower() == "hired":
                raise ATSClientError("invalid_mapping", "Selected must map to an existing next-step stage, not Hired.")
            return "stage", {"stage": target}, target
        target = self.settings.lever_rejected_archive_reason_id
        if not target:
            raise ATSClientError("not_configured", "Configure ATS_LEVER_REJECTED_ARCHIVE_REASON_ID.")
        reasons = list(self.pages("archive_reasons"))
        match = [row for row in reasons if str(row.get("id")) == target]
        if len(match) != 1 or str(match[0].get("text", "")).lower() == "hired" or target == "hired":
            raise ATSClientError("invalid_mapping", "Rejected must map to an existing non-hire archive reason.")
        return "archived", {"reason": target, "cleanInterviews": False}, target

    @staticmethod
    def _matches(row, recommendation, target):
        if recommendation == "Selected":
            stage = row.get("stage")
            return str(stage.get("id") if isinstance(stage, dict) else stage) == target and not row.get("archivedAt") and not row.get("archived")
        reason = row.get("archiveReason")
        if not reason and isinstance(row.get("archived"), dict):
            reason = row["archived"].get("reason")
        return str(reason) == target

    def export_outcome(self, application_id, recommendation, operation_id):
        recommendation_value(recommendation)
        app = self._opportunity(application_id)
        action, payload, target = self._mapping(recommendation)
        if self._matches(app, recommendation, target):
            return {"delivered": True, "reconciled": True, "external_status": target}
        if app.get("archivedAt") or app.get("archived"):
            raise ATSClientError("target_changed", "Opportunity is archived; review before changing its pipeline.")
        self.body(self.request("PUT", f"opportunities/{required_id(application_id)}/{action}", json=payload), write=True)
        return {"delivered": True, "provider": self.provider, "application_id": str(application_id),
                "operation_id": operation_id, "external_status": target}

    def reconcile_export(self, application_id, recommendation, operation_id):
        recommendation_value(recommendation)
        _, _, target = self._mapping(recommendation)
        return True if self._matches(self._opportunity(application_id), recommendation, target) else None
