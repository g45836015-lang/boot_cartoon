#!/usr/bin/env python3
"""Gera o REFRESH TOKEN do YouTube para o pipeline — rode UMA VEZ POR CANAL.

O que faz:
 1. Abre o navegador para você autorizar o app (OAuth do Google);
 2. Devolve o refresh token que vai para o secret `YOUTUBE_REFRESH_TOKEN_PT` ou `_EN`.

ANTES DE AUTORIZAR (tela de escolha de conta do Google):
  ⚠️ Selecione PRIMEIRO a conta/BRAND ACCOUNT do canal certo (CuriToon ou FatoToon)
     no seletor do canto superior direito — o token fica LIGADO AO CANAL SELECIONADO.
  ⚠️ Se o Google mostrar "app não verificado": clique em "Avançado" → "Acessar ... (não seguro)".
     É normal: o app é só para você (modo de teste).

Como rodar (na SUA máquina, não no Actions):
  pip install -r requirements.txt
  python3 scripts/get_youtube_refresh_token.py --channel pt --secrets caminho/client_secret.json
  # ou: python3 scripts/get_youtube_refresh_token.py --channel en --client-id XXX --client-secret YYY
"""
import argparse
import json
import sys

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
PORT = 8099


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True, choices=["pt", "en"], help="para qual canal é o token")
    ap.add_argument("--secrets", help="caminho do client_secret.json baixado do Cloud Console")
    ap.add_argument("--client-id", help="Client ID (alternativa ao --secrets)")
    ap.add_argument("--client-secret", help="Client Secret (alternativa ao --secrets)")
    args = ap.parse_args()

    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print("Falta dependência: pip install google-auth-oauthlib")
        sys.exit(1)

    if args.secrets:
        flow = InstalledAppFlow.from_client_secrets_file(args.secrets, SCOPES)
    elif args.client_id and args.client_secret:
        flow = InstalledAppFlow.from_client_config(
            {"installed": {"client_id": args.client_id, "client_secret": args.client_secret,
                           "auth_uri": "https://accounts.google.com/o/oauth2/v2/auth",
                           "token_uri": "https://oauth2.googleapis.com/token"}}, SCOPES)
    else:
        print("Informe --secrets caminho/client_secret.json OU --client-id + --client-secret")
        sys.exit(1)

    print("=" * 70)
    print("1) O navegador vai abrir agora.")
    print("2) SELECIONE A CONTA/CANAL CERTO (seletor no canto superior direito!)")
    print(f"3) Se aparecer 'app não verificado': Avançado → Acessar (modo teste).")
    print("=" * 70)

    creds = flow.run_local_server(host="localhost", port=PORT, prompt="consent")

    print("\n✅ OK! Copie o valor abaixo para o secret GitHub:")
    print(f"   YOUTUBE_REFRESH_TOKEN_{args.channel.upper()}")
    print("-" * 70)
    print(creds.refresh_token)
    print("-" * 70)
    print("Guarde também (opcional):")
    print(json.dumps({"client_id": creds.client_id, "token_uri": creds.token_uri}, indent=2))
    print("\nSe o token vier vazio: revogue em https://myaccount.google.com/permissions")
    print("e rode de novo (pode acontecer se o app já tinha autorização antiga).")


if __name__ == "__main__":
    main()
