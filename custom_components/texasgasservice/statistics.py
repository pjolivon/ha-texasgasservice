"""Long-term statistics backfill for Texas Gas Service usage history.

The API only ever returns per-billing-cycle totals (see const.py — there is
no hourly/daily granularity in this portal), so each statistic point here
represents one billing cycle, not a finer interval. Importing this history
via the recorder's external-statistics API makes it show up in History /
Statistics graphs, and — once the unit maps to a recognized gas-volume
unit — makes it selectable as an Energy dashboard gas source.
"""
from __future__ import annotations

import hashlib
import json
import logging

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData, StatisticMeanType, StatisticMetaData
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .util import parse_date_value

_LOGGER = logging.getLogger(__name__)

# HA's own gas-volume unit for this exact string ("100 Cubic Feet") is
# UnitOfVolume.CENTUM_CUBIC_FEET ("CCF"). Unknown unit strings are passed
# through as-is: the statistic is still recorded and viewable, it just won't
# be offered as an Energy dashboard gas source (which requires a known unit).
_UNIT_ALIASES = {"100 Cubic Feet": "CCF"}

# Recorder statistics metadata must specify unit_class since HA 2026.11
# (deprecated Oct 2025). It names the unit converter for the unit, or None
# when there is no compatible converter. Gas usage is a volume when the
# unit is a recognized volume unit; unknown units and the USD cost series
# have no converter, so they get None.
_VOLUME_UNITS = {"CCF", "ft\u00b3", "m\u00b3", "L", "mL", "gal", "fl. oz."}


def compute_usage_signature(usage: dict) -> str | None:
    """Hash of just the fields that feed the statistics series below, so a
    caller can skip the clear+rewrite on polls where nothing relevant to the
    stats actually changed (billing cycles post monthly, not every 15 min)."""
    details = usage.get("usageDetails") if isinstance(usage, dict) else None
    if not isinstance(details, list):
        return None
    relevant = [
        (d.get("chargeDate"), d.get("daysOfService"), d.get("billedUsage"), d.get("billedCharge"))
        for d in details
        if isinstance(d, dict)
    ]
    payload = json.dumps([usage.get("unitOfMeasure"), relevant], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def async_backfill_usage_statistics(hass: HomeAssistant, entry_id: str, usage: dict) -> None:
    """Import (or refresh) the account's usage/cost history as two external,
    cumulative ("sum") statistic series scoped to this config entry.

    Safe to call on every coordinator update: the whole history is
    recomputed from the API's current response and the entire prior series
    is cleared first, rather than relying on each point's charge date to
    stay a stable upsert key. The portal does reissue a cycle under a
    corrected chargeDate (e.g. an estimated date replaced by the actual
    billing date a poll or two later) — async_add_external_statistics
    upserts by (statistic_id, start), so a shifted date creates a brand-new
    row instead of replacing the old one, leaving a stale point with a
    stale cumulative sum wedged into the timeline. That stale point doesn't
    match any date in a fresh, correctly-summed series, so it lingers
    forever and makes the Energy dashboard compute a spurious negative dip
    (or matching spike) around it — confirmed live: leftover 2026-06-14 and
    2026-07-13 rows from before those cycles' chargeDates were corrected to
    06-15/07-15, sitting alongside the correct rows. Clearing first
    guarantees the recomputed, fully-fresh series is the only thing on
    record, at the cost of a full rewrite (a couple dozen rows at most)
    every ~15-minute poll instead of an incremental one.
    """
    details = usage.get("usageDetails") if isinstance(usage, dict) else None
    if not isinstance(details, list) or not details:
        return

    cycles = []
    for detail in details:
        if not isinstance(detail, dict):
            continue
        charge_date = parse_date_value(detail.get("chargeDate"))
        days = detail.get("daysOfService")
        if charge_date is None or not isinstance(days, (int, float)):
            continue
        bill_date = charge_date.replace(minute=0, second=0, microsecond=0)
        cycles.append((bill_date, detail.get("billedUsage"), detail.get("billedCharge")))

    if not cycles:
        return
    cycles.sort(key=lambda c: c[0])

    # entry_id is a ULID (uppercase Crockford base32) on current HA versions,
    # but statistic_id must be all-lowercase or async_add_external_statistics
    # rejects it with "Invalid statistic_id".
    entry_id = entry_id.lower()
    usage_stat_id = f"{DOMAIN}:{entry_id}_usage"
    cost_stat_id = f"{DOMAIN}:{entry_id}_cost"

    # Wipe any prior run's rows — including ones a since-corrected chargeDate
    # left orphaned — before writing the freshly recomputed series below.
    # async_clear_statistics is a Recorder-instance method, not a bare
    # function in the statistics module (unlike async_add_external_statistics
    # / get_last_statistics below) — get_instance(hass) is required.
    get_instance(hass).async_clear_statistics([usage_stat_id, cost_stat_id])

    usage_stats: list[StatisticData] = []
    cost_stats: list[StatisticData] = []
    usage_total = 0.0
    cost_total = 0.0
    for start, billed_usage, billed_charge in cycles:
        if isinstance(billed_usage, (int, float)):
            usage_total += billed_usage
            usage_stats.append({"start": start, "sum": usage_total})
        if isinstance(billed_charge, (int, float)):
            cost_total += billed_charge
            cost_stats.append({"start": start, "sum": cost_total})

    unit = usage.get("unitOfMeasure")
    unit = _UNIT_ALIASES.get(unit, unit)

    if usage_stats:
        async_add_external_statistics(
            hass,
            StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name="Texas Gas Service Usage",
                source=DOMAIN,
                statistic_id=usage_stat_id,
                unit_of_measurement=unit,
                unit_class="volume" if unit in _VOLUME_UNITS else None,
            ),
            usage_stats,
        )
    if cost_stats:
        async_add_external_statistics(
            hass,
            StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name="Texas Gas Service Cost",
                source=DOMAIN,
                statistic_id=cost_stat_id,
                unit_of_measurement="USD",
                unit_class=None,
            ),
            cost_stats,
        )
