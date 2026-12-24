# Progress

**Next:** Session 01, dataset audit and frozen contract.

## Done

- HLD agreed (`docs/HLD.md`).

## Decisions

- Cart edits go through `add_to_cart` with an optional `mode`, so the tool list stays at the brief's eight.
- Python, FastAPI and LangGraph, with a separate React app.
- The dataset is local only, in `data/twiggy_genie_v1/`, and git ignores it. Its text is untrusted.
- The hosted database is seeded from a local machine.
- Clean clones need a download script for the organisers' URL in `docs/BRIEF.md`. Build it in `03-commerce`.
- Committed tests use small invented fixtures, never copied dataset rows.

## Open issues

- HLD items marked **(data)** are unverified until Session 01.
