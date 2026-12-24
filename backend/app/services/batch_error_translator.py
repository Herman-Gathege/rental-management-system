#backend/app/services/batch_error_translator.py
"""
User-friendly translations for batch-upload (payment) errors.

Backend routes raise HTTPException with raw detail strings; this module
maps those (and common substrings) to copy a landlord can act on. Patterns
are checked in order; the first match wins. Backreferences like {1} refer
to capture groups in the pattern.
"""
import re

# (pattern, friendly replacement). {1}, {2}... refer to capture groups.
MAP = [
    (
        r"tenant or lease not found",
        "This tenant or lease doesn't exist. Check the phone number or reference.",
    ),
    (
        r"invalid amount",
        "The amount in this row isn't a number. Remove any currency symbols (KES, $) or commas.",
    ),
    (
        r"duplicate reference",
        "This payment reference was already recorded. Skip this row if you've already uploaded it.",
    ),
    (
        r"A payment with reference '([^']+)' already exists",
        "Payment \\1 already exists in the system — skip this row.",
    ),
    (
        r"insufficient first payment: KES [\d,]+ is less than deposit balance KES [\d,]+",
        "The first payment must cover the full deposit amount. Add another row for the remaining deposit.",
    ),
    (
        r"insufficient first payment",
        "The first payment must cover the full deposit amount. Add another row for the remaining deposit.",
    ),
    (
        r"lease does not belong to tenant",
        "The lease you selected doesn't match this tenant. Choose a different lease.",
    ),
    (
        r"Could not read the statement file",
        "Could not read that file — check that the date and amount columns have valid values.",
    ),
    (
        r"No data rows found in the file",
        "No data rows found in the file.",
    ),
    (
        r"Please upload a \.csv or \.xlsx file",
        "Please upload a .csv or .xlsx statement file.",
    ),
]


def translate_error(detail: str) -> str:
    """Return a user-friendly version of a raw backend error detail."""
    if not detail:
        return detail
    for pattern, replacement in MAP:
        if re.search(pattern, detail, flags=re.IGNORECASE):
            return re.sub(
                pattern,
                replacement,
                detail,
                flags=re.IGNORECASE,
                count=1,
            )
    return detail


def translate_batch_errors(details) -> list:
    """Translate a list of {reference, reason} skipped-row dicts in place."""
    out = []
    for d in details or []:
        out.append({
            "reference": d.get("reference"),
            "reason": translate_error(d.get("reason", "")),
        })
    return out