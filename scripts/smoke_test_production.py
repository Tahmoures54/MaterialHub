#!/usr/bin/env python3
"""Production smoke test for MaterialHub deployments.

Automates the "Production runtime" checklist items from issue #9:
  - Verify /health/live and /health/ready on the deployed target
  - Confirm TLS, HSTS, canonical URL and security headers
  - Verify public routes (landing, contact, robots.txt, sitemap.xml)
  - Verify demo/pricing redirects
  - Capture request IDs from responses

Usage:
    python scripts/smoke_test_production.py https://material-hub-pied.vercel.app
    python scripts/smoke_test_production.py https://your-domain.com --verbose
    python scripts/smoke_test_production.py https://your-domain.com --json report.json

Exit code 0 = all checks passed; 1 = one or more checks failed.
"""
import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlparse

try:
    import requests
except ImportError:
    print("This script requires the 'requests' library: pip install requests", file=sys.stderr)
    sys.exit(2)


@dataclass
class CheckResult:
    name: str
    passed: bool
    details: str = ""
    duration_ms: float = 0.0
    response_code: Optional[int] = None


@dataclass
class SmokeReport:
    target_url: str
    timestamp: str
    results: list = field(default_factory(list)
    
    @property
    def passed_count(self):
        return sum(1 for r in self.results if r.passed)

    @property
    def failed_count(self):
        return sum(1 for r in self.results if not r.passed)

    @property
    def all_passed(self):
        return self.failed_count == 0


def check_health_endpoints(base_url: str) -> list:
    """Verify /health, /health/live, /health/ready."""
    results = []

    for path, expected_key, expected_value in [
        ("/health", "status", "ok"),
        ("/health/live", "check", "liveness"),
        ("/health/ready", "status", "ready"),
    ]:
        url = urljoin(base_url, path)
        start = time.perf_counter()
        try:
            resp = requests.get(url, timeout=15)
            duration = (time.perf_counter() - start) * 1000
            if resp.status_code != 200:
                results.append(CheckResult(
                    name=f"GET {path}",
                    passed=False,
                    details=f"Expected 200, got {resp.status_code}",
                    duration_ms=round(duration, 1),
                    response_code=resp.status_code,
                ))
                continue
            body = resp.json()
            actual = body.get(expected_key)
            passed = actual == expected_value
            results.append(CheckResult(
                name=f"GET {path}",
                passed=passed,
                details=f"{expected_key}={actual!r} (expected {expected_value!r})" if not passed else "OK",
                duration_ms=round(duration, 1),
                response_code=resp.status_code,
            ))
        except Exception as exc:
            duration = (time.perf_counter() - start) * 1000
            results.append(CheckResult(
                name=f"GET {path}",
                passed=False,
                details=f"Exception: {exc}",
                duration_ms=round(duration, 1),
            ))

    return results


def check_security_headers(base_url: str) -> list:
    """Verify TLS, HSTS, CSP, and other security headers."""
    results = []
    parsed = urlparse(base_url)
    is_https = parsed.scheme == "https"

    # TLS check
    results.append(CheckResult(
        name="TLS (HTTPS)",
        passed=is_https,
        details="HTTPS scheme detected" if is_https else "URL is not HTTPS — production must use TLS",
    ))

    if not is_https:
        return results

    # Fetch the homepage and check headers
    start = time.perf_counter()
    try:
        resp = requests.get(base_url, timeout=15, allow_redirects=False)
        duration = (time.perf_counter() - start) * 1000
        headers = resp.headers

        required_headers = {
            "Strict-Transport-Security": "max-age=",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "SAMEORIGIN",
            "Referrer-Policy": "strict-origin",
            "Content-Security-Policy": "default-src",
        }

        for header, expected_fragment in required_headers.items():
            actual = headers.get(header, "")
            passed = expected_fragment.lower() in actual.lower()
            results.append(CheckResult(
                name=f"Header: {header}",
                passed=passed,
                details=f"{actual[:80]}" if actual else "MISSING",
                duration_ms=round(duration, 1) if header == "Strict-Transport-Security" else 0,
                response_code=resp.status_code,
            ))

        # Check for request ID header
        request_id = headers.get("X-Request-ID", "")
        results.append(CheckResult(
            name="X-Request-ID",
            passed=bool(request_id),
            details=f"{request_id[:40]}" if request_id else "MISSING — every response should carry a request ID for traceability",
        ))

    except Exception as exc:
        results.append(CheckResult(
            name="Security headers",
            passed=False,
            details=f"Exception: {exc}",
        ))

    return results


def check_public_routes(base_url: str) -> list:
    """Verify public routes return expected status codes."""
    results = []

    checks = [
        ("/", 200, b"MaterialHub"),
        ("/contact", 200, None),
        ("/robots.txt", 200, b"Disallow: /admin"),
        ("/sitemap.xml", 200, b"<urlset"),
        ("/getting-started", 200, None),
        ("/about", 200, None),
        ("/privacy_policy", 200, None),
        ("/terms_of_service", 200, None),
    ]

    for path, expected_code, expected_content in checks:
        url = urljoin(base_url, path)
        start = time.perf_counter()
        try:
            resp = requests.get(url, timeout=15, allow_redirects=True)
            duration = (time.perf_counter() - start) * 1000
            code_ok = resp.status_code == expected_code
            content_ok = True
            if expected_content is not None:
                content_ok = expected_content in resp.content
            passed = code_ok and content_ok
            details = f"HTTP {resp.status_code}"
            if not content_ok:
                details += f" (content check failed: expected {expected_content!r} not in body)"
            results.append(CheckResult(
                name=f"GET {path}",
                passed=passed,
                details=details,
                duration_ms=round(duration, 1),
                response_code=resp.status_code,
            ))
        except Exception as exc:
            results.append(CheckResult(
                name=f"GET {path}",
                passed=False,
                details=f"Exception: {exc}",
            ))

    return results


def check_redirects(base_url: str) -> list:
    """Verify demo and pricing redirects."""
    results = []

    redirect_checks = [
        ("/demo", 302, "/#sample-workflow"),
        ("/pricing", 302, "/auth/login"),
        ("/register", 302, "/auth/register"),
        ("/login", 302, "/auth/login"),
        ("/dashboard", 302, None),  # redirects to workspace, requires login
    ]

    for path, expected_code, expected_location_fragment in redirect_checks:
        url = urljoin(base_url, path)
        start = time.perf_counter()
        try:
            resp = requests.get(url, timeout=15, allow_redirects=False)
            duration = (time.perf_counter() - start) * 1000
            code_ok = resp.status_code == expected_code
            location = resp.headers.get("Location", "")
            location_ok = True
            if expected_location_fragment:
                location_ok = expected_location_fragment in location
            passed = code_ok and location_ok
            details = f"HTTP {resp.status_code} → {location[:60]}"
            if not code_ok:
                details += f" (expected {expected_code})"
            if not location_ok:
                details += f" (expected Location to contain {expected_location_fragment!r})"
            results.append(CheckResult(
                name=f"GET {path} (redirect)",
                passed=passed,
                details=details,
                duration_ms=round(duration, 1),
                response_code=resp.status_code,
            ))
        except Exception as exc:
            results.append(CheckResult(
                name=f"GET {path} (redirect)",
                passed=False,
                details=f"Exception: {exc}",
            ))

    return results


def check_workspace_requires_auth(base_url: str) -> list:
    """Verify /workspace/ requires authentication."""
    results = []
    url = urljoin(base_url, "/workspace/")
    start = time.perf_counter()
    try:
        resp = requests.get(url, timeout=15, allow_redirects=False)
        duration = (time.perf_counter() - start) * 1000
        # Should redirect to login (302) or return 401
        passed = resp.status_code in (302, 401)
        details = f"HTTP {resp.status_code}"
        if resp.status_code == 302:
            location = resp.headers.get("Location", "")
            details += f" → {location[:60]}"
        results.append(CheckResult(
            name="GET /workspace/ (auth required)",
            passed=passed,
            details=details,
            duration_ms=round(duration, 1),
            response_code=resp.status_code,
        ))
    except Exception as exc:
        results.append(CheckResult(
            name="GET /workspace/ (auth required)",
            passed=False,
            details=f"Exception: {exc}",
        ))
    return results


def check_metrics_endpoint(base_url: str) -> list:
    """Verify /metrics endpoint is accessible."""
    results = []
    url = urljoin(base_url, "/metrics")
    start = time.perf_counter()
    try:
        resp = requests.get(url, timeout=15)
        duration = (time.perf_counter() - start) * 1000
        # Metrics may be 200 or 503 if prometheus_client is not configured
        passed = resp.status_code in (200, 503)
        details = f"HTTP {resp.status_code}"
        if resp.status_code == 200:
            content_type = resp.headers.get("Content-Type", "")
            details += f" ({content_type})"
        results.append(CheckResult(
            name="GET /metrics",
            passed=passed,
            details=details,
            duration_ms=round(duration, 1),
            response_code=resp.status_code,
        ))
    except Exception as exc:
        results.append(CheckResult(
            name="GET /metrics",
            passed=False,
            details=f"Exception: {exc}",
        ))
    return results


def run_smoke_test(base_url: str, verbose: bool = False) -> SmokeReport:
    """Run all smoke test checks and return a structured report."""
    base_url = base_url.rstrip("/") + "/"
    report = SmokeReport(
        target_url=base_url,
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )

    print(f"\n{'=' * 60}")
    print(f"MaterialHub Production Smoke Test")
    print(f"Target: {base_url}")
    print(f"Time:   {report.timestamp}")
    print(f"{'=' * 60}\n")

    check_groups = [
        ("Health Endpoints", check_health_endpoints),
        ("Security Headers", check_security_headers),
        ("Public Routes", check_public_routes),
        ("Redirects", check_redirects),
        ("Auth Required", check_workspace_requires_auth),
        ("Metrics", check_metrics_endpoint),
    ]

    for group_name, check_fn in check_groups:
        print(f"\n--- {group_name} ---")
        try:
            results = check_fn(base_url)
        except Exception as exc:
            results = [CheckResult(
                name=group_name,
                passed=False,
                details=f"Check group failed: {exc}",
            )]

        for result in results:
            report.results.append(result)
            status = "✅ PASS" if result.passed else "❌ FAIL"
            print(f"  {status}  {result.name}")
            if verbose or not result.passed:
                if result.details:
                    print(f"          {result.details}")
                if result.duration_ms > 0:
                    print(f"          ({result.duration_ms:.0f}ms)")

    # Summary
    print(f"\n{'=' * 60}")
    print(f"SUMMARY: {report.passed_count} passed, {report.failed_count} failed")
    if report.all_passed:
        print("✅ All checks passed — deployment is ready for go-live acceptance testing.")
    else:
        print("❌ Some checks failed — review the output above before proceeding.")
    print(f"{'=' * 60}\n")

    return report


def main():
    parser = argparse.ArgumentParser(
        description="Run production smoke tests against a MaterialHub deployment."
    )
    parser.add_argument(
        "url",
        help="Base URL of the deployment (e.g., https://material-hub-pied.vercel.app)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show details for passing checks too",
    )
    parser.add_argument(
        "--json", "-j",
        metavar="FILE",
        help="Write a JSON report to FILE",
    )
    args = parser.parse_args()

    if not args.url.startswith(("http://", "https://")):
        print("Error: URL must start with http:// or https://", file=sys.stderr)
        sys.exit(2)

    report = run_smoke_test(args.url, verbose=args.verbose)

    if args.json:
        report_data = {
            "target_url": report.target_url,
            "timestamp": report.timestamp,
            "summary": {
                "total": len(report.results),
                "passed": report.passed_count,
                "failed": report.failed_count,
            },
            "results": [
                {
                    "name": r.name,
                    "passed": r.passed,
                    "details": r.details,
                    "duration_ms": r.duration_ms,
                    "response_code": r.response_code,
                }
                for r in report.results
            ],
        }
        with open(args.json, "w") as f:
            json.dump(report_data, f, indent=2)
        print(f"JSON report written to: {args.json}")

    sys.exit(0 if report.all_passed else 1)


if __name__ == "__main__":
    main()
