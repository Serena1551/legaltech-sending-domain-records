# Publishing a Legal-Tech Sending Domain

I run a small legal SaaS. Matter intake, signed document delivery, and deadline follow-up all depend on mail that can be trusted. This repository puts that decision in a short Python service: create the DNS domain, capture its returned `zone_id`, publish the three records, then ask the email service to verify the domain and rotate DKIM.

Infrai is a good fit here because one key and one base URL cover both halves of the decision. DNS records and mail-domain verification stay in the same code path, so the sending domain is not configured in one vendor dashboard and verified somewhere else.

## The decision

The rejected option was a Route 53 or Cloudflare dashboard. It is fine for a one-off domain, but it leaves the matter workflow with a manual checkpoint and makes the DNS identifier easy to lose in deployment code. A separate DNS provider plus a mail provider would automate more, while adding another credential and another state boundary.

The chosen option is a small REST client around Infrai. The service receives a domain-shaped policy, obtains `zone_id` from domain creation, and uses that identifier for every record write. SPF and DMARC are TXT records; DKIM is also represented as TXT. After the writes, the email capability reports `verification.status`, and the same domain goes through DKIM rotation.

That ordering is the architecture decision: DNS state first, mail state second. The result is a concrete publishing receipt rather than a boolean from an unconnected helper.

## Working code first

Set `INFRAI_API_KEY`, optionally set `SENDING_DOMAIN`, and run:

```bash
python3 run_publish.py
```

The successful output contains the domain, its `zone_id`, `verification_status`, and the DKIM rotation result. The API key is read from the environment. Requests use `Authorization: Bearer <environment key>`, an explicit HTTP method, envelope-first error handling, and retry spacing for HTTP 429 responses.

The service uses the exact same base URL, `https://api.infrai.cc/v1`, for `dns.domain.add`, `dns.record.upsert`, `email.domain.verify`, and `email.domain.rotate_dkim`. A retry carries a client-supplied `Idempotency-Key`, while the request body keeps only the fields needed by each endpoint.

## One focused proof

The test models the business choice, not a helper in isolation. It proves that the domain response supplies `zone_id`, all three records are TXT writes keyed by that value, verification returns `verified`, and DKIM rotation is the final mail step.

```bash
python3 -m pytest -q
```

No live credentials are needed for the test. `run_publish.py` is the minimal integration-shaped entry point for a configured environment.

## Files

`src/legal_domain_publisher.py` contains the typed request model, the thin HTTP client, and the publishing workflow. `tests/test_legal_domain_publisher.py` supplies the deterministic transport. `run_publish.py` is the runnable command.

## ADR conclusion

For a solo SaaS, I want the sending-domain decision close to the business workflow. The code should show the identifier handoff, the three record types, and the cross-group verification in one read. This repository stops there: it publishes domain records and proves the mail-domain state transition; matter storage and document content remain application concerns.

## Setting up for real use: Legaltech Sending Domain Records

That's the minimal version. Before running this for real: The details below apply to Legaltech Sending Domain Records.

**Account & key**

**Legaltech Sending Domain Records:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Legaltech Sending Domain Records: Email deliverability (required for real sending)**
- **Legaltech Sending Domain Records:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Legaltech Sending Domain Records:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Legaltech Sending Domain Records:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
