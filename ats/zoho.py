"""Zoho Recruit v2, with explicit tenant field and allowed-status mappings."""

from urllib.parse import urlparse

from .base import ATSClientError, BaseATSClient, application_record, candidate_record, recommendation_value, required_id
from .config import secret


class ZohoClient(BaseATSClient):
    provider = "zoho"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.base_url = self.settings.zoho_base_url.rstrip("/")
        self._fields_verified = False

    def requirements(self):
        s = self.settings
        return [] if secret(s.zoho_access_token) or (s.zoho_client_id and secret(s.zoho_client_secret) and secret(s.zoho_refresh_token)) else ["ATS_ZOHO_ACCESS_TOKEN or ATS_ZOHO_CLIENT_ID, ATS_ZOHO_CLIENT_SECRET and ATS_ZOHO_REFRESH_TOKEN"]

    def _field_names(self):
        s = self.settings
        return [s.zoho_application_candidate_field, s.zoho_application_job_field, s.zoho_application_status_field]

    def _mapped(self):
        s = self.settings
        return all(self._field_names()) and bool(s.zoho_selected_status and s.zoho_rejected_status) and s.zoho_selected_status in s.zoho_allowed_statuses and s.zoho_rejected_status in s.zoho_allowed_statuses

    def capabilities(self):
        result = super().capabilities()
        result.update(create_candidate=result["configured"], export_outcome=result["configured"] and self._mapped(),
                      reconcile_export=result["configured"] and self._mapped())
        result["notes"] = ["Regional Recruit v2 endpoint and matching Accounts OAuth region must be configured.",
            "Application lookup/status API fields are validated against tenant metadata before import/export.",
            "Export addresses one application's candidate/job pair via Candidates/status.",
            "Selected maps to an administrator-confirmed next-step status; it is not a hire.",
            "Requires Candidates and Applications read, candidate create/update, and settings fields read permissions."]
        if not self._mapped():
            result["notes"].append("Set ATS_ZOHO_APPLICATION_CANDIDATE_FIELD, APPLICATION_JOB_FIELD, APPLICATION_STATUS_FIELD, SELECTED_STATUS, REJECTED_STATUS and ALLOWED_STATUSES. Without application fields, import includes people only.")
        return result

    def authenticate(self):
        self.require_config()
        token = secret(self.settings.zoho_access_token)
        if not token:
            accounts = self.settings.zoho_accounts_url.rstrip("/")
            parsed, api = urlparse(accounts), urlparse(self.base_url)
            # Auth credentials must only be sent to a matching official regional account service.
            regions = {"com", "eu", "in", "com.au", "jp", "ca", "com.cn", "sa"}
            if (parsed.scheme != "https" or parsed.username or parsed.password or parsed.path
                    or not any(parsed.netloc == f"accounts.zoho.{region}" and api.netloc == f"recruit.zoho.{region}" for region in regions)):
                raise ATSClientError("invalid_configuration", "Choose matching official Zoho Recruit and Accounts HTTPS regions.")
            body = self.body(self._raw("POST", accounts + "/oauth/v2/token", data={
                "grant_type": "refresh_token", "client_id": self.settings.zoho_client_id,
                "client_secret": secret(self.settings.zoho_client_secret),
                "refresh_token": secret(self.settings.zoho_refresh_token)}))
            token = body.get("access_token") if isinstance(body, dict) else None
            if not isinstance(token, str) or not token:
                raise ATSClientError("authentication_error", "Zoho did not return an OAuth access token; verify region and refresh credentials.")
        self.session.headers["Authorization"] = "Zoho-oauthtoken " + token

    def pages(self, module, params=None):
        for page in range(1, self.settings.max_pages + 1):
            response = self.request("GET", module, params={**(params or {}), "page": page, "per_page": 200})
            body = self.body(response)
            if body is None:  # Zoho returns 204 for empty result sets.
                return
            rows = self.records(body, key="data")
            yield from rows
            info = body.get("info")
            if not isinstance(info, dict) or not isinstance(info.get("more_records"), bool):
                raise ATSClientError("invalid_pagination", "Zoho list response is missing its pagination metadata.")
            if not info["more_records"]:
                return
            if not rows:
                raise ATSClientError("invalid_pagination", "Zoho returned an empty page claiming more records.")
        raise ATSClientError("pagination_limit", "Zoho import exceeded the configured page limit.")

    def _verify_fields(self):
        if self._fields_verified:
            return
        if not all(self._field_names()):
            raise ATSClientError("not_configured", "Configure the three Zoho Applications candidate, job, and status API field names.")
        body = self.body(self.request("GET", "settings/fields", params={"module": "Applications"}))
        rows = self.records(body, key="fields")
        by_name = {row.get("api_name"): row for row in rows}
        if any(name not in by_name for name in self._field_names()):
            raise ATSClientError("invalid_mapping", "Configured Zoho application fields are absent from this tenant's metadata.")
        self._fields_verified = True

    def test_connection(self):
        response = self.request("GET", "Candidates", params={"per_page": 1})
        body = self.body(response)
        if body is not None:
            self.records(body, key="data")
        if all(self._field_names()):
            self._verify_fields()
        self.connected = True
        return {"ok": True, "provider": self.provider, "mode": "live", "connected": True,
                "live_verified": True, "message": "Candidate read access verified now; live status transitions have not been tested."}

    def list_candidates(self):
        applications = {}
        if all(self._field_names()):
            self._verify_fields()
            for row in self.pages("Applications"):
                candidate_id, job_id, role = self._references(row)
                applications.setdefault(candidate_id, []).append(application_record(row.get("id"), role,
                    row.get(self.settings.zoho_application_status_field), job_id=job_id))
        for row in self.pages("Candidates"):
            cid = required_id(row.get("id"))
            name = row.get("Full_Name") or " ".join(filter(None, [row.get("First_Name"), row.get("Last_Name")]))
            yield candidate_record(cid, name, row.get("Email"), applications.get(cid, []))

    def _references(self, row):
        candidate = row.get(self.settings.zoho_application_candidate_field)
        job = row.get(self.settings.zoho_application_job_field)
        if not isinstance(candidate, dict) or not isinstance(job, dict):
            raise ATSClientError("invalid_response", "Zoho application lacks configured candidate/job lookup objects.")
        return required_id(candidate.get("id"), "candidate ID"), required_id(job.get("id"), "job ID"), str(job.get("name") or "Untitled role")

    @staticmethod
    def _success(body):
        if not isinstance(body, dict) or not isinstance(body.get("data"), list) or not body["data"]:
            raise ATSClientError("invalid_response", "Zoho write confirmation is missing; reconcile before retrying.", ambiguous=True)
        rows = body["data"]
        while rows and isinstance(rows[0], list):
            rows = rows[0]
        if not rows or any(not isinstance(row, dict) for row in rows):
            raise ATSClientError("invalid_response", "Zoho write confirmation is invalid; reconcile before retrying.", ambiguous=True)
        if any(row.get("code") != "SUCCESS" or row.get("status") != "success" for row in rows):
            raise ATSClientError("provider_validation", "Zoho rejected the record; verify tenant required fields, statuses and permissions.")
        return rows

    def create_candidate(self, data):
        last = str(data.get("last_name") or "").strip()
        if not last:
            raise ATSClientError("invalid_input", "Zoho creation requires last_name.")
        record = {"Last_Name": last}
        if data.get("first_name"):
            record["First_Name"] = str(data["first_name"])
        if data.get("email"):
            record["Email"] = str(data["email"])
        body = self.body(self.request("POST", "Candidates", json={"data": [record], "trigger": []}), write=True)
        rows = self._success(body)
        try:
            cid = required_id(rows[0].get("details", {}).get("id"))
        except ATSClientError:
            raise ATSClientError("invalid_response", "Zoho created-record ID is missing; reconcile before retrying.", ambiguous=True) from None
        return candidate_record(cid, " ".join(filter(None, [record.get("First_Name"), last])), data.get("email"))

    def _application(self, application_id):
        self._verify_fields()
        uid = required_id(application_id, "application ID")
        body = self.body(self.request("GET", f"Applications/{uid}"))
        rows = self.records(body, key="data")
        if len(rows) != 1 or str(rows[0].get("id")) != uid:
            raise ATSClientError("target_not_found", "The intended Zoho application could not be resolved uniquely.")
        self._references(rows[0])
        return rows[0]

    def _target(self, recommendation):
        recommendation_value(recommendation)
        if not self._mapped():
            raise ATSClientError("not_configured", "Configure Zoho application fields and administrator-confirmed allowed status mappings.")
        target = self.settings.zoho_selected_status if recommendation == "Selected" else self.settings.zoho_rejected_status
        if target.strip().lower() in {"hired", "hire", "placed"}:
            raise ATSClientError("invalid_mapping", "Interview recommendations must not map to a completed hire.")
        if self.settings.zoho_selected_status == self.settings.zoho_rejected_status:
            raise ATSClientError("invalid_mapping", "Selected and Rejected require different tenant statuses.")
        return target

    def export_outcome(self, application_id, recommendation, operation_id):
        target = self._target(recommendation)
        app = self._application(application_id)
        if app.get(self.settings.zoho_application_status_field) == target:
            return {"delivered": True, "reconciled": True, "external_status": target}
        candidate, job, _ = self._references(app)
        # Official v2 status action scopes candidate transition with the exact job ID.
        payload = {"data": [{"ids": [candidate], "jobids": [job], "Candidate_Status": target}]}
        self._success(self.body(self.request("PUT", "Candidates/status", json=payload), write=True))
        return {"delivered": True, "provider": self.provider, "application_id": str(application_id),
                "operation_id": operation_id, "external_status": target}

    def reconcile_export(self, application_id, recommendation, operation_id):
        target = self._target(recommendation)
        app = self._application(application_id)
        return True if app.get(self.settings.zoho_application_status_field) == target else None
