# Progress

**Next:** the owner deploys with `docs/DEPLOY.md` and checks the live gate below. Then Session 03, commerce: seed, search, ETA, policy.

## Done

- HLD agreed (`docs/HLD.md`).
- Session 01: dataset audited, `specs/00-contract.md` and `specs/01-data.md` final.
- Session 02: `POST /api/eval/token`, health checks, `/mcp` with `view_cart`, migration, Docker image, `render.yaml`. Covers A1 to A7 in the contract, and N1, N2, N3, N8 and N9 in the data spec.
  - Tested locally: 114 tests; the built image with a database outage; Inspector 1.0.9 and 2.20.0.

## Live gate, not tested yet

- [ ] Deployed on Render with Neon.
- [ ] An uptime monitor calls `/api/health/live` every 10 minutes, and the service stays awake.
- [ ] Inspector, Cursor and Claude Code each call `view_cart` on the live URL.
- [ ] The rate limit sees real client addresses. It trusts `CF-Connecting-IP`, which Render does not document.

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
- Contract amended with owner approval, before and during Session 02. Latest: tool errors are text only, because TypeScript clients reject structured errors.
- The SDK ignores unknown arguments, so every tool must be built with `strict_tool` in `backend/twiggy/mcp/results.py`. The core raises `Refusal`, and that module turns it into our error shape.
- Every user gets one open cart row at creation. Session 04 adds items, version and cart limits, and must open a new cart when it closes one.
- Render checks `/api/health/live`, which skips the database so Neon can sleep. Connecting is retried once; queries never are.
- Render runs on the free plan, as the workspace's only free service. `docs/DEPLOY.md` has the switch to $7 a month.
- LangSmith traces Genie from session 06. It is optional through environment variables, never blocks or fails a request, and never receives tokens, passwords or addresses.
- Database-checked scoring decides task success and violations. DeepEval adds quality scores in session 08, in the evals environment only, never in the deployed image. Its judge model differs from the agent's model where possible.

## Open issues

- Intents 5, 15, 20, 29 and 34 have no matching dish, and intent 6 names a restaurant that does not exist. Report them separately.
- Allergen tags come from names, not recipes: some dishes with bread or soy sauce have no gluten tag. State this in the README.
- Before publishing transcripts, check them for dataset rows and injected descriptions printed in Session 01.
