from __future__ import annotations

import json
import mimetypes
import os
import platform
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Tuple, Union, cast

from . import __version__
from .errors import STATUS_EXCEPTIONS, APIError, ConnectionError, TimeoutError
from .types import Account as AccountInfo
from .types import BulkJob, DownloadFilter, VerifyResult

DEFAULT_BASE_URL = "https://veribulk.com"

Transport = Callable[
    [str, str, Mapping[str, str], Optional[bytes], float],
    Tuple[int, Mapping[str, str], bytes],
]
PathLike = Union[str, "os.PathLike[str]"]


def _default_transport(
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: Optional[bytes],
    timeout: float,
) -> Tuple[int, Mapping[str, str], bytes]:
    request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers.items()), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers.items()), error.read()
    except (urllib.error.URLError, OSError) as error:
        raise ConnectionError(f"Could not connect to the VeriBulk API: {error}") from error


def _encode_multipart(
    fields: Mapping[str, str], file_field: str, filename: str, content: bytes
) -> Tuple[bytes, str]:
    boundary = f"veribulk-{uuid.uuid4().hex}"
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    parts = []
    for key, value in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        )
    safe_name = filename.replace('"', "")
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}"; filename="{safe_name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode()
        + content
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class _Resource:
    def __init__(self, client: "VeriBulk") -> None:
        self._client = client


class Bulk(_Resource):
    """Bulk verification jobs: create, poll, wait and download results."""

    def create(self, emails: Iterable[str], *, name: Optional[str] = None) -> BulkJob:
        """Create a job from a list of addresses. Duplicates are removed server-side."""
        payload: Dict[str, Any] = {"emails": [str(e) for e in emails]}
        if not payload["emails"]:
            raise ValueError("emails must contain at least one address")
        if name:
            payload["name"] = name
        return cast(BulkJob, self._client._request("POST", "/v1/bulk", json_body=payload))

    def upload(self, file: PathLike, *, name: Optional[str] = None) -> BulkJob:
        """Create a job from a CSV, TSV, TXT or XLSX file. The email column is detected."""
        path = os.fspath(file)
        with open(path, "rb") as handle:
            content = handle.read()
        fields = {"name": name} if name else {}
        body, content_type = _encode_multipart(fields, "file", os.path.basename(path), content)
        return cast(
            BulkJob,
            self._client._request("POST", "/v1/bulk", raw_body=body, content_type=content_type),
        )

    def get(self, job_id: str) -> BulkJob:
        """Return job status, progress and counts."""
        return cast(BulkJob, self._client._request("GET", f"/v1/bulk/{_quote(job_id)}"))

    def download(self, job_id: str, *, filter: DownloadFilter = "all") -> str:
        """Return results as CSV text.

        Columns: email, status, reason, score, safe_to_send, role, free, disposable, provider, mx.
        Use ``filter="partial"`` while a job is still running.
        """
        raw = self._client._request(
            "GET",
            f"/v1/bulk/{_quote(job_id)}/download",
            query={"filter": filter},
            expect_json=False,
        )
        return cast(bytes, raw).decode("utf-8")

    def wait(
        self,
        job_id: str,
        *,
        poll_interval: float = 5.0,
        timeout: Optional[float] = 3600.0,
        on_progress: Optional[Callable[[BulkJob], None]] = None,
    ) -> BulkJob:
        """Poll a job until it is ``completed`` or ``failed`` and return the final state."""
        started = time.monotonic()
        while True:
            job = self.get(job_id)
            if on_progress:
                on_progress(job)
            if job.get("status") in ("completed", "failed"):
                return job
            if timeout is not None and time.monotonic() - started > timeout:
                raise TimeoutError(f"Bulk job {job_id} did not finish within {timeout} seconds")
            self._client._sleep(poll_interval)


class Account(_Resource):
    def get(self) -> AccountInfo:
        """Return account email, credit balance, job count and webhook URL."""
        return cast(AccountInfo, self._client._request("GET", "/v1/account"))


def _quote(value: str) -> str:
    return urllib.parse.quote(str(value), safe="")


class VeriBulk:
    """Synchronous, dependency-free VeriBulk API client.

    >>> client = VeriBulk("vb_...")
    >>> client.verify("jane@acme.com")["status"]
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        transport: Optional[Transport] = None,
    ) -> None:
        api_key = api_key or os.getenv("VERIBULK_API_KEY")
        if not api_key:
            raise ValueError("api_key is required (or set VERIBULK_API_KEY)")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport or _default_transport
        self._sleep = time.sleep
        self.bulk = Bulk(self)
        self.account = Account(self)

    def verify(self, email: str) -> VerifyResult:
        """Verify one address. ``unknown`` results are not charged."""
        if not email or not str(email).strip():
            raise ValueError("email is required")
        return cast(
            VerifyResult,
            self._request("POST", "/v1/verify", json_body={"email": str(email).strip()}),
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Mapping[str, str]] = None,
        json_body: Optional[Mapping[str, Any]] = None,
        raw_body: Optional[bytes] = None,
        content_type: Optional[str] = None,
        expect_json: bool = True,
    ) -> Any:
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        headers = {
            "Accept": "application/json" if expect_json else "text/csv, application/json",
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": f"veribulk-python/{__version__} Python/{platform.python_version()}",
        }
        body = raw_body
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif content_type:
            headers["Content-Type"] = content_type
        status, response_headers, raw = self._transport(method, url, headers, body, self.timeout)
        if 200 <= status < 300:
            if not expect_json:
                return raw
            try:
                return json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise APIError(
                    "The VeriBulk API returned an invalid JSON response.", status_code=status
                ) from error
        self._raise_for_error(status, raw)

    @staticmethod
    def _raise_for_error(status: int, raw: bytes) -> None:
        payload: Any = None
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = None
        code = None
        message = None
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                code = error.get("code")
                message = error.get("message")
            elif isinstance(error, str):
                message = error
        exc = STATUS_EXCEPTIONS.get(status, APIError)
        raise exc(
            message or code or f"VeriBulk API error (HTTP {status})",
            status_code=status,
            code=code,
            response=payload if isinstance(payload, dict) else None,
        )
