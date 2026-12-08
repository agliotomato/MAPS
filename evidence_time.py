"""Filter evidence before model input without inventing publication times."""
from copy import deepcopy
from datetime import date, datetime, time, timedelta, timezone
import re
from zoneinfo import ZoneInfo


EXCLUSION_REASONS = {
    "published_after_cutoff": "질문 기준 시각과 같거나 이후 공개 자료이므로 판단에서 제외",
    "observed_after_cutoff": "질문 기준 이후 관측 자료이므로 판단에서 제외",
    "publication_time_unknown": "게시 시각을 확인할 수 없어 판단에서 제외",
    "publication_date_unverified": "게시일의 출처를 검증하지 못해 판단에서 제외",
    "publication_timezone_unknown": "게시일의 시간대가 미상이라 판단에서 제외",
    "publication_time_unknown_at_cutoff": "게시 날짜만 있어 기준 시각 이전 공개 여부가 미상인 자료 제외",
    "publication_interval_crosses_cutoff": "게시시각 범위 전체가 기준 시각 이전인지 확인되지 않아 제외",
}


def _aware_datetime(value):
    if not isinstance(value, str):
        raise ValueError("Publication timestamp must be explicit")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Evidence cutoff and timestamps must include timezone")
    return parsed


def publication_bounds(value, precision, zone_name=None):
    """Return local (inclusive start, exclusive end); end=None is an exact instant.

    Minute ranges last 60 elapsed seconds, days end at the next local midnight.
    Convert to UTC before comparing: same-ZoneInfo comparisons can ignore folds.
    Missing named zones are supported only for legacy offset timestamp/date input.
    """
    precision = {"day": "date", "second": "timestamp"}.get(precision, precision)
    if precision not in ("date", "minute", "timestamp"):
        raise ValueError("Unknown publication precision")
    zone = ZoneInfo(zone_name) if zone_name else None
    if precision == "date" and isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d{8}", value):
        if zone is None:
            raise ValueError("Publication date needs a named timezone")
        start = datetime.combine(date.fromisoformat(value), time.min, zone)
    else:
        start = _aware_datetime(value)
        if zone is not None:
            local = start.astimezone(zone)
            if local.utcoffset() != start.utcoffset():
                raise ValueError("Publication offset/timezone inconsistent")
            start = local
    if precision == "date":
        if start.time() != time.min:
            raise ValueError("Date precision must record local midnight and timezone")
        end = datetime.combine(start.date() + timedelta(days=1), time.min, start.tzinfo)
        # No guessed boundary for rare ambiguous/nonexistent local midnights.
        if zone is not None:
            for bound in (start, end):
                if (bound.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
                        != bound.replace(tzinfo=None)
                        or bound.replace(fold=0).utcoffset() != bound.replace(fold=1).utcoffset()):
                    raise ValueError("Ambiguous/nonexistent local day boundary")
    elif precision == "minute":
        if zone is None or start.second or start.microsecond:
            raise ValueError("Minute precision needs a named timezone and minute-aligned start")
        end = (start.astimezone(timezone.utc) + timedelta(minutes=1)).astimezone(zone)
    else:
        end = None
    return start, end


def publication_before_cutoff(start, end, cutoff):
    """Every possible publication instant must be strictly before cutoff."""
    cutoff = cutoff.astimezone(timezone.utc)
    return end.astimezone(timezone.utc) <= cutoff if end else start.astimezone(timezone.utc) < cutoff


def _publication_reason(source, cutoff):
    value = source.get("published_at")
    if not value:
        return "publication_time_unknown"
    if source.get("date_verified") is False:
        return "publication_date_unverified"
    precision = source.get("publication_precision") or (
        "date" if re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d{8}", value) else "timestamp")
    if precision in ("date", "day", "minute") and not source.get("publication_timezone"):
        return "publication_timezone_unknown"
    start, end = publication_bounds(value, precision, source.get("publication_timezone"))
    if publication_before_cutoff(start, end, cutoff):
        return None
    if start.astimezone(timezone.utc) >= cutoff.astimezone(timezone.utc):
        return "published_after_cutoff"
    return ("publication_time_unknown_at_cutoff" if precision in ("date", "day")
            else "publication_interval_crosses_cutoff")


def filter_evidence(evidence, as_of):
    """Return copies of eligible rows and only whitelisted metadata for exclusions.

    Timestamps must be strictly before cutoff. Minute/day ranges require
    a source timezone and their exclusive end at or before cutoff.
    This checks recorded times, not historical page
    versions, statistical vintages, relevance, or factual correctness.
    """
    cutoff = _aware_datetime(as_of)
    visible, excluded = [], []
    for raw in evidence:
        source = deepcopy(raw)
        reason = _publication_reason(source, cutoff)
        value = source.get("data_as_of")
        if value:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                observed_day = date.fromisoformat(value)
                future = observed_day > cutoff.date()
            else:
                observed = _aware_datetime(value)
                observed_day = observed.astimezone(cutoff.tzinfo).date()
                future = observed > cutoff
            if future and reason is None:
                reason = "observed_after_cutoff"
            source["observation_scope"] = "prior_date" if observed_day < cutoff.date() else "cutoff_date"
        if reason:
            excluded.append({"id": raw["id"], "published_at": raw.get("published_at"),
                             **({"data_as_of": raw["data_as_of"]} if "data_as_of" in raw else {}),
                             **({"publication_timezone": raw["publication_timezone"]}
                                if "publication_timezone" in raw else {}),
                             **({"publication_precision": raw["publication_precision"]}
                                if "publication_precision" in raw else {}),
                             "reason": reason})
        else:
            visible.append(source)
    return visible, excluded
