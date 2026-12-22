# RUSSIA MOBILE — Logs Bot

VK community bot for searching accounts and logs in two MySQL databases (Moscow/Kursk), with per-VK-user access control.

## Important security
- The VK token previously pasted into chat should be revoked and replaced. Never commit tokens/passwords.
- Database passwords were visible in the screenshots. Change both database passwords before deployment.
- Keep `.env` out of GitHub. Configure the same variables in EthioDeploy's environment/secrets panel.
- Use a read-only MySQL user if your hosting provider allows it. This bot only runs SELECT/SHOW queries.

## Run locally
1. Install Python 3.11+.
2. `python -m venv .venv`
3. Activate the virtual environment.
4. `pip install -r requirements.txt`
5. Copy `.env.example` to `.env`, then fill in the NEW VK community token, group ID, and rotated DB passwords.
6. `python -m bot.main`

## Deploy via GitHub / EthioDeploy
1. Create a **private** GitHub repository and upload the project (do not upload `.env`).
2. In EthioDeploy, create a Python worker/background process from that repository.
3. Build/install command: `pip install -r requirements.txt`
4. Start command: `python -m bot.main`
5. Add every variable from `.env.example` in EthioDeploy's environment variables.
6. Make sure the hosting provider permits remote MySQL connections from EthioDeploy's outbound IP. If it uses an IP allowlist, allowlist that address.
7. Persistent storage is required for `access.sqlite3`; attach a persistent volume or set `ACCESS_DB` to a persistent path. Otherwise access grants can be lost on redeploy/restart.

## Bot commands
- `меню`
- `аккаунт 12345` — searches accounts on every server the user can access
- `логи 12345` — searches a likely logs table on every permitted server
- `москва` / `курск` — checks access to that server

Owner only (VK ID is set by `OWNER_VK_ID`, default 897082738):
- `выдать 123456789 москва`
- `выдать 123456789 курск`
- `выдать 123456789 оба`
- `забрать 123456789`
- `доступы`

Access is keyed by numeric VK ID, not screen name. Owner always has access to both servers.

## Database discovery behavior
The bot detects common account table names (`accounts`, `account`, `users`, `user`) and common log table names (`logs`, `log`, `admin_logs`, `money_logs`, `actions`). It inspects column names and searches likely ID/name fields. If your schema uses other table or column names, it reports what it found; configure exact names/fields in a later schema-specific pass.

## Current limitations
The screenshots establish the MySQL host, database name, and login names, but do not show table definitions. Therefore this first build uses conservative table/column auto-detection. It cannot guarantee exact log search until the actual schema is inspected. It is a starter build, not a claim that the live credentials/network have been tested.
