"""Pull all transactions from Plaid (/transactions/sync) and upsert them into Supabase.

Reads every credential from a .env in this directory (see .env.example / SETUP.md):
  PLAID_CLIENT_ID, PLAID_SECRET, PLAID_ENV, PLAID_ACCESS_TOKEN,
  SUPABASE_URL, SUPABASE_SECRET_KEY

Writes to the Supabase `transactions` table:
  id (pk), date, amount, merchant, name, account, category, confidence, status

Usage:  python sync_transactions.py
"""

import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

import plaid
from plaid.api import plaid_api
from plaid.model.transactions_sync_request import TransactionsSyncRequest

load_dotenv(Path(__file__).resolve().parent / ".env")

PLAID_CLIENT_ID = os.environ["PLAID_CLIENT_ID"]
PLAID_SECRET = os.environ["PLAID_SECRET"]
PLAID_ENV = os.environ.get("PLAID_ENV", "sandbox")
PLAID_ACCESS_TOKEN = os.environ["PLAID_ACCESS_TOKEN"]
SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
SUPABASE_SECRET_KEY = os.environ["SUPABASE_SECRET_KEY"]

for name, value in [("PLAID_ACCESS_TOKEN", PLAID_ACCESS_TOKEN),
                    ("SUPABASE_SECRET_KEY", SUPABASE_SECRET_KEY)]:
    if not value:
        sys.exit(f"{name} is empty — fill it in the .env first.")

PLAID_HOSTS = {
    "sandbox": plaid.Environment.Sandbox,
    "production": plaid.Environment.Production,
}

configuration = plaid.Configuration(
    host=PLAID_HOSTS[PLAID_ENV],
    api_key={"clientId": PLAID_CLIENT_ID, "secret": PLAID_SECRET},
)
# urllib3 ignores HTTPS_PROXY; when an egress proxy is configured, use it explicitly
if os.environ.get("HTTPS_PROXY"):
    configuration.proxy = os.environ["HTTPS_PROXY"]
    _ca = os.environ.get("SSL_CERT_FILE") or "/root/.ccr/ca-bundle.crt"
    if os.path.exists(_ca):
        configuration.ssl_ca_cert = _ca
client = plaid_api.PlaidApi(plaid.ApiClient(configuration))


def fetch_all_transactions():
    """Page through /transactions/sync until has_more is false."""
    added, modified, removed = [], [], []
    cursor = ""
    while True:
        kwargs = {"access_token": PLAID_ACCESS_TOKEN}
        if cursor:
            kwargs["cursor"] = cursor
        response = client.transactions_sync(TransactionsSyncRequest(**kwargs)).to_dict()
        added.extend(response["added"])
        modified.extend(response["modified"])
        removed.extend(response["removed"])
        cursor = response["next_cursor"]
        if not response["has_more"]:
            return added, modified, removed


def to_row(txn):
    categories = txn.get("category") or []
    return {
        "id": txn["transaction_id"],
        "date": str(txn.get("date")) if txn.get("date") else None,
        "amount": txn.get("amount"),
        "merchant": txn.get("merchant_name"),
        "name": txn.get("name"),
        "account": txn.get("account_id"),
        "category": " > ".join(categories) if categories else None,
        "status": "pending" if txn.get("pending") else "posted",
    }


def upsert_to_supabase(rows):
    if not rows:
        return
    response = requests.post(
        f"{SUPABASE_URL}/rest/v1/transactions",
        headers={
            "apikey": SUPABASE_SECRET_KEY,
            "Authorization": f"Bearer {SUPABASE_SECRET_KEY}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates",
        },
        params={"on_conflict": "id"},
        json=rows,
        timeout=30,
    )
    response.raise_for_status()


def delete_from_supabase(removed):
    for txn in removed:
        response = requests.delete(
            f"{SUPABASE_URL}/rest/v1/transactions",
            headers={
                "apikey": SUPABASE_SECRET_KEY,
                "Authorization": f"Bearer {SUPABASE_SECRET_KEY}",
            },
            params={"id": f"eq.{txn['transaction_id']}"},
            timeout=30,
        )
        response.raise_for_status()


def main():
    print(f"Syncing transactions from Plaid ({PLAID_ENV})...")
    added, modified, removed = fetch_all_transactions()
    print(f"Fetched: {len(added)} added, {len(modified)} modified, {len(removed)} removed")

    rows = [to_row(t) for t in added + modified]
    upsert_to_supabase(rows)
    delete_from_supabase(removed)
    print(f"Upserted {len(rows)} rows into Supabase table 'transactions'.")


if __name__ == "__main__":
    main()
