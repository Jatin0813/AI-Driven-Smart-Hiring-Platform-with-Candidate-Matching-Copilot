from .base import ATSClientError
from .demo import DemoATSClient
from .greenhouse import GreenhouseClient
from .lever import LeverClient
from .workday import WorkdayClient
from .zoho import ZohoClient

PROVIDERS = {"greenhouse": GreenhouseClient, "lever": LeverClient, "workday": WorkdayClient, "zoho": ZohoClient}


def get_client(provider, mode="demo", **kwargs):
    provider = str(provider).strip().lower()
    if provider not in PROVIDERS:
        raise ATSClientError("unknown_provider", "Choose Greenhouse, Lever, Workday, or Zoho.")
    if mode not in {"demo", "live"}:
        raise ATSClientError("invalid_mode", "ATS mode must be demo or live.")
    return DemoATSClient(provider, **kwargs) if mode == "demo" else PROVIDERS[provider](**kwargs)
