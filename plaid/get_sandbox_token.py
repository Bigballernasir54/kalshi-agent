"""Mint a Plaid SANDBOX access_token without the Link UI.

Sandbox only — production tokens must come from the real Link flow (see SETUP.md).
Reads PLAID_CLIENT_ID / PLAID_SECRET from the .env in this directory, then runs
/sandbox/public_token/create -> /item/public_token/exchange and prints the token.
Paste the printed access_token into .env as PLAID_ACCESS_TOKEN.

Usage:  python get_sandbox_token.py [institution_id]   (default ins_109508)
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

import plaid
from plaid.api import plaid_api
from plaid.model.sandbox_public_token_create_request import SandboxPublicTokenCreateRequest
from plaid.model.products import Products
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest

load_dotenv(Path(__file__).resolve().parent / ".env")

configuration = plaid.Configuration(
    host=plaid.Environment.Sandbox,
    api_key={
        "clientId": os.environ["PLAID_CLIENT_ID"],
        "secret": os.environ["PLAID_SECRET"],
    },
)
# urllib3 ignores HTTPS_PROXY; when an egress proxy is configured, use it explicitly
if os.environ.get("HTTPS_PROXY"):
    configuration.proxy = os.environ["HTTPS_PROXY"]
    _ca = os.environ.get("SSL_CERT_FILE") or "/root/.ccr/ca-bundle.crt"
    if os.path.exists(_ca):
        configuration.ssl_ca_cert = _ca
client = plaid_api.PlaidApi(plaid.ApiClient(configuration))

institution_id = sys.argv[1] if len(sys.argv) > 1 else "ins_109508"
products = [Products(p.strip()) for p in os.environ.get("PLAID_PRODUCTS", "transactions").split(",")]

public_token = client.sandbox_public_token_create(
    SandboxPublicTokenCreateRequest(institution_id=institution_id, initial_products=products)
).public_token
print(f"public_token:  {public_token}")

exchange = client.item_public_token_exchange(
    ItemPublicTokenExchangeRequest(public_token=public_token)
)
print(f"access_token:  {exchange.access_token}")
print(f"item_id:       {exchange.item_id}")
