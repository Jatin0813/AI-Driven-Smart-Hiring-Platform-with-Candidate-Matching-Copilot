"""Transport/provider contract tests. All responses are synthetic; no live credentials."""

import json

import pytest
import requests

from ats import ATSClientError, get_client
from ats.config import ATSSettings
from ats.greenhouse import GreenhouseClient
from ats.lever import LeverClient
from ats.zoho import ZohoClient


def response(body=None, status=200, headers=None, raw=None):
    result = requests.Response()
    result.status_code = status
    result.headers.update(headers or {})
    result._content = raw if raw is not None else (json.dumps(body).encode() if body is not None else b"")
    return result


class Session:
    def __init__(self, *results):
        self.results = list(results)
        self.headers = {}
        self.auth = None
        self.calls = []
        self.closed = False

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, "headers": dict(self.headers), "auth": self.auth, **kwargs})
        assert self.results, "Unexpected network call"
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def close(self):
        self.closed = True


def settings(**kwargs):
    return ATSSettings(_env_file=None, **kwargs)


def greenhouse(session, **overrides):
    return GreenhouseClient(session=session, sleeper=lambda _: None,
        settings=settings(greenhouse_access_token="synthetic-gh-token", **overrides))


def lever(session, **overrides):
    return LeverClient(session=session, sleeper=lambda _: None,
        settings=settings(lever_api_key="synthetic-lever-key", **overrides))


def zoho(session, **overrides):
    return ZohoClient(session=session, sleeper=lambda _: None,
        settings=settings(zoho_access_token="synthetic-zoho-token", **overrides))


ZOHO_MAPPING = dict(zoho_application_candidate_field="Candidate_Lookup", zoho_application_job_field="Job_Lookup",
    zoho_application_status_field="Application_Status", zoho_selected_status="Technical review",
    zoho_rejected_status="Interview declined", zoho_allowed_statuses=["Technical review", "Interview declined"])


def zoho_fields():
    return response({"fields": [{"api_name": key} for key in ["Candidate_Lookup", "Job_Lookup", "Application_Status"]]})


@pytest.mark.parametrize("provider", ["greenhouse", "lever", "workday", "zoho"])
def test_all_demos_are_deterministic_offline(provider):
    session = Session()
    with get_client(provider, "demo", session=session, settings=settings()) as client:
        assert client.capabilities()["export_outcome"] is True
        assert client.capabilities()["connected"] is False
        assert client.test_connection()["live_verified"] is False
        rows = list(client.list_candidates())
        assert rows == list(client.list_candidates())
        assert len(rows) == 3 and len(rows[0]["applications"]) == 2
        application = rows[0]["applications"][0]["external_id"]
        assert application != rows[0]["external_id"]
        exported = client.export_outcome(application, "Selected", "report-1")
        assert exported == client.export_outcome(application, "Selected", "report-1")
        assert exported["external_status"] != "Hired"
        assert client.reconcile_export(application, "Selected", "report-1") is None
        created = client.create_candidate({"name": "Taylor Example", "email": "taylor@example.test", "role": "Engineer"})
        assert created == client.create_candidate({"name": "Taylor Example", "email": "taylor@example.test", "role": "Engineer"})
        assert not session.calls
    assert session.closed


def test_factory_rejects_unknown_provider_and_invalid_mode():
    with pytest.raises(ATSClientError, match="Choose"):
        get_client("made-up", "live")
    with pytest.raises(ATSClientError, match="demo or live"):
        get_client("lever", "automatic")


def test_missing_credentials_fail_without_network_or_demo_fallback():
    session = Session()
    with get_client("lever", "live", session=session, settings=settings(lever_api_key="", lever_access_token="")) as client:
        assert client.capabilities()["configured"] is False
        with pytest.raises(ATSClientError) as exc:
            client.test_connection()
        assert exc.value.code == "not_configured"
    assert not session.calls


def test_read_retry_respects_retry_after_and_tls_timeouts():
    session = Session(response(status=429, headers={"Retry-After": "2"}), response({"data": []}))
    sleeps = []
    client = lever(session)
    client.sleeper = sleeps.append
    assert client.test_connection()["ok"] is True
    assert sleeps == [2]
    assert len(session.calls) == 2
    for call in session.calls:
        assert call["verify"] is True
        assert call["allow_redirects"] is False
        assert call["timeout"] == (5, 20)


def test_long_rate_limit_is_returned_to_worker_without_blocking():
    session = Session(response(status=429, headers={"Retry-After": "120"}))
    with pytest.raises(ATSClientError) as exc:
        lever(session).test_connection()
    assert exc.value.retryable and not exc.value.ambiguous
    assert len(session.calls) == 1


@pytest.mark.parametrize("failure", [requests.Timeout("secret payload"), requests.ConnectionError("secret token"), response(status=503)])
def test_writes_are_never_blindly_retried(failure):
    session = Session(failure)
    with pytest.raises(ATSClientError) as exc:
        lever(session).request("POST", "opportunities", json={"name": "Synthetic"})
    assert exc.value.ambiguous is True
    assert exc.value.retryable is False
    assert "secret" not in str(exc.value)
    assert len(session.calls) == 1


def test_definite_write_failure_differs_from_unknown_delivery():
    session = Session(response({"private": "sensitive provider response"}, status=403))
    with pytest.raises(ATSClientError) as exc:
        lever(session).request("PUT", "opportunities/opp/stage", json={"stage": "review"})
    assert not exc.value.ambiguous
    assert exc.value.status_code == 403
    assert "sensitive" not in str(exc.value.as_dict())


def test_invalid_json_write_confirmation_is_ambiguous():
    session = Session(response(raw=b"not JSON"))
    with pytest.raises(ATSClientError) as exc:
        lever(session).create_candidate({"name": "Synthetic Candidate"})
    assert exc.value.ambiguous
    assert len(session.calls) == 1


def test_greenhouse_oauth_client_credentials_then_bearer():
    session = Session(response({"access_token": "generated-test-token"}), response([]))
    client = GreenhouseClient(session=session, settings=settings(greenhouse_client_id="test-client",
        greenhouse_client_secret="test-secret", greenhouse_access_token=""))
    assert client.test_connection()["ok"]
    token, read = session.calls
    assert token["url"] == "https://auth.greenhouse.io/token"
    assert token["auth"] == ("test-client", "test-secret")
    assert token["data"] == {"grant_type": "client_credentials"}
    assert read["headers"]["Authorization"] == "Bearer generated-test-token"
    assert read["auth"] is None


def test_greenhouse_cursor_pagination_drops_initial_filters():
    link = '<https://harvest.greenhouse.io/v3/candidates?cursor=next-page>; rel="next"'
    session = Session(response([{"id": 1}], headers={"Link": link}), response([{"id": 2}]))
    rows = list(greenhouse(session).link_pages("candidates", {"per_page": 100, "email": "example@example.test"}))
    assert [row["id"] for row in rows] == [1, 2]
    assert session.calls[1]["params"] is None


@pytest.mark.parametrize("url", ["https://malicious.test/v3/candidates", "http://harvest.greenhouse.io/v3/candidates", "https://harvest.greenhouse.io/other/path"])
def test_pagination_cannot_leak_credentials(url):
    session = Session(response([], headers={"Link": f'<{url}>; rel="next"'}))
    with pytest.raises(ATSClientError) as exc:
        list(greenhouse(session).link_pages("candidates"))
    assert exc.value.code == "unsafe_endpoint"
    assert len(session.calls) == 1


def test_greenhouse_multi_application_normalization():
    session = Session(response([{"id": 10, "name": "Backend Engineer"}, {"id": 20, "name": "Data Analyst"}]),
        response([{"id": 101, "candidate_id": 1, "job_id": 10, "status": "in_process"},
                  {"id": 102, "candidate_id": 1, "job_id": 20, "status": "in_process"}]),
        response([{"id": 1, "first_name": "Avery", "last_name": "Example", "email_addresses": [{"value": "avery@example.test"}]}]))
    rows = list(greenhouse(session).list_candidates())
    assert rows[0]["external_id"] == "1"
    assert [app["external_id"] for app in rows[0]["applications"]] == ["101", "102"]
    assert rows[0]["applications"][1]["role"] == "Data Analyst"


def test_greenhouse_selected_moves_only_intended_job_stage():
    session = Session(response([{"id": 101, "job_id": 10, "job_interview_stage_id": 11, "status": "in_process"}]),
        response([{"id": 12, "job_id": 10}]), response(status=204))
    result = greenhouse(session, greenhouse_selected_stage_by_job={"10": 12}).export_outcome("101", "Selected", "op-1")
    assert result["delivered"]
    write = session.calls[-1]
    assert write["url"].endswith("/applications/101/move")
    assert write["json"] == {"from_stage_id": 11, "to_stage_id": 12}
    assert "to_job_id" not in write["json"]


def test_greenhouse_blocks_stage_from_another_job():
    session = Session(response([{"id": 101, "job_id": 10, "job_interview_stage_id": 11, "status": "in_process"}]),
        response([{"id": 12, "job_id": 99}]))
    with pytest.raises(ATSClientError) as exc:
        greenhouse(session, greenhouse_selected_stage_by_job={"10": 12}).export_outcome("101", "Selected", "op-1")
    assert exc.value.code == "invalid_mapping"
    assert all(call["method"] == "GET" for call in session.calls)


def test_greenhouse_reject_uses_reason_and_no_explicit_candidate_email():
    session = Session(response([{"id": 101, "job_id": 10, "status": "in_process"}]), response(status=204))
    greenhouse(session, greenhouse_rejection_reason_id=50).export_outcome("101", "Rejected", "op-1")
    assert session.calls[-1]["url"].endswith("/applications/101/reject")
    assert session.calls[-1]["json"] == {"rejection_reason_id": 50}


def test_live_reconciliation_only_confirms_matching_state():
    session = Session(response([{"id": 101, "status": "in_process"}]))
    assert greenhouse(session, greenhouse_rejection_reason_id=50).reconcile_export("101", "Rejected", "op-1") is None
    session = Session(response([{"id": 101, "status": "rejected", "rejection_reason_id": 50}]))
    assert greenhouse(session, greenhouse_rejection_reason_id=50).reconcile_export("101", "Rejected", "op-1") is True


def test_lever_api_key_is_basic_and_oauth_is_bearer():
    session = Session(response({"data": []}))
    lever(session).test_connection()
    assert session.calls[0]["auth"] == ("synthetic-lever-key", "")
    assert "Authorization" not in session.calls[0]["headers"]
    session = Session(response({"data": []}))
    lever(session, lever_access_token="test-oauth").test_connection()
    assert session.calls[0]["headers"]["Authorization"] == "Bearer test-oauth"
    assert session.calls[0]["auth"] is None


def test_lever_pagination_groups_opportunities_by_contact():
    session = Session(response({"data": [{"id": "opp-1", "contact": "contact-1", "name": "Avery Example", "stage": "screen", "applications": []}], "hasNext": True, "next": "cursor-2"}),
        response({"data": [{"id": "opp-2", "contact": "contact-1", "name": "Avery Example", "stage": "review", "applications": []}], "hasNext": False}))
    rows = lever(session).list_candidates()
    assert len(rows) == 1
    assert rows[0]["external_id"] == "contact-1"
    assert [a["external_id"] for a in rows[0]["applications"]] == ["opp-1", "opp-2"]
    assert session.calls[1]["params"]["offset"] == "cursor-2"


def test_lever_rejects_missing_candidate_identity():
    session = Session(response({"data": [{"id": "opp-1", "name": "No contact"}], "hasNext": False}))
    with pytest.raises(ATSClientError, match="contact ID"):
        lever(session).list_candidates()


def test_lever_stage_export_targets_opportunity():
    session = Session(response({"data": {"id": "opp-2", "contact": "contact-1", "stage": "screen"}}),
        response({"data": [{"id": "technical", "text": "Technical interview"}], "hasNext": False}), response(status=204))
    lever(session, lever_selected_stage_id="technical").export_outcome("opp-2", "Selected", "op-1")
    assert session.calls[-1]["url"].endswith("/opportunities/opp-2/stage")
    assert session.calls[-1]["json"] == {"stage": "technical"}


def test_lever_rejected_archive_reason_cannot_be_hired():
    session = Session(response({"data": {"id": "opp-2", "stage": "screen"}}),
        response({"data": [{"id": "reason-1", "text": "Hired"}], "hasNext": False}))
    with pytest.raises(ATSClientError, match="non-hire"):
        lever(session, lever_rejected_archive_reason_id="reason-1").export_outcome("opp-2", "Rejected", "op-1")
    assert all(call["method"] == "GET" for call in session.calls)


def test_workday_live_is_explicitly_unavailable_even_when_env_set():
    session = Session()
    with get_client("workday", "live", session=session, settings=settings(workday_tenant="example", workday_service_version="v47.0")) as client:
        assert not client.capabilities()["list_candidates"]
        assert not client.capabilities()["configured"]
        with pytest.raises(ATSClientError) as exc:
            client.export_outcome("application", "Selected", "op-1")
        assert exc.value.code == "tenant_contract_required"
    assert not session.calls


def test_zoho_empty_result_and_regional_token_header():
    session = Session(response(status=204))
    assert list(zoho(session, zoho_base_url="https://recruit.zoho.in/recruit/v2").list_candidates()) == []
    assert session.calls[0]["url"].startswith("https://recruit.zoho.in/")
    assert session.calls[0]["headers"]["Authorization"] == "Zoho-oauthtoken synthetic-zoho-token"


def test_zoho_pages_follow_more_records():
    session = Session(response({"data": [{"id": "1", "Last_Name": "Example"}], "info": {"more_records": True}}),
        response({"data": [{"id": "2", "Last_Name": "Sample"}], "info": {"more_records": False}}))
    assert len(list(zoho(session).list_candidates())) == 2
    assert session.calls[1]["params"]["page"] == 2


def test_zoho_export_has_exact_candidate_job_pair_and_tenant_status():
    session = Session(zoho_fields(), response({"data": [{"id": "app-1", "Candidate_Lookup": {"id": "candidate-1"},
        "Job_Lookup": {"id": "job-2", "name": "Engineer"}, "Application_Status": "Interview"}]}),
        response({"data": [[{"code": "SUCCESS", "status": "success", "details": {"id": "candidate-1"}}]]}))
    result = zoho(session, **ZOHO_MAPPING).export_outcome("app-1", "Selected", "op-1")
    assert result["external_status"] == "Technical review"
    assert session.calls[-1]["url"].endswith("/Candidates/status")
    assert session.calls[-1]["json"] == {"data": [{"ids": ["candidate-1"], "jobids": ["job-2"], "Candidate_Status": "Technical review"}]}


def test_zoho_checks_field_metadata_before_export():
    session = Session(response({"fields": [{"api_name": "Different_Field"}]}))
    with pytest.raises(ATSClientError) as exc:
        zoho(session, **ZOHO_MAPPING).export_outcome("app-1", "Selected", "op-1")
    assert exc.value.code == "invalid_mapping"
    assert len(session.calls) == 1


def test_zoho_does_not_treat_per_record_error_as_success():
    session = Session(response({"data": [{"code": "MANDATORY_NOT_FOUND", "status": "error", "message": "private raw text"}]}))
    with pytest.raises(ATSClientError) as exc:
        zoho(session).create_candidate({"last_name": "Example"})
    assert exc.value.code == "provider_validation"
    assert "private" not in str(exc.value)


def test_zoho_refresh_region_validation_prevents_credential_leak():
    session = Session()
    client = ZohoClient(session=session, settings=settings(zoho_access_token="", zoho_client_id="example",
        zoho_client_secret="secret", zoho_refresh_token="refresh", zoho_accounts_url="https://attacker.test"))
    with pytest.raises(ATSClientError) as exc:
        client.test_connection()
    assert exc.value.code == "invalid_configuration"
    assert not session.calls


@pytest.mark.parametrize("provider", ["greenhouse", "lever", "zoho"])
def test_credentials_alone_do_not_enable_outcome_export(provider):
    config = settings(greenhouse_access_token="test", lever_api_key="test", zoho_access_token="test")
    with get_client(provider, "live", settings=config, session=Session()) as client:
        caps = client.capabilities()
        assert caps["configured"] and caps["list_candidates"]
        assert not caps["export_outcome"]
        assert not caps["connected"] and not caps["live_verified"]
