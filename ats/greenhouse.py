"""Harvest v3 OAuth adapter; all transitions address a single application."""

from .base import ATSClientError, BaseATSClient, application_record, candidate_record, recommendation_value, required_id
from .config import secret


class GreenhouseClient(BaseATSClient):
    provider = "greenhouse"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.base_url = self.settings.greenhouse_base_url.rstrip("/")

    def requirements(self):
        if secret(self.settings.greenhouse_access_token) or (self.settings.greenhouse_client_id and secret(self.settings.greenhouse_client_secret)):
            return []
        return ["ATS_GREENHOUSE_CLIENT_ID and ATS_GREENHOUSE_CLIENT_SECRET (or a short-lived ATS_GREENHOUSE_ACCESS_TOKEN)"]

    def capabilities(self):
        result = super().capabilities()
        mapped = bool(self.settings.greenhouse_selected_stage_by_job and self.settings.greenhouse_rejection_reason_id)
        result.update(create_candidate=result["configured"], export_outcome=result["configured"] and mapped,
                      reconcile_export=result["configured"] and mapped)
        result["notes"] = ["Harvest v3 bearer OAuth; person and application IDs remain separate.",
            "Selected maps to a configured stage on the same job, never hire.",
            "Stage automation can send email. Rejection can close interviews/offers, notify followers, and schedule surveys.",
            "Reads need candidates, applications, jobs and job_interview_stages scopes; writes need create/move/reject scopes."]
        if not mapped:
            result["notes"].append("Export needs ATS_GREENHOUSE_SELECTED_STAGE_BY_JOB and ATS_GREENHOUSE_REJECTION_REASON_ID.")
        return result

    def authenticate(self):
        self.require_config()
        token = secret(self.settings.greenhouse_access_token)
        if not token:
            data = {"grant_type": "client_credentials"}
            if self.settings.greenhouse_subject_user_id:
                data["sub"] = self.settings.greenhouse_subject_user_id
            response = self._raw("POST", "https://auth.greenhouse.io/token",
                auth=(self.settings.greenhouse_client_id, secret(self.settings.greenhouse_client_secret)), data=data)
            body = self.body(response)
            token = body.get("access_token") if isinstance(body, dict) else None
            if not isinstance(token, str) or not token:
                raise ATSClientError("authentication_error", "Greenhouse did not return an OAuth access token.")
        self.session.headers["Authorization"] = f"Bearer {token}"

    def test_connection(self):
        self.records(self.body(self.request("GET", "candidates", params={"per_page": 1})))
        self.connected = True
        return {"ok": True, "provider": self.provider, "mode": "live", "connected": True,
                "live_verified": True, "message": "Candidate read access verified now; transition permissions have not been tested."}

    def list_candidates(self):
        jobs = {required_id(row.get("id")): str(row.get("name") or "Untitled role")
                for row in self.link_pages("jobs", {"per_page": 100})}
        applications = {}
        for app in self.link_pages("applications", {"per_page": 100}):
            person = required_id(app.get("candidate_id"), "candidate ID")
            job_id = str(app.get("job_id") or "")
            applications.setdefault(person, []).append(application_record(app.get("id"),
                jobs.get(job_id, "Prospect" if not job_id else f"Job {job_id}"),
                app.get("stage_name") or app.get("status"), job_id=job_id or None))
        for row in self.link_pages("candidates", {"per_page": 100}):
            external_id = required_id(row.get("id"))
            emails = row.get("email_addresses") or []
            email = emails[0].get("value") if emails and isinstance(emails[0], dict) else None
            yield candidate_record(external_id, " ".join(filter(None, [row.get("first_name"), row.get("last_name")])),
                                   email, applications.get(external_id, []))

    def create_candidate(self, data):
        first = str(data.get("first_name") or "").strip()
        last = str(data.get("last_name") or "").strip()
        if not first or not last:
            raise ATSClientError("invalid_input", "Greenhouse creation requires first_name and last_name.")
        payload = {"first_name": first, "last_name": last, "can_email": False}
        if data.get("email"):
            payload["email_addresses"] = [{"value": str(data["email"]), "type": "personal"}]
        if data.get("job_id"):
            payload["application"] = {"job_id": self._numeric(data["job_id"])}
        result = self.body(self.request("POST", "candidates", json=payload), write=True)
        try:
            person = result.get("candidate")
            application = result.get("application")
            person_id = required_id(person.get("id") if isinstance(person, dict) else person)
            application_id = required_id(application.get("id") if isinstance(application, dict) else application)
        except (AttributeError, ATSClientError):
            raise ATSClientError("invalid_response", "Greenhouse candidate creation could not be confirmed; reconcile before creating again.", ambiguous=True) from None
        return candidate_record(person_id, f"{first} {last}", data.get("email"),
            [application_record(application_id, data.get("role") or "Prospect", "Created")])

    @staticmethod
    def _numeric(value):
        value = required_id(value)
        if not value.isdigit() or int(value) < 1:
            raise ATSClientError("invalid_input", "Greenhouse identifiers must be positive integers.")
        return int(value)

    def _application(self, application_id):
        app_id = self._numeric(application_id)
        rows = list(self.link_pages("applications", {"ids": str(app_id)}))
        exact = [row for row in rows if str(row.get("id")) == str(app_id)]
        if len(exact) != 1:
            raise ATSClientError("target_not_found", "The intended Greenhouse application could not be resolved uniquely.")
        return exact[0]

    def _target_stage(self, app):
        job = required_id(app.get("job_id"), "application job ID")
        target = self.settings.greenhouse_selected_stage_by_job.get(job)
        if not target:
            raise ATSClientError("not_configured", "Configure a Selected stage mapping for this application's job.")
        # Never trust a globally configured stage that belongs to another job.
        stages = list(self.link_pages("job_interview_stages", {"job_ids": job, "active": "true"}))
        if not any(str(row.get("id")) == str(target) and str(row.get("job_id")) == job for row in stages):
            raise ATSClientError("invalid_mapping", "Selected stage is not an active interview stage on the intended job.")
        return self._numeric(target)

    def export_outcome(self, application_id, recommendation, operation_id):
        recommendation_value(recommendation)
        app = self._application(application_id)
        app_id = self._numeric(application_id)
        if recommendation == "Selected":
            target = self._target_stage(app)
            if str(app.get("job_interview_stage_id")) == str(target):
                return {"delivered": True, "reconciled": True, "external_status": f"Stage {target}"}
            if app.get("status") not in {"active", "in_process"}:
                raise ATSClientError("target_changed", "Application is no longer in process; review its current state.")
            current = self._numeric(app.get("job_interview_stage_id"))
            self.body(self.request("POST", f"applications/{app_id}/move",
                json={"from_stage_id": current, "to_stage_id": target}), write=True)
            external_status = f"Stage {target}"
        else:
            reason = self.settings.greenhouse_rejection_reason_id
            if not reason:
                raise ATSClientError("not_configured", "Configure ATS_GREENHOUSE_REJECTION_REASON_ID.")
            if app.get("status") == "rejected":
                if str(app.get("rejection_reason_id")) == str(reason):
                    return {"delivered": True, "reconciled": True, "external_status": "Rejected"}
                raise ATSClientError("target_changed", "Application is already rejected with a different reason; review manually.")
            if app.get("status") not in {"active", "in_process"}:
                raise ATSClientError("target_changed", "Application is no longer in process; review its current state.")
            self.body(self.request("POST", f"applications/{app_id}/reject",
                json={"rejection_reason_id": reason}), write=True)
            external_status = "Rejected"
        return {"delivered": True, "provider": self.provider, "application_id": str(app_id),
                "operation_id": operation_id, "external_status": external_status}

    def reconcile_export(self, application_id, recommendation, operation_id):
        recommendation_value(recommendation)
        app = self._application(application_id)
        if recommendation == "Selected":
            target = self._target_stage(app)
            if str(app.get("job_interview_stage_id")) == str(target):
                return True
        elif app.get("status") == "rejected" and str(app.get("rejection_reason_id")) == str(self.settings.greenhouse_rejection_reason_id):
            return True
        # Current state cannot prove a prior move did not trigger automation and then change again.
        return None
