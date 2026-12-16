"""Indicators for finding potentially duplicate and incomplete counterparties."""

from collections import defaultdict
import re
import unicodedata
from types import SimpleNamespace

from app.models.reference import CounterpartyDB, CounterpartyDetailsDraftDB, DetailsIPDB, DetailsLLCDB, DetailsPhysDB


def _present(value):
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def _name(value):
    value = unicodedata.normalize("NFKC", value or "").casefold().replace("ё", "е")
    return " ".join(re.findall(r"\w+", value, flags=re.UNICODE))


def _identifier(value):
    # Only remove whitespace: malformed values must not accidentally match valid identifiers.
    return re.sub(r"\s+", "", value or "")


def counterparty_quality(db, counterparties=None):
    """Calculate indicators across the whole tenant, irrespective of list filters."""
    if counterparties is None:
        counterparties = db.query(CounterpartyDB).all()
    if not counterparties:
        return {}

    details_by_type = {}
    for kind, model, id_column in (
        ("LLC", DetailsLLCDB, DetailsLLCDB.counterparties_id),
        ("IP", DetailsIPDB, DetailsIPDB.counterparty_id),
        ("PHYSIC", DetailsPhysDB, DetailsPhysDB.counterparty_id),
    ):
        # Multiple legacy detail records are kept for matching rather than silently ignored.
        rows = db.query(model).all()
        by_id = defaultdict(list)
        for row in rows:
            by_id[getattr(row, id_column.key)].append(row)
        details_by_type[kind] = by_id

    for draft in db.query(CounterpartyDetailsDraftDB).all():
        if draft.type in details_by_type and not details_by_type[draft.type].get(draft.counterparty_id):
            details_by_type[draft.type][draft.counterparty_id].append(SimpleNamespace(**(draft.data or {})))

    index = defaultdict(set)
    records = {cp.id: cp for cp in counterparties}
    for cp in counterparties:
        if cp.type not in details_by_type:
            continue
        identifier_fields = {"LLC": ("inn", "ogrn"), "IP": ("inn", "ogrnip"), "PHYSIC": ("inn",)}
        for details in details_by_type[cp.type].get(cp.id, []):
            for field in identifier_fields[cp.type]:
                value = _identifier(getattr(details, field, None))
                if value:
                    index[(cp.type, field, value)].add(cp.id)
        # Name matches for people alone create too many false positives.
        if cp.type in ("LLC", "IP"):
            for value in (cp.short_name, cp.full_name):
                normalized = _name(value)
                if len(normalized) >= 3:
                    index[(cp.type, "name", normalized)].add(cp.id)

    matches = defaultdict(lambda: defaultdict(set))
    for (_, field, _), ids in index.items():
        if len(ids) > 1:
            for cp_id in ids:
                for other_id in ids - {cp_id}:
                    matches[cp_id][other_id].add(field)

    result = {}
    for cp in counterparties:
        fields = ["short_name", "full_name"]
        detail_fields = {
            "LLC": ("inn", "kpp", "ogrn", "legal_address", "director_person_id"),
            "IP": ("inn", "ogrnip", "person_id"),
            "PHYSIC": ("person_id",),
        }.get(cp.type, ())
        missing = [field for field in fields if not _present(getattr(cp, field, None))]
        details = details_by_type.get(cp.type, {}).get(cp.id, [])
        # A complete set of details must come from one row, not a combination of rows.
        missing_by_row = [
            [field for field in detail_fields if not _present(getattr(row, field, None))]
            for row in details
        ]
        missing += min(missing_by_row, key=len) if missing_by_row else list(detail_fields)
        duplicates = [
            {"id": other_id, "type": records[other_id].type,
             "short_name": records[other_id].short_name, "full_name": records[other_id].full_name,
             "matched_fields": sorted(fields)}
            for other_id, fields in sorted(matches[cp.id].items())
        ]
        result[cp.id] = {
            "possible_duplicate": bool(duplicates),
            "possible_duplicates": duplicates,
            "has_missing_data": bool(missing),
            "missing_fields": missing,
        }
    return result
