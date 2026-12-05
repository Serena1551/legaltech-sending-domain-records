"""Publish the mail records for a legal-tech sending domain."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

# canonical: base_url="https://api.infrai.cc/v1"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(f"Infrai request failed: {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class MatterMailPolicy:
    domain: str
    spf: str
    dkim_name: str
    dkim_value: str
    dmarc: str


def legal_mail_policy(domain: str) -> MatterMailPolicy:
    return MatterMailPolicy(
        domain=domain,
        spf="v=spf1 include:mail.infrai.cc -all",
        dkim_name="mail._domainkey",
        dkim_value="v=DKIM1; k=rsa; p=LEGAL_MATTER_SIGNING_KEY",
        dmarc="v=DMARC1; p=quarantine; rua=mailto:dmarc@" + domain,
    )


class InfraiDnsEmailClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc/v1", opener: Callable[..., Any] | None = None) -> None:
        self.key = key
        self.base_url = base_url.rstrip("/")
        self.opener = opener or urllib.request.urlopen

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None, query: str = "") -> dict[str, Any]:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + path + query,
            data=body,
            method=method,
            headers={
                "Authorization": "Bearer " + self.key,
                "Content-Type": "application/json",
                "Idempotency-Key": "legal-domain-" + path.replace("/", "-") + "-" + (payload or {}).get("domain", "records"),
            },
        )
        for attempt in range(4):
            try:
                response = self.opener(request)
                status = getattr(response, "status", 200)
                retry_after = None
                raw_headers = getattr(response, "headers", {})
                retry_after = raw_headers.get("Retry-After") if hasattr(raw_headers, "get") else None
                envelope = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                status = error.code
                retry_after = error.headers.get("Retry-After")
                envelope = json.loads(error.read().decode("utf-8"))
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            if status == 429 and attempt < 3:
                delay = float(retry_after) if retry_after else 2**attempt
                time.sleep(delay)
                continue
            return envelope
        raise InfraiError("RATE_LIMITED", {"message": "retry budget exhausted"}, 429)

    def add_domain(self, domain: str) -> dict[str, Any]:
        return self._request("POST", "/v1/dns/domain/add", {"domain": domain})

    def upsert_record(self, zone_id: str, record_type: str, name: str, content: str) -> dict[str, Any]:
        return self._request("PUT", "/v1/dns/record/upsert", {
            "zone_id": zone_id,
            "record_type": record_type,
            "name": name,
            "content": content,
            "ttl": 300,
        })

    def verify_domain(self, domain: str) -> dict[str, Any]:
        return self._request("POST", "/v1/email/domain/verify", {"domain": domain})

    def rotate_dkim(self, domain: str) -> dict[str, Any]:
        return self._request("POST", "/v1/email/domain/rotate_dkim/" + domain)


def publish_domain(policy: MatterMailPolicy, client: InfraiDnsEmailClient) -> dict[str, Any]:
    """Make DNS and mail verification one observable publishing decision."""
    domain_result = client.add_domain(policy.domain)
    zone_id = domain_result["data"]["zone_id"]
    client.upsert_record(zone_id, "TXT", "@", policy.spf)
    client.upsert_record(zone_id, "TXT", policy.dkim_name, policy.dkim_value)
    client.upsert_record(zone_id, "TXT", "_dmarc", policy.dmarc)
    verification = client.verify_domain(policy.domain)
    rotation = client.rotate_dkim(policy.domain)
    return {
        "domain": policy.domain,
        "zone_id": zone_id,
        "verification_status": verification["data"]["verification"]["status"],
        "dkim_rotation": rotation["data"],
    }


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    domain = os.environ.get("SENDING_DOMAIN", "mail.example.test")
    result = publish_domain(legal_mail_policy(domain), InfraiDnsEmailClient(key))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
