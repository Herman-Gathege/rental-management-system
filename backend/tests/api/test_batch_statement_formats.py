# backend/tests/test_batch_statement_formats.py
"""Bank narration formats for the batch payment upload (Dec 2026).

Every format must yield the transaction code — it is the key matched against
the payment messages tenants forward on WhatsApp."""
import io
from types import SimpleNamespace

import pytest

from app.services.payment_batch_service import (
    parse_narration,
    parse_statement,
    _suggest_tenants,
)


@pytest.mark.parametrize("line, code, phone, name, fmt", [
    ("MPESA TO ACC 0100316372900 TLTKH2BBL6 TIMESTAMP: 254722400086 TO 0100316372900",
     "TLTKH2BBL6", "254722400086", None, "acc_timestamp"),
    ("MPESA SENDER ZEPHE RADUMA ODHIAMBO UK1P60EVU1 FROM 329329 TO 0100316372900",
     "UK1P60EVU1", None, "ZEPHE RADUMA ODHIAMBO", "mpesa_sender"),
    ("Transaction Reference: TKQAVB789U; MOBILE NO: 254716324944",
     "TKQAVB789U", "254716324944", None, "transaction_reference"),
    ("UAVO15EI8G 25479****032 - TIMOTHY **",
     "UAVO15EI8G", None, "TIMOTHY", "masked_phone"),
    ("PESA|00570002202611110954442VSJZH02 KINGPIN SOLUTIONS|0057",
     "00570002202611110954442VSJZH02", None, "KINGPIN SOLUTIONS", "pesalink"),
])
def test_known_formats_capture_code(line, code, phone, name, fmt):
    info = parse_narration(line)
    assert info["reference"] == code
    assert info["phone"] == phone
    assert info["payer_name"] == name
    assert info["format"] == fmt


def test_unknown_layout_still_finds_code_and_phone():
    info = parse_narration("NEW LAYOUT paid by 0712345678 ref ub7xk2lm9q thanks")
    assert info["reference"] == "UB7XK2LM9Q"
    assert info["phone"] == "0712345678"
    assert info["format"] == "unknown_layout"


def test_account_numbers_are_not_mistaken_for_codes():
    info = parse_narration("CHEQUE DEPOSIT 0100316372900")
    assert info["reference"] is None


def test_codes_are_upper_cased():
    info = parse_narration("Transaction Reference: tkqavb789u; MOBILE NO: 254716324944")
    assert info["reference"] == "TKQAVB789U"


def test_statement_with_mixed_formats():
    csv_bytes = (
        "Date,Transaction,Currency,Deposit\n"
        '29/04/2026,"MPESA TO ACC 0100316372900 TLTKH2BBL6 TIMESTAMP: 254722400086 TO 0100316372900",KES,"26,000.00"\n'
        '30/04/2026,"MPESA SENDER ZEPHE RADUMA ODHIAMBO UK1P60EVU1 FROM 329329 TO 0100316372900",KES,"12,000.00"\n'
        '01/05/2026,"UAVO15EI8G 25479****032 - TIMOTHY **",KES,"5,000.00"\n'
    ).encode()
    rows = parse_statement(csv_bytes)
    assert [r["reference"] for r in rows] == ["TLTKH2BBL6", "UK1P60EVU1", "UAVO15EI8G"]
    assert [r["amount"] for r in rows] == [26000.0, 12000.0, 5000.0]
    assert rows[1]["payer_name"] == "ZEPHE RADUMA ODHIAMBO"


def test_columns_found_by_header_name():
    csv_bytes = (
        "Value Date,Narration,Credit,Balance\n"
        '30/04/2026,"Transaction Reference: TKQAVB789U; MOBILE NO: 254716324944","12,000.00","90,000.00"\n'
    ).encode()
    rows = parse_statement(csv_bytes)
    assert rows[0]["reference"] == "TKQAVB789U"
    assert rows[0]["amount"] == 12000.0


def test_xlsx_statement():
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Date", "Transaction", "Currency", "Deposit"])
    ws.append(["30/04/2026", "MPESA SENDER JANE WANJIKU UK1P60EVU1 FROM 329329 TO 0100316372900", "KES", 12000])
    buf = io.BytesIO()
    wb.save(buf)
    rows = parse_statement(buf.getvalue())
    assert rows[0]["reference"] == "UK1P60EVU1"
    assert rows[0]["amount"] == 12000.0


def test_name_and_masked_phone_are_hints_only():
    tim = SimpleNamespace(id="t1", full_name="Timothy Otieno")
    jane = SimpleNamespace(id="t2", full_name="Jane Doe")
    hints = _suggest_tenants(
        [(tim, "0791234032"), (jane, "0791111111")], "TIMOTHY", "25479****032"
    )
    assert [h["tenant_id"] for h in hints] == ["t1"]
    assert set(hints[0]["matched_on"]) == {"name", "phone digits"}
