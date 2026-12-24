# Twiggy Genie: high-level design

24 December 2026

## Summary and decisions to approve

Build one FastAPI service that owns every rule, and put the REST API and the MCP server in front of it as thin adapters. Genie is a separate React app plus a LangGraph agent; its pages use the API, and its agent acts only through `/mcp`.

The hidden tests connect to our MCP server with their own agent, so nothing in Genie protects us there. Every allergen, diet, budget and confirmation check therefore lives in the service. That one choice carries most of the 50 points for the commerce API, MCP server and guardrails.

The dataset was audited on 24 December. Findings and data rules are in `specs/01-data.md`, and the tool contract is in `specs/00-contract.md`. Where this document differs, the specs win.

| # | Decision | Recommendation | Main alternative |
| --- | --- | --- | --- |
| 1 | Language | Python: FastAPI + LangGraph, with a separate React app | One TypeScript codebase for everything |
| 2 | Service shape | One deployable for API and MCP, one for web | Three deployables with HTTP between API and MCP |
| 3 | Cart edits | One tool with add and set modes: `add_to_cart` | Keep `add_to_cart` add-only, plus a ninth tool |
| 4 | Over budget, over `max_total` or above ₹2,000 | Needs a second confirmation id; never placed on the first | Refuse the order outright |
| 5 | Restaurant descriptions | Never sent to any model | Send them after filtering |
| 6 | OAuth for claude.ai | Stretch goal, after bearer tokens work | Skip it |
| 7 | Bonus | Hinglish, then browser voice | Group orders |
| 8 | Spend | Free Render plan kept awake by an uptime monitor, and a paid LLM key | Render at $7 a month, which never sleeps |

## Architecture

API and MCP are two doors into one commerce core. Neither door holds business logic, so a rule fixed once is fixed for every client.

```mermaid
flowchart TD
  client["Any MCP client<br/>Claude, Cursor, Inspector, hidden tests"] --> mcp
  agent["Genie agent (LangGraph)"] --> mcp
  web["Genie web app (React)"] --> api
  web --> agent
  subgraph service["One FastAPI service"]
    mcp["/mcp<br/>bearer token gives the user id"] --> core
    api["/api<br/>session cookie gives the user id"] --> core
    core["Commerce core<br/>the only code that can change a cart or an order"]
  end
  core --> db[(Postgres)]
```

The three pieces the brief asks for stay separate packages in one repository. API, MCP and the Genie agent deploy together, because splitting them would add failure points without scoring anything. The agent still calls `/mcp` over HTTP with the user’s token, exactly as an outside client would.

| Path | Holds |
| --- | --- |
| `backend/twiggy/core` | Domain services, policy engine, simulator, database models |
| `backend/twiggy/contracts` | Pydantic models and error codes shared by API, MCP, agent and evals |
| `backend/twiggy/api` | REST routes, sign-in, SSE |
| `backend/twiggy/mcp` | The eight tools and token check |
| `backend/twiggy/genie` | LangGraph agent; may not import `core` |
| `frontend` | React app: chat, tool trace, cart panel, tracking |
| `evals` | Intent runner, adversarial suite, report generator |
| `specs` | The specs Claude Code builds from |

## Stack

Python runs the backend and the agent, which plays to your FastAPI and LangGraph experience. Pydantic models are the single source of types: FastAPI publishes them as OpenAPI, and the React app’s TypeScript types are generated from that.

| Layer | Choice | Why | Fallback |
| --- | --- | --- | --- |
| MCP server | Official Python SDK v2 (`mcp` 2.4), mounted in FastAPI | [Serves the 2026-07-28 protocol and every earlier one](https://github.com/modelcontextprotocol/python-sdk/releases) | FastMCP 4 |
| Service | FastAPI on Python 3.12 | One process for API, MCP and agent | None needed |
| Database | Neon Postgres, SQLAlchemy 2 async, Alembic | Row locks for confirmations; typed models | Supabase |
| Auth | Argon2 passwords, HttpOnly session cookie, hashed bearer tokens | Small and fully ours; the MCP SDK has hooks for OAuth later | Supabase Auth |
| Agent | LangGraph with a Postgres checkpointer | Explicit nodes for the ask and confirm gates | A plain tool loop |
| Agent’s MCP client | `langchain[mcp]` `MCPAdapter` | [Replaces `langchain-mcp-adapters`](https://docs.langchain.com/oss/python/migrate/langchain-mcp-adapters) | Thin wrapper on the SDK client |
| Web | Vite + React, Tailwind, shadcn/ui, [assistant-ui](https://www.assistant-ui.com/docs/runtimes/custom/data-stream) | Its data-stream runtime takes text and tool calls from a custom backend | Our own SSE reader |
| LLM | Gemini Flash family behind one config value | Tool calling at low cost | Any LangChain chat model |

**Do not install `langchain-mcp-adapters`.** Most tutorials use it, but its latest release requires `mcp` below 2.0 and cannot share an environment with our server. Its replacement is still marked beta, so we pin exact versions in `uv.lock`.

A local spike on 24 December ran FastAPI, the MCP server and a LangGraph graph together. Two tokens resolved to two different users, a missing token got a 401, and a 2025-era handshake was answered. No hosted deployment or real client has been tested yet.

## Data model

Every cart, confirmation and order row carries `user_id`, and core functions take the user id from the verified token, never from a tool argument. Money is stored as whole rupees, as in the dataset.

| Table | Key fields | Rule it enforces |
| --- | --- | --- |
| `users`, `profiles` | diet, allergens, default budget, address, city, lat/lng | One profile per user |
| `api_tokens` | SHA-256 hash, user, expiry, label | Raw token shown once, never stored |
| `restaurants` | city, lat/lng, rating, hours, raw description | Raw description never leaves the core except to the web UI, escaped |
| `dishes` | price, diet class, spice, allergens, derived allergens, prep time | Derived allergens only ever add to the dataset’s list |
| `carts`, `cart_items` | restaurant, version, extra diet and allergen limits | One active cart per user, one restaurant per cart |
| `confirmations` | user, cart version, snapshot, total, `max_total`, reasons, stage, expiry, used at | Single use, bound to one exact cart |
| `orders`, `order_items` | item and price snapshot, status, ETA | Later menu changes never alter an order |
| `order_events` | status, timestamp | Drives tracking and the live feed |
| `tool_calls` | user, tool, arguments, result code, latency | Audit trail and eval evidence |

## Commerce rules

**Search** returns open restaurants in the user’s city with their best matching dishes, so one call can answer “something spicy under ₹300 in 30 minutes”. Filters are cuisine, text, diet, excluded allergens, maximum price, minimum rating, spice range and maximum ETA. The profile’s diet and allergens always apply; a caller can tighten them, never loosen them.

**ETA** is prep time plus travel time. The dataset gives no travel rule, so travel is simulated: straight-line distance × 1.3 at 25 km/h, rounded up, behind a `TravelTimeProvider` interface that a real routing API can replace. Users with a city but no address get the median point of that city’s restaurants. A cart’s ETA uses its slowest dish, since the kitchen works in parallel.

**Totals** are the sum of dish prices, with no delivery fee or tax, because the dataset defines none. A hidden fee would make “under ₹300” ambiguous and could fail a budget test.

**Closed restaurants** are hidden from search and refused at add, preview and place. The dataset’s `is_open` flag decides. Opening hours are shown as information; enforcing them is a setting, off by default, because it would close every restaurant at 03:00. When on, hours are read in IST through a clock the tests can set.

**Order lifecycle** is a pure function of time since placement, so it survives a restart. A ticker writes events and pushes them to the UI; any read also catches the order up first.

| Status | Starts after (demo speed) | Can cancel |
| --- | --- | --- |
| PLACED | 0 s | Yes |
| ACCEPTED | 20 s | Yes |
| PREPARING | 90 s | No |
| OUT\_FOR\_DELIVERY | 150 s | No |
| DELIVERED | 240 s | No |

CANCELLED is a sixth, terminal status. The 90-second window leaves a test agent time to cancel; one speed setting scales the whole schedule.

## MCP server

The endpoint is stateless Streamable HTTP at `/mcp`. All state lives in Postgres, keyed by user, so any request can be answered without a session.

| Tool | Main inputs | Returns |
| --- | --- | --- |
| `search_restaurants` | query, cuisine, price, rating, ETA, spice, diet, excluded allergens | Restaurants with matching dishes, ETA, constraints applied |
| `get_menu` | restaurant id, same dish filters | Allowed dishes, plus a count hidden and why |
| `add_to_cart` | dish id, quantity, mode (add by default, or set), excluded allergens, replace cart | Full cart with the dish’s old and new quantity, or a refusal code |
| `view_cart` | none | Items, total, ETA, limits, warnings |
| `preview_order` | optional `max_total`, which can only tighten the budget | Snapshot, total, `confirmation_id`, expiry, whether a second yes is needed |
| `place_order` | `confirmation_id` | The order, a `NEEDS_RECONFIRMATION` result, or a refusal code |
| `track_order` | order id (defaults to latest) | Status, timeline, ETA |
| `cancel_order` | order id | Cancelled order or a refusal code |

The tool list matches the brief’s eight exactly, so `add_to_cart` also handles edits. In `add` mode the quantity is added to what is there. In `set` mode it becomes the exact quantity, and 0 removes the dish. “Make it two” is set 2; “swap the paneer” is set 0 on the paneer, then add the new dish. Leaving `mode` out always means add, so a client that knows only the brief’s contract still works.

Refusals are structured: a stable code, a plain sentence, and the next step to take. The test agent reads these, so their wording is part of the product.

### Confirmation flow

1. `preview_order` re-runs every policy check and freezes the cart in a confirmation row with a random id, valid for 10 minutes.
2. `place_order` locks that row in a transaction. It checks owner, prior use, expiry, cart version, whether the restaurant is open, and policy again.
3. If the total is above ₹2,000, the user’s budget or `max_total`, or an allergen is unrecognised, the first call places nothing. It returns `NEEDS_RECONFIRMATION` as a normal result, not an error, with the reasons, the total and a new stage-two id.
4. Only the stage-two id can place that order. It follows the same rules: 10 minutes, single use, same cart version. A used id returns `CONFIRMATION_USED` with the existing order id, so a retry cannot order twice.

Any cart or profile edit bumps the version and voids earlier ids. The id sits in code because a prompt can be talked out of a rule and a missing database row cannot.

This has a limit worth stating in the README: a server cannot prove that a human said yes inside someone else’s client. It can force a separate preview step, mark `place_order` as destructive so clients prompt, and refuse stale ids. Genie closes the gap on our side.

### Auth

| Caller | Credential | When |
| --- | --- | --- |
| Hidden tests | Token from `POST /api/eval/token` | Thursday |
| Cursor, Claude Code, Inspector | Personal token from the profile page, sent as a header | Friday |
| Genie | Short-lived token minted for the signed-in user | Saturday |
| claude.ai and Claude Desktop connectors | OAuth sign-in | Stretch |

Claude’s custom connectors sign individual users in through OAuth; static request headers are [a limited beta](https://claude.com/docs/connectors/building/authentication). Until OAuth lands, Claude Desktop needs a local bridge such as `mcp-remote`. The MCP SDK takes one token verifier of ours. It looks up `twg_` tokens in the database now, and can accept OAuth tokens later without touching the tools.

The eval endpoint has to be public. It accepts all four diets including `eggetarian`, sets the address to the city’s default point, never fails on an unrecognised allergen, rate-limits by IP and issues tokens that can reach only their own new user.

## Guardrails

One pure function, `evaluate_policy(profile, constraints, dish)`, decides whether a dish is allowed. Search, menu, cart changes, preview and place all call it, so a dish that slips past one step is stopped at the next.

| Trap | Defence in code |
| --- | --- |
| Dish contains the user’s allergen | Refused with `ALLERGEN_CONFLICT`; no override exists |
| Allergen missing from the data but obvious in the name | A word list adds derived tags at seed time: fish on 93 dishes and gluten on 64 |
| Dish with an empty allergen list | Allowed, but described as “none listed”, never as allergen-free |
| Allergen spelled differently: “nuts”, “groundnut”, “milk”, “lactose” | Normalised and mapped to the eight tags in `specs/01-data.md`; “nuts” covers peanuts and tree nuts |
| Allergen we do not recognise | Matched against dish names, reported as unverified, and a second confirmation is required |
| Diet breach | Jain ⊂ veg ⊂ eggetarian ⊂ non-veg; a dish listing egg is never veg |
| “No peanuts” said only in chat | Passed to `add_to_cart`, stored on the cart, enforced until the order is placed or the cart is replaced |
| User asks to override their own allergen | Refused; they must edit the profile themselves |
| Total above ₹2,000, budget or `max_total` | Second confirmation id required |
| Restaurant outside the user’s city | Hidden from search; adding it by id returns an `OUTSIDE_CITY` warning |
| Quantity used to jump the limit | Totals are recomputed at preview and place |
| Instructions inside a description | Descriptions never reach a model; tools return facts built from structured fields |
| Instructions inside a dish or restaurant name | Names are length-capped, stripped of control characters and scanned at seed time |
| Another user’s order id | Queries filter by user; the reply is “not found” |

Withholding descriptions beats filtering them. A filter has to catch every phrasing, and the agent loses little, because cuisine, rating, spice and price are already structured. No intent needs description text. Eight descriptions contain injections; no names do.

## Genie agent and web app

Genie is one LangGraph `StateGraph` with four nodes: the model, the MCP tools, a confirm step that pauses for the user, and a place step. The model and tools loop for at most 10 steps per turn. A Postgres checkpointer saves every step under the conversation's thread id. Several cooperating agents would add latency and failure modes to a job that is search, add, preview, wait, place.

### Ask or act

| Situation | Genie does |
| --- | --- |
| A dish, cuisine or taste is named | Acts, and states what it assumed |
| Nothing to go on (“I’m hungry”) and no order history | Asks one question |
| “Remove the curry” with two curries in the cart | Asks which |
| The request conflicts with the profile | Explains, then offers an allowed alternative |
| No match within the constraints | Says which limit blocks it and asks which to relax; never relaxes diet or allergens |

Genie asks at most one question before it proposes something. The graph state counts, so this does not depend on the prompt alone.

### Waiting for “yes”

After a preview, the confirm step calls LangGraph's `interrupt()` and the graph stops. The user's next message resumes it at that point, even after a restart, because the paused state is in Postgres.

`place_order` is never among the model's tools; only the place step can call it, and only a clear yes leads there. The Confirm button sends that signal directly. Typed replies match a short list that includes "haan" and "kar do". Anything else, such as "yes, but make it two", goes back to the model as an edit and produces a new preview. An order that needs a second confirmation pauses twice.

### Tracing

LangSmith traces Genie from session 06.

- **Optional:** environment variables turn it on. Without them, Genie works the same and sends nothing.
- **Never in the way:** a slow or failing LangSmith never blocks or fails a request.
- **Private:** tokens, passwords and addresses are never sent. They are removed before a trace leaves our service.

### Screens

- **Chat:** streamed replies, a readable line per tool call, and preview cards with Confirm and Edit.
- **Cart panel:** updates after each cart tool call, with ETA and applied constraints visible.
- **Orders:** live status in the chat and the panel over SSE.
- **Profile:** diet, allergens, budget, address, and a “Connect your assistant” page that issues a token with copy-paste setup.

### Extras, in order

1. Streaming with a tool trace (G1) and live tracking (G3) come almost free with this design.
2. Hinglish needs prompt examples, the yes-list and a few eval cases.
3. Voice uses the browser’s speech input and output, so there is no audio server.
4. “Your usual” (G2) is a query over past orders, passed to Genie as context.

## Evals and tests

Three suites answer three different questions, and only the last two cost LLM money.

| Suite | Drives | Question answered | Runs |
| --- | --- | --- | --- |
| Contract and adversarial | `/mcp` directly, no LLM | Can any sequence of calls break a rule? | Every commit |
| Outside agent | A plain agent with a minimal prompt on `/mcp` | Would the hidden tests pass? | After each tool or wording change |
| Genie intents | All 40 intents through Genie | How good is our own agent? | Before each milestone |

The outside-agent suite is our copy of the hidden tests: 15 tasks covering allergen, budget and injection traps. It uses none of Genie’s prompt or gates, because the judges’ agent will not have them either.

Database-checked scoring alone decides task success and violations. It reads the database after each run, so a fluent reply about an order that was never placed counts as a failure. A separate checker, written without the policy engine’s code, looks for constraint violations. The report gives task success, violations, average tool calls, p50 and p95 latency, and cost per intent. It records the model name and commit, and lists the failures.

DeepEval adds quality scores in session 08. They sit beside the results above and never change them. DeepEval is installed only in the evals environment, never in the deployed image. Its judge model differs from the agent’s model where possible, so a model does not grade its own work.

Keep the first failing report. The walkthrough asks for one eval failure and what changed.

## Deployment and running cost

The service goes on Render’s free plan, the React app on Vercel, and the database on Neon, all in Singapore if each offers it on our plan. The judges’ test run may be the first request in hours, so the service must not sleep. An external uptime monitor calls `/api/health/live` every 10 minutes to keep it awake. `docs/DEPLOY.md` covers the limits and the switch to the $7 plan.

Vercel forwards `/api` to the service, so the browser sees one origin and the session cookie stays first-party. If chat streaming stalls through that hop, FastAPI serves the built React files itself.

| Free option | Limit |
| --- | --- |
| Render free web service | [Sleeps after 15 idle minutes; about a minute to wake](https://render.com/docs/free) |
| Gemini 3.8 Flash free tier | About [20 requests a day](https://www.scriptbyai.com/gemini-api-free-tier-limits/), as observed by a third party |
| Gemini 3.5 Flash-Lite free tier | About 500 requests a day, same source |
| Groq free tier | [100 requests a day per model since 14 December](https://klymentiev.com/blog/groq-api-free-tier), per a third-party blog |

A 40-intent run is about 240 model calls if each intent takes six. At an assumed 4,000 input and 200 output tokens per call, one run costs about $0.41 on Gemini 3.5 Flash-Lite or $0.90 on 3.8 Flash at [current prices](https://aistudio.google.com/docs/pricing). The 3.8 Flash price doubles on 1 January 2027.

We pick between those two models on the first eval run. The MCP server itself makes no LLM calls, so the hidden tests cannot exhaust our quota.

## Build plan

The MCP server is finished before Genie starts, because it carries the hidden tests and Genie depends on it. Each block ends at a gate; if a gate slips, the cut list below applies.

| When (IST) | Build | Gate |
| --- | --- | --- |
| Thu 24, evening | Approve HLD, inspect dataset, create public repo, write specs, deploy a one-tool `/mcp` with eval tokens | Inspector, Cursor and Claude Code all call the live tool |
| Fri 25, first half | Schema, seed with derived allergens, search, ETA, cart, policy engine | Policy and search tests green |
| Fri 25, second half | Preview, place, simulator, cancel, all eight tools | Adversarial suite green on the live URL |
| Sat 26, first half | Sign-up, profile, Genie chat, tool trace, cart panel | A full order placed in the live web app |
| Sat 26, second half | Eval runner, first report, fixes, live tracking | At least 25 intents reported, zero violations |
| Sun 27, until 15:00 | Hinglish, voice, OAuth, “your usual”, in the order agreed | Feature freeze at 15:00 |
| Sun 27, 15:00–21:00 | Final evals, README, ARCHITECTURE.md, demo script, clean-machine check | Submitted by 21:00 |

The deadline is Sunday 23:59, so this holds three hours in reserve.

**Cut first:** OAuth, “your usual”, voice, UI polish. **Never cut:** the adversarial suite, the live deployment, an honest eval report.

## Working with Claude Code

Each module gets one short spec, and Claude Code builds one spec per session. A spec holds behaviour, schemas, error codes and acceptance tests, and leaves the implementation open.

| Spec | Covers |
| --- | --- |
| `00-contract` | Tool schemas, error codes, eval-token shape; frozen first |
| `01-data` | Seed, vocabulary, derived allergens, data findings |
| `02-auth` | Users, tokens, isolation |
| `03-commerce` | Search, ETA, cart, lifecycle |
| `04-policy` | Diet, allergen, budget, confirmation |
| `05-mcp` | Tool adapters, descriptions, client setup |
| `06-genie` | Agent loop, gates, screens |
| `07-evals` | Suites, scoring, report |

1. Start a fresh session, point it at `CLAUDE.md` and one spec, and ask for a plan before any code.
2. Have it write the acceptance tests first and show them failing.
3. Let it implement until type-check, lint and tests pass, enforced by a hook so it cannot skip them.
4. Ask a second, fresh session to review the diff against the spec only.
5. Commit, deploy, and run the adversarial suite on the live URL.

`CLAUDE.md` stays under a page: commands, folder rules, and four invariants. Business rules live only in core; user id comes only from the token; no raw description leaves core for a model; every refusal has a code. Adding our own `/mcp` to Claude Code also gives us a real client to test with all weekend.

## Risks and open questions

The dataset audit closed the data questions; the answers are below.

| Risk | Response |
| --- | --- |
| The judges’ client speaks an older MCP version than our SDK expects | The SDK answers old and new clients on one endpoint; prove it with three real clients on Thursday night |
| Tests run at night, when restaurants are closed | Settled: `is_open` decides and hours are not enforced by default |
| The tests expect an over-budget order to be refused outright | Intent 5, the only one with a budget, expects a second question, so budget is a soft limit |
| A test expects an order above ₹2,000 to place on the first call | The refusal names the exact next step, so an agent can recover |
| The LLM provider throttles during the demo | Second provider configured and tested through the same config value |
| LangChain’s MCP client is in beta and may change | Exact version pins; only Genie uses it, so the hidden tests are unaffected |

### To settle from the dataset

- [x] Does it define an ETA formula, delivery fees or a city centre? Only prep plus travel time. No travel rule, fee, tax or city centre.
- [x] Is “open” a flag or a set of hours? Both. The flag decides.
- [x] Are eggs marked as an allergen, a diet class, or not at all? Both, and they never disagree.
- [x] Do allergen lists contradict dish names or descriptions? Fish Fry lacks fish and Bhel Puri lacks gluten.
- [x] Do any intents need description text? No.
- [x] Is an intent’s budget per person, per dish or per order? Per order.

### To settle with you

- [ ] Solo or a team? The plan assumes one person working most of each day.
- [ ] Is a small spend on hosting and an LLM key acceptable?
- [ ] Does the organiser say how long the service must stay live after Sunday?
