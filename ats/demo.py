"""Deterministic external-provider simulation; local application persistence is real."""

from copy import deepcopy
from hashlib import sha256

from .base import BaseATSClient, application_record, candidate_record, recommendation_value, required_id


# Keys are stable external references. Reordering the fixture cannot rename a person.
PEOPLE = {
    "greenhouse": {
        1: ("Avery Morgan", "Backend Engineer", "Platform Engineer"),
        2: ("Jordan Rivera", "Data Analyst", None),
        3: ("Samira Chen", "QA Engineer", None),
    },
    "lever": {
        1: ("Nina Patel", "Product Designer", "UX Researcher"),
        2: ("Felix Tan", "Frontend Developer", None),
        3: ("Ira Brooks", "Technical Writer", None),
    },
    "workday": {
        1: ("Amara Okafor", "Operations Analyst", "Process Improvement Specialist"),
        2: ("Noah Ellis", "Project Coordinator", None),
        3: ("Maya Iyer", "Customer Success Manager", None),
    },
    "zoho": {
        1: ("Leo Costa", "Data Engineer", "Analytics Engineer"),
        2: ("Riya Kapoor", "Marketing Associate", None),
        3: ("Elena Park", "Mobile Developer", None),
    },
}


class DemoATSClient(BaseATSClient):
    mode = "demo"

    def __init__(self, provider, **kwargs):
        super().__init__(**kwargs)
        self.provider = provider

    def capabilities(self):
        return {**super().capabilities(), "live_verified": False, "create_candidate": True,
                "list_candidates": True, "export_outcome": True, "reconcile_export": True,
                "notes": ["Simulated external provider. No credentials or network requests.",
                          "Export receipt is deterministic; durable delivery history belongs to the local job table."]}

    def test_connection(self):
        self.connected = True
        return {"ok": True, "provider": self.provider, "mode": "demo", "connected": True,
                "live_verified": False, "message": "Demo adapter is ready; no live connection was tested."}

    def list_candidates(self):
        rows = []
        for i, (name, role, second_role) in PEOPLE[self.provider].items():
            apps = [application_record(f"demo-{self.provider}-application-{i}", role, "Interview")]
            if second_role:
                apps.append(application_record(f"demo-{self.provider}-application-{i}-b", second_role, "Screening"))
            email = ("demo.candidate@example.test" if self.provider == "greenhouse" and i == 3 else
                     f"{name.lower().replace(' ', '.')}.{self.provider}@example.test")
            rows.append(candidate_record(f"demo-{self.provider}-candidate-{i}", name, email, apps))
        return deepcopy(rows)

    def create_candidate(self, data):
        name = str(data.get("name") or "").strip()
        if not name:
            from .base import ATSClientError
            raise ATSClientError("invalid_input", "Candidate name is required.")
        token = sha256((self.provider + name + str(data.get("email", ""))).encode()).hexdigest()[:16]
        return candidate_record(f"demo-{self.provider}-{token}", name, data.get("email"),
            [application_record(f"demo-{self.provider}-app-{token}", data.get("role"), "Interview")])

    def export_outcome(self, application_id, recommendation, operation_id):
        application_id = required_id(application_id, "application ID")
        recommendation_value(recommendation)
        receipt = sha256(f"{self.provider}:{application_id}:{operation_id}:{recommendation}".encode()).hexdigest()[:24]
        return {"delivered": True, "mode": "demo", "provider": self.provider, "application_id": application_id,
                "recommendation": recommendation, "external_status": "Next interview" if recommendation == "Selected" else "Interview not progressed",
                "receipt": receipt, "operation_id": operation_id}

    def reconcile_export(self, application_id, recommendation, operation_id):
        # No external ledger exists. An uncertain job must remain reviewable.
        required_id(application_id, "application ID")
        recommendation_value(recommendation)
        return None
