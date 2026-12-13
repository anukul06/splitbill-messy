# Repository Rules

- Represent all monetary amounts as rupee strings with 2 decimal places (e.g., `"100.00"`).
- Split each expense equally across its listed participants in order in whole rupees, giving each leftover ₹1 to the next earlier participant; the payer is credited the full amount and charged their own share.
- `POST /groups` with `name` and `participants` returns `201` with `{id, name, participants}`.
- `POST /groups/{id}/expenses` with `payer`, `amount`, `description`, and optional `participants` returns `201`; omitted `participants` defaults to the full group in group order.
- `GET /groups/{id}/settlement` returns `{transfers: [{from, to, amount}]}`; paying only for yourself creates 0 transfers.
- Missing groups return `404`.
- Bad amounts, unknown payers or participants, duplicate participants, or blank names return `400` or `422`, never `500`.
- Store names verbatim as given (including apostrophes such as `O'Brien`) using parameterized SQL queries.
- Keep `app/` code clean (lines under 100 chars, functions at most 45 lines and 8 branches) and do not break public names, URLs, or existing tests.
