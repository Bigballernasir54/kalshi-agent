# Plaid → Supabase transaction sync

Pulls transactions from Plaid and upserts them into the Supabase `transactions`
table. Set up originally on 2026-07-18 against Plaid **sandbox**.

## Credentials — what goes where

All values live in `plaid/.env` (copy `.env.example` → `.env`; it's gitignored).

| Variable | Value | Where it comes from |
|---|---|---|
| `PLAID_CLIENT_ID` | `6a53dbf6d0b0d8000d6a4ef5` | [Plaid dashboard → Team → Keys](https://dashboard.plaid.com/team/keys) |
| `PLAID_SECRET` | *(secret — not stored here)* | Same page; use the **Sandbox** secret for sandbox, **Production** secret for production. Must match `PLAID_ENV`. |
| `PLAID_ENV` | `sandbox` (or `production`) | Which Plaid environment to hit |
| `PLAID_PRODUCTS` | `transactions` | Products requested when creating tokens |
| `PLAID_ACCESS_TOKEN` | *(secret — not stored here)* | Sandbox: printed by `get_sandbox_token.py`. Production: from the Link flow (below). Tokens are environment-specific — a sandbox token will not work in production. |
| `SUPABASE_URL` | `https://xgfawavdvxsdkxelcfvg.supabase.co` | [Supabase dashboard → Settings → API](https://supabase.com/dashboard) |
| `SUPABASE_SECRET_KEY` | *(secret — not stored here)* | Same page — the **secret / service_role** key. Server-side only; it bypasses row-level security. |

The sandbox access token minted on 2026-07-18 was for test institution
`ins_109508` (First Platypus Bank). Sandbox tokens/data are disposable —
re-mint anytime with `get_sandbox_token.py`.

## Supabase table

The scripts write to `public.transactions`:

```sql
create table if not exists transactions (
  id text primary key,          -- Plaid transaction_id
  date date,
  amount numeric,
  merchant text,                -- Plaid merchant_name
  name text,
  account text,                 -- Plaid account_id
  category text,                -- "Food and Drink > Restaurants"
  confidence numeric,           -- unused by the sync (left null)
  status text                   -- 'pending' | 'posted'
);
```

Upserts key on `id`, so re-running the sync is idempotent; transactions Plaid
reports as removed are deleted.

## One-time setup (Mac)

```bash
cd plaid
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env   # then fill in the secrets
```

## Sandbox: get a token and sync

```bash
./venv/bin/python get_sandbox_token.py   # prints access_token → paste into .env
./venv/bin/python sync_transactions.py
```

## Production: syncing a real bank

A real bank connection cannot be created from a script — Plaid requires the
Link UI (you logging into your bank in a browser) to issue a production
access token. One-time steps:

1. Request production access at
   https://dashboard.plaid.com/overview/production and set a Link use case
   under Link → Link Customization → Data Transparency.
2. Run the [Plaid quickstart](https://github.com/plaid/quickstart) locally
   with `PLAID_ENV=production` and your production secret, open
   http://localhost:3000, and connect your bank. The backend prints the
   production `access_token`.
3. Put that token in `plaid/.env` (`PLAID_ACCESS_TOKEN=...`), set
   `PLAID_ENV=production` and the production `PLAID_SECRET`.

Then every future sync is just:

```bash
cd plaid && ./venv/bin/python sync_transactions.py
```

The production access token does not expire on a schedule — keep reusing it.
If the bank connection breaks (password change, MFA reset), fix it via Link's
update mode in the quickstart, then sync again.
