#!/usr/bin/env python3
"""Converte o token de teste do Instagram em tokens prontos para o pipeline.

Fluxo (rode na SUA máquina, uma vez por conta IG):
 1. No Graph API Explorer (https://developers.facebook.com/tools/explorer):
      - selecione seu app → permissões: instagram_basic, instagram_content_publish,
        business_management, pages_show_list, pages_read_engagement
      - "Generate Access Token" (autorize com a conta dona das páginas)
      - copie o token de curta duração
 2. python3 scripts/setup_instagram_tokens.py \
        --short-token XXXX --app-id SEU_APP_ID --app-secret SEU_APP_SECRET --channel pt
 3. O script troca por token de longa duração (~60 dias), descobre o IG_USER_ID
    de cada página, salva a data em data/ig_tokens.json e imprime os valores
    exatos para colar nos secrets do GitHub.

Dica definitiva contra expiração: crie um System User no Business Manager e
use o token dele (não expira) — o pipeline aceita qualquer um nos secrets.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

V = "v21.0"
DATA = Path(__file__).resolve().parent.parent / "data" / "ig_tokens.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--short-token", required=True, help="token do Graph API Explorer")
    ap.add_argument("--app-id", required=True)
    ap.add_argument("--app-secret", required=True)
    ap.add_argument("--channel", required=True, choices=["pt", "en"])
    args = ap.parse_args()

    # 1) troca por longa duração
    r = requests.get(
        f"https://graph.facebook.com/{V}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": args.app_id,
            "client_secret": args.app_secret,
            "fb_exchange_token": args.short_token,
        },
        timeout=30,
    )
    r.raise_for_status()
    long_tok = r.json().get("access_token")
    if not long_tok:
        print("Falha ao trocar token:", r.json())
        sys.exit(1)

    # 2) páginas do usuário + conta IG vinculada
    pages = requests.get(
        f"https://graph.facebook.com/{V}/me/accounts",
        params={
            "fields": "id,name,instagram_business_account{id,username}",
            "access_token": long_tok,
        },
        timeout=30,
    ).json().get("data", [])

    print(f"\nLong-lived token OK (expira ~{datetime.now(timezone.utc) + timedelta(days=60):%d/%m/%Y}).")
    print(f"{len(pages)} página(s) encontrada(s):\n")
    chosen = None
    for i, p in enumerate(pages):
        ig = p.get("instagram_business_account")
        mark = "← IG" if ig else ""
        print(f"  [{i}] {p.get('name')} (page {p['id']}) {('→ @' + ig['username'] + ' (' + ig['id'] + ')') if ig else 'SEM conta IG vinculada'} {mark}")
        if ig and chosen is None:
            chosen = (p, ig)

    if not chosen:
        print("\nNenhuma página com conta Instagram Business vinculada. Vincule a conta IG a uma página do Facebook e rode de novo.")
        sys.exit(1)

    page, ig = chosen
    print(f"\nSelecionado automaticamente o 1º com IG: @{'username' in ig and ig.get('username')} (IG_USER_ID={ig['id']})")

    # 3) registra a data do refresh + imprime secrets
    state = {}
    if DATA.exists():
        try:
            state = json.loads(DATA.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    state[args.channel] = {
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
        "next_expiry": (datetime.now(timezone.utc) + timedelta(days=60)).isoformat(),
        "ig_username": ig.get("username"),
    }
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    suffix = args.channel.upper()
    print("\n" + "=" * 66)
    print("COLE ESTES VALORES nos secrets do GitHub:")
    print("=" * 66)
    print(f"IG_ACCESS_TOKEN_{suffix}  = {long_tok}")
    print(f"IG_USER_ID_{suffix}       = {ig['id']}")
    print(f"(data registrada em {DATA} — o workflow dominical vigia a validade)")


if __name__ == "__main__":
    main()
