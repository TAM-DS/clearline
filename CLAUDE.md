# Clearline

Governed retrieval and pre-call briefs for advisors, on synthetic data. Standard library only.

- Test: `python -m unittest discover -s tests`
- Demo: `python -m clearline demo`
- Eval: `python -m clearline eval --out results/offline.json`

## Rules

- All data is synthetic. Never add real names, phone numbers, account numbers or anything from a real client. Use 555-01xx phones, 900-xx-xxxx SSNs and example.com emails.
- `results/offline.json` is generated. Never edit it by hand; regenerate it with the eval command. A test checks it matches a fresh run.
- Access control is built from `entitlements.json` before the query is read. Don't add any path where query text changes the filter.
- Briefs never get a send step. Approval is the furthest the system goes.
