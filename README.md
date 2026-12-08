# Texas Gas Service for Home Assistant

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=pjolivon&repository=ha-texasgasservice&category=integration)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A custom Home Assistant integration for **Texas Gas Service** (a ONE Gas
subsidiary — the same backend also serves Kansas Gas Service and Oklahoma
Natural Gas customers). It polls your account summary and billing/usage
history and exposes them as sensors, with usage/cost history importable into
the Energy dashboard.

> **Unofficial.** This integration is not affiliated with, endorsed by, or
> supported by Texas Gas Service or ONE Gas. It was built by reverse
> engineering the customer portal's own web app, since no public API exists.
> Endpoints and response shapes may change or break without notice, and use
> of this integration may be subject to your utility's Terms of Service.
> **Use at your own risk.**

## Why a session token instead of username/password?

The portal gates login behind Google reCAPTCHA Enterprise, so this
integration cannot — and will not — automate the login form. Instead, you
capture a session token (the `ogtoken` cookie) once from a real browser
login, and paste it into the config flow. The integration then keeps that
session alive on its own by polling every 5 minutes, adopting each
refreshed token the portal hands back (a "sliding session"). If the session
ever lapses, Home Assistant will prompt you to repeat the steps below.

## Entities

| Entity name | Description |
| --- | --- |
| Latest Billed Usage | Usage for the most recent billing cycle |
| Latest Bill Amount | Charge for the most recent billing cycle |
| Meter Serial Number | Physical meter serial number (diagnostic) |
| Amount Due | Total amount currently due |
| Bill Due Date | Due date of the current bill |
| Debug | Raw last-poll payload, for troubleshooting (diagnostic) |
| Autopay Enabled | Autopay (bank draft or card) enrollment (diagnostic) |
| Payment Arrangement Active | Active payment arrangement |

All entities are grouped under a single "Gas Meter" device.

Up to 13 months of billing-cycle usage and cost history is also imported into
Home Assistant's long-term statistics on setup, so it's available in
History/Statistics graphs and — once your account's usage unit is a
recognized gas-volume unit — selectable as an Energy dashboard gas source.

## Installation

### HACS (custom repository)

1. In HACS, go to **Integrations → ⋮ → Custom repositories**.
2. Add `https://github.com/pjolivon/ha-texasgasservice` as an **Integration**.
3. Install **Texas Gas Service**, then restart Home Assistant.

### Manual

Copy `custom_components/texasgasservice` into your Home Assistant `config/custom_components/` directory, then restart Home Assistant.

## Configuration

Configuration is done entirely through the UI (**Settings → Devices & Services → Add Integration → Texas Gas Service**).

You'll need:

1. Your **billing account number**, as printed on your bill (e.g. `912345678-1234567`).
2. A **session token**, captured from a real browser login:
   1. Open [texasgasservice.com/login](https://www.texasgasservice.com/login) and log in.
   2. Open Developer Tools (F12, or right-click → Inspect).
   3. Go to the **Application** tab (Chrome/Edge) or **Storage** tab (Firefox).
   4. Expand **Cookies** and select `www.texasgasservice.com`.
   5. Find the cookie named `ogtoken` and copy its value.
   6. Paste that value into the **Session Token** field.

If the session ever expires, Home Assistant will trigger a re-authentication flow asking you to repeat step 2.

## Limitations

- Response field names and shapes were read out of the portal's own JS bundle and confirmed against live error responses, but not all of them have been verified against a real account's data — see comments in `api.py` for what's confirmed vs. inferred.
- The API only returns per-billing-cycle totals; there's no hourly/daily usage granularity.
- Login cannot be automated (reCAPTCHA), so token capture is a manual, occasionally-repeated step.

## Contributing

Issues and PRs welcome at [github.com/pjolivon/ha-texasgasservice](https://github.com/pjolivon/ha-texasgasservice/issues).
