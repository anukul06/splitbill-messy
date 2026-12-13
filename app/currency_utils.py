import re

_RUPEE_AMOUNT_RE = re.compile(r"^[0-9]+\.[0-9]{2}$")


def parse_paise(value) -> int:
    """Parse a strict rupee string like '100.00' into positive integer paise."""
    if not isinstance(value, str) or not _RUPEE_AMOUNT_RE.fullmatch(value):
        raise ValueError("amount")
    rupees_part, paise_part = value.split(".")
    total_paise = int(rupees_part) * 100 + int(paise_part)
    if total_paise <= 0:
        raise ValueError("amount")
    return total_paise


def format_paise(paise: int) -> str:
    """Format integer paise as a two-decimal rupee string."""
    sign = "-" if paise < 0 else ""
    whole = abs(paise)
    return f"{sign}{whole // 100}.{whole % 100:02d}"


def to_float(value):
    if isinstance(value, str):
        value = value.strip().replace("Rs", "").replace("₹", "")
    return float(value)


def round_rupees(value):
    return round(to_float(value), 2)


def as_money(value):
    return f"{round_rupees(value):.2f}"
