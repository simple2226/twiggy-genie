# Deploy and connect

Commands are for PowerShell. Prices and console steps were checked on 24 December 2026.

## 1. Choose the Render plan

| Plan | Price | Drawback |
| --- | --- | --- |
| `0.5c-512mb` (set in `render.yaml`) | [$7 a month](https://render.com/pricing) | None for our use |
| `free` | $0 | [Sleeps after 15 idle minutes and takes about a minute to wake](https://render.com/docs/free) |

A sleeping server is a real risk here: the judges' first request may come after hours of silence, and their client may give up before the server wakes.

To use the free plan, change `plan:` in `render.yaml` to `free` before step 3. You can move to the paid plan later.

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

Render sets the public hostname itself. For a custom domain, add it to `ALLOWED_HOSTS` in the Render dashboard, separated by commas if there are several.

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
