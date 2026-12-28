"""Tenant contract boundary: no guessed universal Workday recruiting endpoints."""

from .base import ATSClientError, BaseATSClient


class WorkdayClient(BaseATSClient):
    provider = "workday"

    def requirements(self):
        return ["a verified Workday tenant Recruiting WSDL/OpenAPI contract and implemented tenant mapping",
                "tenant endpoint/service version, integration system user permissions, authentication grant",
                "candidate/application reference mapping, approved business-process transition and reconciliation query"]

    def capabilities(self):
        return {**super().capabilities(), "implemented": False, "adapter_boundary_implemented": True,
                "mock_tested": True, "configured": False, "connected": False, "live_verified": False,
                "list_candidates": False, "create_candidate": False, "export_outcome": False,
                "reconcile_export": False, "notes": [
                    "Live Workday operations are unavailable until a tenant-specific contract is supplied and implemented.",
                    "Setting tenant/version environment variables alone cannot enable live requests.",
                    "Choose demo mode to run the full simulated workflow without Workday credentials."]}

    def test_connection(self):
        raise ATSClientError("tenant_contract_required", "Workday live integration needs the tenant's verified Recruiting contract and business-process mapping. Demo mode is available.")

    def list_candidates(self):
        self.test_connection()

    def create_candidate(self, data):
        self.test_connection()

    def export_outcome(self, application_id, recommendation, operation_id):
        self.test_connection()
