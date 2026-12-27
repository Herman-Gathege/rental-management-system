from app.api.routes.auth import _derive_name_from_email


def test_derive_name_basic():
    assert _derive_name_from_email("stormy.anubis@x.com") == "Stormy Anubis"


def test_derive_name_underscore():
    assert _derive_name_from_email("stormy_anubis@x.com") == "Stormy Anubis"


def test_derive_name_plus_tag():
    assert _derive_name_from_email("stormy+work@x.com") == "Stormy"


def test_derive_name_john_doe_promo():
    assert _derive_name_from_email("john.doe+promo@x.com") == "John Doe"


def test_derive_name_no_separator():
    assert _derive_name_from_email("stormyanubis@x.com") == "Stormyanubis"


def test_derive_name_digits():
    assert _derive_name_from_email("12345@x.com") == "12345"


def test_derive_name_short():
    assert _derive_name_from_email("a@x.com") == "User"


def test_derive_name_john123():
    assert _derive_name_from_email("john123@x.com") == "John123"


def test_derive_name_empty():
    assert _derive_name_from_email("") == "User"


def test_derive_name_at_only():
    assert _derive_name_from_email("@x.com") == "User"
