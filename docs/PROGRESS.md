# Progress

**Next:** Session 02, skeleton: eval token, `view_cart` over live `/mcp`, deployment files.

## Done

- HLD agreed (`docs/HLD.md`).
- Session 01: dataset audited (`scripts/audit_dataset.py`), `specs/00-contract.md` and `specs/01-data.md` final, HLD updated to match.

## Decisions

- Cart edits go through `add_to_cart` with an optional `mode`, so the tool list stays at the brief's eight.
- Python, FastAPI and LangGraph, with a separate React app.
- The dataset is local only, in `data/twiggy_genie_v1/`, and git ignores it. Its text is untrusted.
- The hosted database is seeded from a local machine.
- Clean clones need a download script for the organisers' URL in `docs/BRIEF.md`. Build it in `03-commerce`.
- Committed tests use small invented fixtures, never copied dataset rows.
- `is_open` decides whether a restaurant takes orders. Enforcing hours is a setting, off by default.
- Budget is a soft limit: over it, over `max_total` or over ₹2,000 needs a second confirmation.
- Travel is simulated at 25 km/h × 1.3 from median city points.
- An empty allergen list means “none listed”, never allergen-free. Unrecognised allergens need a second confirmation.
- All 40 intents stay as written.
- Contract amended before Session 02 with owner approval: phrase-aware allergens, search query rules and `sort`, conflict source, top-level `total` and `order_id`.

## Open issues

- Intents 5, 15, 20, 29 and 34 have no matching dish, and intent 6 names a restaurant that does not exist. Report them separately.
- Allergen tags come from names, not recipes: some dishes with bread or soy sauce have no gluten tag. State this in the README.
- Session 02 must confirm that the MCP SDK can refuse unknown arguments and return our error shape.
- Before publishing transcripts, check them for dataset rows and injected descriptions printed in Session 01.
