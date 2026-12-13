from app.currency_utils import format_paise, parse_paise
from app.models import transfer_payload


def _split_shares_paise(total_paise: int, count: int) -> list[int]:
    if total_paise % 100 == 0:
        base_rupees, leftover = divmod(total_paise // 100, count)
        return [(base_rupees + (1 if idx < leftover else 0)) * 100 for idx in range(count)]
    base_paise, leftover = divmod(total_paise, count)
    return [base_paise + (1 if idx < leftover else 0) for idx in range(count)]


def _balances_paise(expenses, members) -> dict[str, int]:
    balances = {member: 0 for member in members}
    for expense in expenses:
        total_paise = parse_paise(expense["amount"])
        participants = expense["participants"] or list(members)
        balances[expense["payer"]] += total_paise
        shares = _split_shares_paise(total_paise, len(participants))
        for person, share in zip(participants, shares, strict=True):
            balances[person] -= share
    return balances


def balances_for(expenses, members):
    paise_balances = _balances_paise(expenses, members)
    return {member: round(paise / 100, 2) for member, paise in paise_balances.items()}


def settle(expenses, members):
    balances = _balances_paise(expenses, members)
    debtors = sorted((-amount, name) for name, amount in balances.items() if amount < 0)
    creditors = sorted((amount, name) for name, amount in balances.items() if amount > 0)
    transfers = []
    i = 0
    j = 0
    while i < len(debtors) and j < len(creditors):
        owed, debtor = debtors[i]
        due, creditor = creditors[j]
        paid = min(owed, due)
        transfers.append(transfer_payload(debtor, creditor, format_paise(paid)))
        owed -= paid
        due -= paid
        debtors[i] = (owed, debtor)
        creditors[j] = (due, creditor)
        if owed == 0:
            i += 1
        if due == 0:
            j += 1
    return transfers
