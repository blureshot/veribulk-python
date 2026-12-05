import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from veribulk import (
    AuthenticationError,
    InsufficientCreditsError,
    NotFoundError,
    NotReadyError,
    SignatureVerificationError,
    TimeoutError,
    ValidationError,
    VeriBulk,
    compute_signature,
    construct_event,
    verify_signature,
)
from veribulk.cli import main

VERIFY_OK = {
    "email": "jane@acme.com",
    "status": "valid",
    "reason": "mailbox_accepts_mail",
    "score": 97,
    "safe_to_send": True,
    "credits_charged": 1,
}


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses) or [(200, {"ok": True})]
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, headers, body, timeout))
        status, payload = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        return status, {}, raw


def client_with(*responses):
    transport = FakeTransport(*responses)
    client = VeriBulk("vb_test", transport=transport)
    client._sleep = lambda _s: None
    return client, transport


class ClientTests(unittest.TestCase):
    def test_verify_posts_json_with_bearer_key(self):
        client, t = client_with((200, VERIFY_OK))
        result = client.verify(" jane@acme.com ")
        method, url, headers, body, _ = t.calls[0]
        self.assertEqual((method, url), ("POST", "https://veribulk.com/v1/verify"))
        self.assertEqual(headers["Authorization"], "Bearer vb_test")
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(json.loads(body), {"email": "jane@acme.com"})
        self.assertEqual(result["status"], "valid")

    def test_api_key_from_environment(self):
        os.environ["VERIBULK_API_KEY"] = "vb_env"
        try:
            self.assertEqual(VeriBulk(transport=FakeTransport()).api_key, "vb_env")
        finally:
            del os.environ["VERIBULK_API_KEY"]

    def test_missing_key_raises(self):
        os.environ.pop("VERIBULK_API_KEY", None)
        with self.assertRaises(ValueError):
            VeriBulk()

    def test_bulk_create_sends_name_and_emails(self):
        client, t = client_with((201, {"id": "job-1", "status": "queued"}))
        job = client.bulk.create(["a@x.com", "b@y.org"], name="Signups")
        self.assertEqual(job["id"], "job-1")
        self.assertEqual(t.calls[0][1], "https://veribulk.com/v1/bulk")
        self.assertEqual(
            json.loads(t.calls[0][3]), {"emails": ["a@x.com", "b@y.org"], "name": "Signups"}
        )

    def test_bulk_create_rejects_empty_list(self):
        client, _ = client_with()
        with self.assertRaises(ValueError):
            client.bulk.create([])

    def test_bulk_upload_is_multipart(self):
        client, t = client_with((201, {"id": "job-2", "status": "queued"}))
        with tempfile.NamedTemporaryFile("wb", suffix=".csv", delete=False) as f:
            f.write(b"email\njane@acme.com\n")
        try:
            client.bulk.upload(f.name, name="List")
        finally:
            os.unlink(f.name)
        headers, body = t.calls[0][2], t.calls[0][3]
        self.assertTrue(headers["Content-Type"].startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="file"; filename="', body)
        self.assertIn(b"jane@acme.com", body)
        self.assertIn(b'name="name"\r\n\r\nList', body)

    def test_bulk_get_and_download(self):
        client, t = client_with((200, {"id": "j", "status": "running"}), (200, b"email,status\n"))
        self.assertEqual(client.bulk.get("j")["status"], "running")
        csv = client.bulk.download("j", filter="safe")
        self.assertEqual(csv, "email,status\n")
        self.assertEqual(t.calls[1][1], "https://veribulk.com/v1/bulk/j/download?filter=safe")

    def test_bulk_wait_polls_until_completed(self):
        client, t = client_with(
            (200, {"id": "j", "status": "queued"}),
            (200, {"id": "j", "status": "running", "percent": 50}),
            (200, {"id": "j", "status": "completed", "percent": 100}),
        )
        seen = []
        job = client.bulk.wait("j", poll_interval=0, on_progress=seen.append)
        self.assertEqual(job["status"], "completed")
        self.assertEqual(len(seen), 3)

    def test_bulk_wait_timeout(self):
        client, _ = client_with((200, {"id": "j", "status": "running"}))
        with self.assertRaises(TimeoutError):
            client.bulk.wait("j", poll_interval=0, timeout=-1)

    def test_account(self):
        client, t = client_with((200, {"credits": 200}))
        self.assertEqual(client.account.get()["credits"], 200)
        self.assertEqual(t.calls[0][:2], ("GET", "https://veribulk.com/v1/account"))

    def test_error_mapping(self):
        cases = [
            (400, "missing_email", ValidationError),
            (401, "invalid_api_key", AuthenticationError),
            (402, "insufficient_credits", InsufficientCreditsError),
            (404, "not_found", NotFoundError),
            (409, "not_ready", NotReadyError),
        ]
        for status, code, exc in cases:
            client, _ = client_with((status, {"error": {"code": code, "message": "m"}}))
            with self.assertRaises(exc) as ctx:
                client.account.get()
            self.assertEqual(ctx.exception.status_code, status)
            self.assertEqual(ctx.exception.code, code)

    def test_live_style_401_body(self):
        body = {
            "error": {
                "code": "missing_api_key",
                "message": "Send your API key as: Authorization: Bearer <key>.",
            }
        }
        client, _ = client_with((401, body))
        with self.assertRaises(AuthenticationError) as ctx:
            client.verify("jane@acme.com")
        self.assertIn("Authorization: Bearer", str(ctx.exception))

    def test_non_json_error(self):
        client, _ = client_with((502, b"<html>Bad gateway</html>"))
        with self.assertRaises(Exception) as ctx:
            client.account.get()
        self.assertEqual(ctx.exception.status_code, 502)


class WebhookTests(unittest.TestCase):
    secret = "whsec_test"
    body = b'{"event": "bulk.completed", "data": {"id": "j", "status": "completed"}}'

    def test_roundtrip(self):
        sig = compute_signature(self.body, self.secret)
        self.assertTrue(sig.startswith("sha256="))
        self.assertTrue(verify_signature(self.body, sig, self.secret))
        self.assertTrue(verify_signature(self.body, sig.split("=", 1)[1], self.secret))
        self.assertEqual(construct_event(self.body, sig, self.secret)["event"], "bulk.completed")

    def test_tampered(self):
        sig = compute_signature(self.body, self.secret)
        self.assertFalse(verify_signature(self.body + b" ", sig, self.secret))
        self.assertFalse(verify_signature(self.body, "", self.secret))
        with self.assertRaises(SignatureVerificationError):
            construct_event(self.body, "sha256=00", self.secret)


class CliTests(unittest.TestCase):
    def run_cli(self, argv, *responses):
        client, t = client_with(*responses)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv, client=client)
        return code, out.getvalue(), err.getvalue(), t

    def test_verify_table(self):
        code, out, _, _ = self.run_cli(["verify", "jane@acme.com"], (200, VERIFY_OK))
        self.assertEqual(code, 0)
        self.assertIn("jane@acme.com\tvalid\tmailbox_accepts_mail", out)

    def test_verify_json(self):
        code, out, _, _ = self.run_cli(["verify", "--json", "jane@acme.com"], (200, VERIFY_OK))
        self.assertEqual(json.loads(out)["score"], 97)

    def test_auth_error_exit_code(self):
        code, _, err, _ = self.run_cli(
            ["account"], (401, {"error": {"code": "invalid_api_key", "message": "Bad key"}})
        )
        self.assertEqual(code, 1)
        self.assertIn("invalid_api_key", err)

    def test_bulk_wait_download(self):
        with tempfile.TemporaryDirectory() as d:
            out_path = os.path.join(d, "out.csv")
            code, _, _, t = self.run_cli(
                ["bulk", "--emails", "a@x.com", "--wait", "-o", out_path, "--filter", "valid"],
                (201, {"id": "j", "status": "queued"}),
                (200, {"id": "j", "status": "completed"}),
                (200, b"email,status\na@x.com,valid\n"),
            )
            self.assertEqual(code, 0)
            with open(out_path) as f:
                self.assertIn("a@x.com,valid", f.read())
            self.assertTrue(t.calls[-1][1].endswith("filter=valid"))


if __name__ == "__main__":
    unittest.main()
