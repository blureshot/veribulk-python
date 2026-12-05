from __future__ import annotations

from typing import Dict, List, Literal, Optional, TypedDict

VerifyStatus = Literal["valid", "invalid", "catch_all", "disposable", "unknown"]
JobStatus = Literal["queued", "running", "completed", "failed"]
DownloadFilter = Literal["all", "valid", "safe", "catch_all", "invalid", "unknown", "partial"]


class Checks(TypedDict, total=False):
    syntax: bool
    domain: Optional[bool]
    mx: Optional[bool]
    disposable: bool
    role: bool
    free: bool
    relay: bool
    smtp: Literal["accepted", "rejected", "catch_all", "unavailable", "not_probed"]


class Provider(TypedDict, total=False):
    name: str
    key: str


class VerifyResult(TypedDict, total=False):
    email: str
    status: VerifyStatus
    reason: str
    score: int
    safe_to_send: bool
    checks: Checks
    provider: Provider
    mx: List[str]
    suggestion: Optional[str]
    engine: str
    duration_ms: int
    credits_charged: int
    credits_remaining: int


class BulkJob(TypedDict, total=False):
    id: str
    name: str
    status: JobStatus
    total: int
    processed: int
    percent: int
    counts: Dict[str, int]
    duplicates_removed: int
    credits_charged: int
    credits_refunded: int
    download_url: Optional[str]
    created_at: str
    finished_at: Optional[str]


class Account(TypedDict, total=False):
    email: str
    credits: int
    email_verified: bool
    bulk_jobs: int
    webhook_url: Optional[str]
