from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, List, Optional, Sequence

from . import __version__
from .client import DEFAULT_BASE_URL, VeriBulk
from .errors import VeriBulkError

FILTERS = ("all", "valid", "safe", "catch_all", "invalid", "unknown", "partial")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="veribulk",
        description="VeriBulk email verification API from the command line (https://veribulk.com)",
    )
    parser.add_argument("--version", action="version", version=f"veribulk {__version__}")
    parser.add_argument(
        "--api-key", default=os.getenv("VERIBULK_API_KEY"), help="Defaults to VERIBULK_API_KEY"
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("VERIBULK_BASE_URL", DEFAULT_BASE_URL),
        help=argparse.SUPPRESS,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    verify = sub.add_parser("verify", help="Verify one or more addresses (one request each)")
    verify.add_argument("emails", nargs="+", metavar="EMAIL")
    verify.add_argument("--json", action="store_true", help="Print full JSON results")

    sub.add_parser("account", help="Show credit balance and account details")

    bulk = sub.add_parser("bulk", help="Create a bulk job from a file or a list of addresses")
    source = bulk.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="CSV, TSV, TXT or XLSX file")
    source.add_argument("--emails", nargs="+", metavar="EMAIL")
    bulk.add_argument("--name")
    bulk.add_argument("--wait", action="store_true", help="Wait until the job finishes")
    bulk.add_argument("--output", "-o", type=Path, help="With --wait: save results CSV here")
    bulk.add_argument("--filter", choices=FILTERS, default="all")

    status = sub.add_parser("status", help="Show bulk job status")
    status.add_argument("job_id")

    download = sub.add_parser("download", help="Download bulk results as CSV")
    download.add_argument("job_id")
    download.add_argument("--filter", choices=FILTERS, default="all")
    download.add_argument("--output", "-o", type=Path, help="Defaults to stdout")
    return parser


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _progress(job: Any) -> None:
    print(
        f"{job.get('status')}: {job.get('processed', 0)}/{job.get('total', 0)} "
        f"({job.get('percent', 0)}%)",
        file=sys.stderr,
    )


def _write_csv(text: str, output: Optional[Path]) -> None:
    if output:
        output.write_text(text, encoding="utf-8")
        print(f"Saved {output}", file=sys.stderr)
    else:
        sys.stdout.write(text)


def main(argv: Optional[Sequence[str]] = None, client: Optional[VeriBulk] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if client is None:
            if not args.api_key:
                print("error: set VERIBULK_API_KEY or pass --api-key", file=sys.stderr)
                return 2
            client = VeriBulk(args.api_key, base_url=args.base_url)

        if args.command == "verify":
            results: List[Any] = [client.verify(email) for email in args.emails]
            if args.json:
                _print_json(results if len(results) > 1 else results[0])
            else:
                for r in results:
                    print(
                        f"{r.get('email')}\t{r.get('status')}\t{r.get('reason', '')}"
                        f"\tscore={r.get('score', '')}\tsafe_to_send={r.get('safe_to_send')}"
                    )
        elif args.command == "account":
            _print_json(client.account.get())
        elif args.command == "bulk":
            if args.file:
                job = client.bulk.upload(args.file, name=args.name)
            else:
                job = client.bulk.create(args.emails, name=args.name)
            if args.wait:
                job = client.bulk.wait(job["id"], on_progress=_progress)
                _print_json(job)
                if job.get("status") == "completed" and args.output:
                    _write_csv(client.bulk.download(job["id"], filter=args.filter), args.output)
            else:
                _print_json(job)
        elif args.command == "status":
            _print_json(client.bulk.get(args.job_id))
        elif args.command == "download":
            _write_csv(client.bulk.download(args.job_id, filter=args.filter), args.output)
    except VeriBulkError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
