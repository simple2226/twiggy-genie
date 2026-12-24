# Deploy and connect

Commands are for PowerShell. Prices and console steps were checked on 24 December 2026.

## 1. The Render plan

| Plan | Price | Drawback |
| --- | --- | --- |
| `free` (set in `render.yaml`) | $0 | [Sleeps after 15 idle minutes and takes about a minute to wake](https://render.com/docs/free) |
| `0.5c-512mb` | [$7 a month](https://render.com/pricing) | None for our use |

A sleeping server is a real risk: the judges' first request may come after hours of silence, and their client may give up before the server wakes. On the free plan, two rules prevent that:

- **An external uptime monitor calls `/api/health/live` every 10 minutes.** Set it up in step 3.
- **Only one free service may run in the Render workspace.** All free web services share [750 hours a month](https://render.com/docs/free#monthly-usage-limits), and one that never sleeps uses up to 744. If the hours run out, Render suspends every free service until the next month.

Render may still restart a free service at any time.

## 2. Create the Neon database

1. In the [Neon console](https://console.neon.tech), create a project. Region: **AWS Asia Pacific (Singapore)**.
2. Click **Connect** and turn **Connection pooling off**. The host must not contain `-pooler`.
3. Copy the connection string. Paste it only into Render, never into a file in this repo.

Use the string exactly as Neon gives it. The app handles `sslmode` and `channel_binding` itself.

Neon's free plan is enough. The database sleeps after 5 idle minutes. The first query then takes a little longer, and the app retries the connection once.

## 3. Create the Render service

1. Push `main` to GitHub.
2. In the [Render dashboard](https://dashboard.render.com), choose **New > Blueprint** and connect this repo.
3. Paste the Neon string when asked for `DATABASE_URL`.
4. Click **Deploy Blueprint**. The tables are created before the server starts.
5. In an uptime monitoring service, add an HTTP check:
   - URL: `https://YOUR-SERVICE.onrender.com/api/health/live`
   - Method: **GET**. The endpoint answers HEAD with 404, which a monitor may report as down.
   - Interval: 10 minutes

Do not point the monitor at `/api/health`. That one queries the database, so Neon would keep waking and use up its free hours.

Render sets the public hostname itself. For a custom domain, add it to `ALLOWED_HOSTS` in the Render dashboard, separated by commas if there are several.

### Switch to the $7 plan later

1. In `render.yaml`, change `plan: free` to `plan: 0.5c-512mb`.
2. Commit and push to `main`. Render applies the plan [when the Blueprint next syncs](https://render.com/docs/compute-plans#changing-a-services-compute-plan), without downtime.
3. Check the plan on the service's **Compute** page. You can then remove the uptime monitor.

Change the file, not only the dashboard, so that the two agree. The URL, database and tokens stay the same.

## 4. Check it and get a token

```powershell
$base = "https://YOUR-SERVICE.onrender.com"
Invoke-RestMethod "$base/api/health"
$body = '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'
$token = (Invoke-RestMethod "$base/api/eval/token" -Method Post -ContentType "application/json" -Body $body).token
```

Health should say `ok` twice. The token lasts 30 days. Each call creates a new user, so keep using the same token to keep the same cart.

## 5. Connect the clients

Each one should list a single tool, `view_cart`, which returns an empty cart with your diet and allergens.

### MCP Inspector

```powershell
npx "@modelcontextprotocol/inspector@latest" --server-url "$base/mcp" --transport http --header "Authorization: Bearer $token"
```

Inspector asks for Node 24.22.1 or later on the 24 line. It ran on 24.12.0 with a warning, but update Node if it misbehaves.

### Claude Code

```powershell
claude mcp add --transport http twiggy "$base/mcp" --header "Authorization: Bearer $token"
claude mcp get twiggy
```

Then start a new session and ask it to show your Twiggy cart. Do not add `--scope project`: that writes the token to `.mcp.json`, which is public.

### Cursor

1. Save the token as an environment variable, then quit and reopen Cursor:

   ```powershell
   [Environment]::SetEnvironmentVariable("TWIGGY_TOKEN", $token, "User")
   ```

2. Add this to `.cursor\mcp.json` in your user folder:

   ```json
   {
     "mcpServers": {
       "twiggy": {
         "url": "https://YOUR-SERVICE.onrender.com/mcp",
         "headers": { "Authorization": "Bearer ${env:TWIGGY_TOKEN}" }
       }
     }
   }
   ```

## If something fails

| Reply | Cause |
| --- | --- |
| 401 from `/mcp` | The token is missing, wrong or more than 30 days old |
| 421 from `/mcp` | The hostname is not allowed. Add it to `ALLOWED_HOSTS` |
| 403 from `/mcp` | A web page on another site made the call. Its address is not one of ours |
| 429 from the token endpoint | More than 60 requests in a minute from one address |
| 503 from `/api/health` | The database cannot be reached. Check `DATABASE_URL` |

## Run it locally

Needs Docker and `uv`. Copy `.env.example` to `.env` first.

```powershell
docker compose up -d --wait
uv run --project backend --env-file .env alembic -c backend/alembic.ini upgrade head
uv run --project backend --env-file .env uvicorn --factory twiggy.main:create_app
```

The server is then at `http://localhost:8000`. Tests use their own database, `twiggy_test`, and never read `DATABASE_URL`.
