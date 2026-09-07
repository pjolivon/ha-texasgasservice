#!/usr/bin/env python3
"""Standalone diagnostic for the Texas Gas Service / ONE Gas ldcapi backend.

Run this directly (not through Home Assistant). It takes your already-
captured ogtoken cookie value (getpass-hidden, never echoed) and tries
several request variants against getaccountsummary to narrow down why it's
404ing, since that's only visible on the wire and not from the JS alone.

    python3 tgs_diag.py
"""
import getpass
import sys

try:
    import requests
except ImportError:
    sys.exit("This script needs the 'requests' package: pip3 install requests")

BASE_V1 = "https://ldcapi.texasgasservice.com/api/v1/"
BASE_LEGACY = "https://api.texasgasservice.com/api/"
BASE_NO_VERSION = "https://ldcapi.texasgasservice.com/api/"


def show(label, resp):
    print(f"\n[{label}]")
    print(f"  URL: {resp.request.method} {resp.url}")
    print(f"  status: {resp.status_code}")
    interesting = {
        k: v
        for k, v in resp.headers.items()
        if k.lower()
        in (
            "server",
            "cf-ray",
            "x-powered-by",
            "authorization-token",
            "www-authenticate",
            "x-amzn-requestid",
            "x-azure-ref",
            "content-type",
        )
    }
    if interesting:
        print(f"  headers of interest: {interesting}")
    body = resp.text
    print(f"  body ({len(body)} bytes): {body[:500]!r}")


def main():
    token = getpass.getpass("Session token (ogtoken cookie value): ").strip()
    billing_account_number = input("Billing account number (digits only is fine): ").strip()
    digits_only = "".join(c for c in billing_account_number if c.isdigit())

    session = requests.Session()
    base_headers = {
        "Authorization-Token": token,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    browser_like_headers = {
        **base_headers,
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
        "Origin": "https://www.texasgasservice.com",
        "Referer": "https://www.texasgasservice.com/",
    }
    body = {"billingAccountNumber": digits_only}

    # 1. Exactly what the integration currently does.
    try:
        r = session.post(BASE_V1 + "getaccountsummary", json=body, headers=base_headers, timeout=15)
        show("v1, current integration headers", r)
    except requests.RequestException as e:
        print(f"\n[v1, current integration headers] request failed: {e}")

    # 2. Same, but with realistic browser headers (User-Agent/Origin/Referer),
    #    in case a WAF/bot-mitigation layer is blocking on their absence.
    try:
        r = session.post(BASE_V1 + "getaccountsummary", json=body, headers=browser_like_headers, timeout=15)
        show("v1, browser-like headers", r)
    except requests.RequestException as e:
        print(f"\n[v1, browser-like headers] request failed: {e}")

    # 3. The "legacy" API host the app falls back to for some endpoints —
    #    in case getaccountsummary actually isn't a versioned-context call.
    try:
        r = session.post(BASE_LEGACY + "getaccountsummary", json=body, headers=browser_like_headers, timeout=15)
        show("legacy host, no version segment", r)
    except requests.RequestException as e:
        print(f"\n[legacy host] request failed: {e}")

    # 4. Same host, no /v1/ segment at all.
    try:
        r = session.post(BASE_NO_VERSION + "getaccountsummary", json=body, headers=browser_like_headers, timeout=15)
        show("ldcapi host, no version segment", r)
    except requests.RequestException as e:
        print(f"\n[ldcapi, no version] request failed: {e}")

    # 5. GET instead of POST, just in case.
    try:
        r = session.get(BASE_V1 + "getaccountsummary", headers=browser_like_headers, timeout=15)
        show("v1, GET instead of POST", r)
    except requests.RequestException as e:
        print(f"\n[v1, GET] request failed: {e}")


if __name__ == "__main__":
    main()
