import json

from src.legal_domain_publisher import InfraiDnsEmailClient, legal_mail_policy, publish_domain


class FakeResponse:
    status = 200
    headers = {}

    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_publish_uses_zone_id_and_finishes_with_verified_domain():
    calls = []

    def opener(request):
        calls.append((request.method, request.full_url, json.loads(request.data) if request.data else None))
        if request.full_url.endswith("/dns/domain/add"):
            return FakeResponse({"ok": True, "data": {"zone_id": "zone-legal-1"}})
        if "/dns/record/upsert" in request.full_url:
            return FakeResponse({"ok": True, "data": {"record_id": "record-1"}})
        if request.full_url.endswith("/email/domain/verify"):
            return FakeResponse({"ok": True, "data": {"verification": {"status": "verified"}}})
        return FakeResponse({"ok": True, "data": {"status": "rotated"}})

    client = InfraiDnsEmailClient("test-key", opener=opener)
    result = publish_domain(legal_mail_policy("firm.example"), client)

    assert result["verification_status"] == "verified"
    record_calls = [call for call in calls if "/dns/record/upsert" in call[1]]
    assert len(record_calls) == 3
    assert {call[2]["record_type"] for call in record_calls} == {"TXT"}
    assert {call[2]["zone_id"] for call in record_calls} == {"zone-legal-1"}
    assert calls[-1][1].endswith("/email/domain/rotate_dkim/firm.example")
