# VeriBulk Python SDK

[![PyPI](https://img.shields.io/pypi/v/veribulk.svg)](https://pypi.org/project/veribulk/)
[![Python](https://img.shields.io/pypi/pyversions/veribulk.svg)](https://pypi.org/project/veribulk/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Official, dependency-free Python client and CLI for the [VeriBulk](https://veribulk.com/?utm_source=github&utm_medium=sdk&utm_campaign=veribulk_python) email verification API.
Verify single addresses in real time, clean large lists with bulk jobs, detect catch-all domains,
and verify signed webhooks when a job finishes.

- Single checks: syntax, DNS, MX, disposable, role, free provider and mailbox (SMTP) checks
- Bulk jobs from a Python list or a CSV, TSV, TXT or XLSX file, with filtered CSV downloads
- [Catch-all detection](https://veribulk.com/catch-all-email-verification-api/?utm_source=github&utm_medium=sdk&utm_campaign=veribulk_python): domains that accept any address are labelled `catch_all`
- HMAC SHA-256 webhook signature verification
- Typed responses (`TypedDict`), typed exceptions, Python 3.9+, no third-party dependencies

## Install

```bash
pip install veribulk
```

Create an API key in the VeriBulk dashboard under **API Keys and Webhooks**. New accounts start
with 200 free credits. [Sign up](https://veribulk.com/?utm_source=github&utm_medium=sdk&utm_campaign=veribulk_python) and see [pricing](https://veribulk.com/pricing/?utm_source=github&utm_medium=sdk&utm_campaign=veribulk_python).

## Verify one address

```python
from veribulk import VeriBulk

client = VeriBulk("YOUR_API_KEY")  # or set VERIBULK_API_KEY

result = client.verify("jane@acme.com")
print(result["status"], result["reason"], result["score"], result["safe_to_send"])
# e.g. valid mailbox_accepts_mail 97 True

if result["status"] == "catch_all":
    print("Domain accepts any address, segment before sending")
if result.get("suggestion"):
    print("Did you mean", result["suggestion"])
```

`status` is one of `valid`, `invalid`, `catch_all`, `disposable`, `unknown`.
`unknown` results are not charged.

## Bulk verification

```python
# From a list
job = client.bulk.create(["jane@acme.com", "sam@example.org"], name="Webinar signups")

# Or from a file (CSV, TSV, TXT or XLSX; the email column is detected automatically)
job = client.bulk.upload("contacts.csv", name="CRM export")

# Poll until the job is completed or failed
job = client.bulk.wait(job["id"], poll_interval=5, on_progress=lambda j: print(j["percent"], "%"))
print(job["counts"])  # {'valid': ..., 'invalid': ..., 'catch_all': ..., ...}

# Download results as CSV text
csv_text = client.bulk.download(job["id"], filter="safe")
open("safe.csv", "w").write(csv_text)
```

Download filters: `all` (default), `valid`, `safe` (valid, not role, not disposable),
`catch_all`, `invalid` (invalid and disposable), `unknown`, `partial` (rows processed so far,
available while the job is running). Duplicates are removed before credits are reserved, and
`unknown` results are refunded when the job completes.

## Account balance

```python
print(client.account.get())
# {'email': 'you@company.com', 'credits': 19873, 'email_verified': True, 'bulk_jobs': 4, 'webhook_url': None}
```

## Webhooks

When a bulk job finishes VeriBulk sends `POST` with the event `bulk.completed`, signed with your
webhook secret in the `X-VeriBulk-Signature: sha256=...` header (HMAC SHA-256 of the raw body).

```python
from flask import Flask, request, abort
from veribulk import construct_event, SignatureVerificationError

app = Flask(__name__)

@app.post("/veribulk/webhook")
def veribulk_webhook():
    try:
        event = construct_event(
            request.get_data(),  # raw bytes, not parsed JSON
            request.headers.get("X-VeriBulk-Signature", ""),
            "YOUR_WEBHOOK_SECRET",
        )
    except SignatureVerificationError:
        abort(400)
    if event["event"] == "bulk.completed":
        job = event["data"]
        print("Job finished:", job["id"], job["counts"])
    return "", 204
```

## CLI

```bash
export VERIBULK_API_KEY=YOUR_API_KEY

veribulk verify jane@acme.com sam@example.org
veribulk verify --json jane@acme.com
veribulk account

veribulk bulk --file contacts.csv --name "CRM export"
veribulk bulk --file contacts.csv --wait --filter safe -o safe.csv
veribulk status 6f0c...
veribulk download 6f0c... --filter catch_all -o catch_all.csv
```

## Errors

All exceptions inherit from `veribulk.VeriBulkError`. API errors expose `status_code`, `code`
and `response`.

| HTTP | Exception | Codes |
|------|-----------|-------|
| 400 | `ValidationError` | `missing_email`, `invalid_json`, `missing_emails`, `invalid_file`, `invalid_filter` |
| 401 | `AuthenticationError` | `missing_api_key`, `invalid_api_key` |
| 402 | `InsufficientCreditsError` | `insufficient_credits` |
| 404 | `NotFoundError` | `not_found` |
| 409 | `NotReadyError` | `not_ready` |
| 429 | `RateLimitError` | |

Network failures raise `veribulk.ConnectionError`; `bulk.wait()` raises `veribulk.TimeoutError`.

```python
from veribulk import AuthenticationError, InsufficientCreditsError

try:
    client.verify("jane@acme.com")
except AuthenticationError as e:
    print("Check your API key:", e.code)
except InsufficientCreditsError:
    print("Top up credits")
```

## Links

- [VeriBulk](https://veribulk.com/?utm_source=github&utm_medium=sdk&utm_campaign=veribulk_python): bulk email verification with one-time credit packs, no subscription
- [API documentation](https://veribulk.com/api-docs/?utm_source=github&utm_medium=sdk&utm_campaign=veribulk_python) and [OpenAPI 3.1 spec](https://veribulk.com/openapi.yaml)
- [Pricing](https://veribulk.com/pricing/?utm_source=github&utm_medium=sdk&utm_campaign=veribulk_python): from $5 for 20,000 credits, credits never expire
- [Free email verifier](https://veribulk.com/tools/email-verifier/?utm_source=github&utm_medium=sdk&utm_campaign=veribulk_python) and other free tools
- Node.js SDK: [veribulk-node](https://github.com/blureshot/veribulk-node)
- n8n node: [n8n-nodes-veribulk](https://github.com/blureshot/n8n-nodes-veribulk)
- Postman collection and examples: [veribulk-api](https://github.com/blureshot/veribulk-api)

## Development

```bash
python -m pip install -e . ruff build
ruff check .
python -m unittest discover -s tests -v
python -m build
```

## License

MIT, see [LICENSE](LICENSE). Support: support@veribulk.com
