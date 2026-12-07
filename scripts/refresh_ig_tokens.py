#!/usr/bin/env python3
"""Vigilância dos tokens do Instagram (v10 da automação).

Tokens de usuário de longa duração do Instagram duram ~60 dias. Este script:
1. Lê data/ig_tokens.json (data do último refresh por canal);
2. Renova os tokens via GET /oauth/access_token?grant_type=ig_refresh_token
   (a API devolve um NOVO token de 60 dias);
3. Grava a nova data em data/ig_tokens.json (commitado pelo workflow);
4. ATENÇÃO: o valor do novo token NÃO pode ser gravado em GitHub Secrets
   por API — o workflow avisa para você colar o novo valor no secret.
   Alternativa definitiva: System User token do Business Manager (não expira).

Uso: python3 scripts/refresh_ig_tokens.py [--check-only]
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

DATA = Path(__file__).resolve().parent.parent / "data" / "ig_tokens.json"
WARN_AFTER_DAYS = 50  # alerta quando faltam ~10 dias para expirar


def _channels() -> list:
    chans = []
    for code in ("pt", "en"):
        tok = os.getenv(f"IG_ACCESS_TOKEN_{code.upper()}", os.getenv("IG_ACCESS_TOKEN", "")).strip()
        if tok:
            chans.append((code, tok))
    return chans


def main() -> None:
    check_only = "--check-only" in sys.argv
    state = {}
    if DATA.exists():
        try:
            state = json.loads(DATA.read_text(encoding="utf-8"))
        except Exception:
            state = {}

    channels = _channels()
    if not channels:
        print("[IG] Nenhum IG_ACCESS_TOKEN configurado — nada a fazer (gates off).")
        return

    failed = False
    for code, tok in channels:
        last = state.get(code, {}).get("refreshed_at")
        age_days = (datetime.now(timezone.utc) - datetime.fromisoformat(last)).days if last else None
        if check_only:
            if age_days is None:
                print(f"[IG:{code}] SEM REGISTRO de refresh — rode sem --check-only para renovar.")
                failed = True
            elif age_days >= WARN_AFTER_DAYS:
                print(f"[IG:{code}] ALERTA: último refresh há {age_days} dias (token de 60d!) — renove o secret IG_ACCESS_TOKEN_{code.upper()}.")
                failed = True
            else:
                print(f"[IG:{code}] ok — último refresh há {age_days} dias.")
            continue
        try:
            r = requests.get(
                "https://graph.facebook.com/v21.0/oauth/access_token",
                params={"grant_type": "ig_refresh_token", "access_token": tok},
                timeout=30,
            )
            r.raise_for_status()
            new_tok = r.json().get("access_token")
            if not new_tok:
                raise RuntimeError(f"resposta sem token: {list(r.json())}")
            now = datetime.now(timezone.utc).isoformat()
            state[code] = {"refreshed_at": now, "next_expiry": (datetime.now(timezone.utc) + timedelta(days=60)).isoformat()}
            print(f"[IG:{code}] TOKEN RENOVADO (novo token de 60 dias).")
            print(f"[IG:{code}] >>> AÇÃO MANUAL: cole o novo token no secret IG_ACCESS_TOKEN_{code.upper()} (GitHub → Settings → Secrets).")
            print(f"[IG:{code}] >>> Novo valor começa com: {new_tok[:8]}... (não é possível gravar secrets via API)")
        except Exception as exc:  # noqa: BLE001
            print(f"[IG:{code}] FALHA no refresh: {exc} — o secret atual pode estar revogado; gere um novo no Meta Developer Console.")
            failed = True

    if not check_only:
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[IG] datas registradas em {DATA}")

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
