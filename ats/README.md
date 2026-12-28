# ATS adapter setup and verification

The application uses `get_client(provider, mode)` from `ats`. Provider names are `greenhouse`, `lever`, `workday`, and `zoho`; modes are explicitly `demo` or `live`. The client is a context manager so HTTP sessions close even when a call fails. No credential failure falls back to demo mode.

All four demos support connection checks, fictional candidate import, candidate creation, and deterministic simulated outcome receipts. Three fictional people and four role relationships per provider make repeated import and multi-application behavior visible. The application's database records actual import and export history. The demo adapter itself has no external database and cannot independently confirm delivery after a worker crash; it returns an unknown reconciliation state. Normal demo retries after a controlled definite failure are safe.

## Capability status

| Provider | Implemented live operations | Mock tested | Configured in this delivery | Live verified in this delivery |
| --- | --- | --- | --- | --- |
| Greenhouse | Candidate list/create, same-job stage movement, application rejection, current-state reconciliation | Yes | No credentials supplied | No |
| Lever | Contact/opportunity import, opportunity creation, stage/archive update, current-state reconciliation | Yes | No credentials supplied | No |
| Zoho Recruit | Candidate list/create, configured Applications import, candidate/job-specific status update, current-state reconciliation | Yes | No credentials supplied | No |
| Workday | Validated adapter boundary and demo; live actions unavailable | Boundary and demo | No tenant contract supplied | No |

`configured` means the necessary credentials are present. A successful **Test connection** verifies read access at that moment; it does not verify write permission or a complete live workflow. Exports require additional configured mappings. Missing mapping notes are returned in the capability response. No live call using candidate data was made during development.

Copy the required variables from [`ats/.env.example`](.env.example) into the root `.env`. Settings use the `ATS_` prefix. JSON dictionaries/arrays must be valid JSON. Keep secrets server-side; they use Pydantic `SecretStr` and are not returned by capabilities or errors. An access token may expire; client-credential and refresh-token alternatives obtain a fresh token for each client instance. Authorization setup and consent must be completed in the provider account beforehand.

In live mode, the API also checks that the signed-in recruiter or moderator is listed in `STUDIO_LIVE_STAFF_IDS` before testing, importing, approving or processing external updates. The list is empty by default. Set `STUDIO_MODE` consistently on both processes. A demo session cannot be used to queue a live write.

## Provider configuration

**Greenhouse:** create a custom Harvest v3 OAuth integration with the required read/write scopes and service-user permissions. Use client ID/secret or a current access token. Candidate imports join people, applications and jobs. Configure `ATS_GREENHOUSE_SELECTED_STAGE_BY_JOB` as a JSON map such as `{"101":205}` using *job interview stage definition* IDs, plus `ATS_GREENHOUSE_REJECTION_REASON_ID`. The adapter verifies the selected stage belongs to the application's current job, provides its current `from_stage_id`, and never sends `to_job_id` or a hire request. Missing tenant-required rejection custom fields produce a clear provider validation error and require tenant-specific configuration work before rejection can succeed. [Authentication](https://harvestdocs.greenhouse.io/docs/authentication), [candidate list](https://harvestdocs.greenhouse.io/reference/get_v3-candidates), [application list](https://harvestdocs.greenhouse.io/reference/get_v3-applications), [candidate creation](https://harvestdocs.greenhouse.io/reference/post_v3-candidates).

Live Greenhouse moves can run stage automation, including emails. Rejection can close interviews/offers, notify followers and schedule surveys. The adapter omits an explicit rejection-email object, but this does not disable organization automation. Have the administrator review those effects before approving a live export. [Move action](https://harvestdocs.greenhouse.io/reference/post_v3-applications-id-move), [reject action](https://harvestdocs.greenhouse.io/reference/post_v3-applications-id-reject).

**Lever:** configure either `ATS_LEVER_API_KEY` (HTTP Basic with an empty password) or an OAuth access token. Imports group opportunities by `contact`; each exported target is the opportunity ID. `ATS_LEVER_SELECTED_STAGE_ID` must identify a next interview stage. `ATS_LEVER_REJECTED_ARCHIVE_REASON_ID` must identify a non-hire archive reason. The adapter checks available stage/archive definitions, updates only the intended opportunity and leaves `cleanInterviews` false. Candidate creation creates an unassigned opportunity; it does not pretend to submit a job application. Account automation may still apply. Required access includes opportunities read/write and stages, archive reasons, applications and postings read. [Official API reference: authentication, opportunities, pagination and transitions](https://hire.lever.co/developer/documentation).

**Zoho:** configure matching regional Recruit/Accounts URLs and OAuth credentials. Candidate-only import works without application mapping. To import applications and export outcomes, enable the tenant's Applications module, configure the three application lookup/status API field names, two distinct next-step/rejection statuses and `ATS_ZOHO_ALLOWED_STATUSES`. Field names are checked using metadata; allowed statuses must be confirmed by the administrator for the relevant hiring pipeline. The adapter resolves the application to its exact candidate/job pair and sends that pair to the documented `Candidates/status` action. It never changes a person's status without a job target. Candidate creation disables workflow triggers through `trigger: []`; status transitions follow tenant behavior. [Record listing](https://www.zoho.com/recruit/developer-guide/apiv2/get-records.html), [field metadata](https://www.zoho.com/recruit/developer-guide/apiv2/field-meta.html), [status action](https://www.zoho.com/recruit/developer-guide/apiv2/change-status.html), [creation](https://www.zoho.com/recruit/developer-guide/apiv2/insert-records.html), [OAuth](https://www.zoho.com/recruit/developer-guide/apiv2/oauth-overview.html).

**Workday:** live operations are deliberately unavailable. Provide a tenant-approved Recruiting WSDL/OpenAPI contract, service/version and endpoint, integration system user/security domains, authentication grant, person/application identifiers, approved business-process transitions and a reconciliation read operation. Those must be implemented and tested against a sandbox before live capabilities can be enabled. Setting a tenant name or version alone does not claim a connection. [Workday API tenant connection](https://developer.workday.com/documentation/GUID-49bcc9b8-b3d6-453b-b3da-5f5024effc44-enHYPHENus/ConnectAPIExplorerstoaTenant), [SOAP reference directory](https://community-content.workday.com/en-us/public/products/platform-and-product-extensions/soap-api-reference.html).

## Transport and recovery

HTTPS certificate verification is always enabled. Requests have bounded connect/read timeouts and no automatic redirects. Pagination links must stay inside the configured API origin/path; repeated cursors and exhausted page limits fail visibly. Greenhouse follows `Link` cursors, Lever follows `next`/`hasNext`, and Zoho follows `info.more_records`. Imports reject blank provider IDs rather than deduplicating by name.

Reads retry at most twice by default using bounded backoff and `Retry-After`; long rate-limit delays return control to the worker. Writes are sent once. A timeout, network error, invalid write confirmation, or server error can mean the provider already accepted the write, so the exception exposes `ambiguous=True`. Errors never include credentials, response bodies or candidate payloads. Definite rejection (for example 400/401/403/422) is distinguished from uncertain delivery.

Reconciliation returns `True` only when the exact target currently has the mapped state; otherwise it returns `None`. A different current state cannot prove an earlier transition did not run automation and then change again. The durable worker must retain uncertain jobs for review instead of blindly resending. None of these providers is assumed to implement an arbitrary `Idempotency-Key` header. Operation IDs correlate local jobs and receipts; they are not a claim of provider-side deduplication.

Verification command from the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_ats_m3.py -q
```

Official API references above were reviewed on 11 December 2026. Tenant fields, permission grants, workflow side effects, and live end-to-end delivery still require the owning organization's sandbox verification.
