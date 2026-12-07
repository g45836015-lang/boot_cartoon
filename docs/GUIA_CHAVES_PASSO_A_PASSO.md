# 🔧 Guia Passo-a-Passo — Pegar TODAS as chaves do robô

Tempo total: ~40 minutos. Só precisa fazer 1× (tokens ficam no GitHub Secrets).
**TikTok não precisa de nada agora** (fila manual automática — `data/tiktok_queue.md`).

---

## 1. GEMINI_API_KEY — 3 minutos

1. Acesse **https://aistudio.google.com/apikey** (login Google)
2. **Create API key** → escolha um projeto (ou crie novo) → copie a chave (`AIza...`)
3. Guarde: vai para o secret `GEMINI_API_KEY`

## 2. GROQ_API_KEY — 3 minutos

1. Acesse **https://console.groq.com** (login) → **API Keys** → **Create API Key**
2. Copie (`gsk_...`)
3. Guarde: secret `GROQ_API_KEY`

## 3. YOUTUBE — 15 minutos (1× por canal: PT e EN)

### 3a. Google Cloud Console
1. **https://console.cloud.google.com** → criar projeto `cartoon-3d-factory`
2. **APIs & Services → Library** → habilitar: **YouTube Data API v3** e **YouTube Analytics API**
3. **APIs & Services → OAuth consent screen** → tipo **External** → preencher nome do app + seu e-mail
   → aba **Scopes** → **Add or Remove Scopes** → adicionar os 3:
   - `.../auth/youtube.upload`
   - `.../auth/youtube.readonly`
   - `.../auth/yt-analytics.readonly`
   → aba **Test users** → adicionar o seu e-mail Google
4. **Credentials → Create Credentials → OAuth client ID** → tipo **Desktop app**
5. **Download JSON** (salve como `client_secret.json`)

### 3b. Gerar o refresh token (rodar na sua máquina)
```bash
pip install -r requirements.txt
python3 scripts/get_youtube_refresh_token.py --channel pt --secrets client_secret.json
```
⚠️ **Na tela do Google, selecione PRIMEIRO o canal certo** (seletor de conta → Brand Account FatoToon/CuriToon) — o token fica ligado ao canal selecionado. Se aparecer "app não verificado": **Avançado → Acessar (não seguro)** — normal em modo teste.
Repetir com `--channel en` (selecionando o outro canal) para `YOUTUBE_REFRESH_TOKEN_EN`.

> ℹ️ **Verdade sobre quota/auditoria:** app em modo teste publica vídeos **privados** até passar pela verificação de quota (formulário no Cloud Console → YouTube API → "Quota extension"). Com uploads privados, você **valida tudo do pipeline**; para publicar público + quota total, submeta o formulário de auditoria (aprovado para apps "para uso próprio/audiência limitada" — describe como automação dos seus próprios canais). Isso NÃO bloqueia começar: artifact → revisão → quando aprovada, só troca `privacyStatus` (já configurável via secret `YOUTUBE_PRIVACY_STATUS`).

## 4. INSTAGRAM — 20 minutos (+ dias de app review)

1. **https://developers.facebook.com** → My Apps → **Create App** → tipo **Business**
2. Adicionar produto: **Instagram Graph API**
3. Suas contas IG devem ser **Business/Creator** + vinculadas a uma **página do Facebook** (uma página por bloco)
4. Em **App roles → Roles**, adicionar seu próprio e-mail como **Developer/Teste** — *com isso você já pode publicar nos SEUS próprios Reels sem esperar o app review* (modo Development permite para contas com papel no app!)
5. **Graph API Explorer** (tools/explorer): selecione seu app → **Generate Access Token** com as permissões:
   `instagram_basic, instagram_content_publish, business_management, pages_show_list, pages_read_engagement`
6. Converter em tokens permanentes:
```bash
python3 scripts/setup_instagram_tokens.py \
  --short-token COLE_O_TOKEN_AQUI \
  --app-id SEU_APP_ID --app-secret SEU_APP_SECRET --channel pt
```
   O script devolve `IG_ACCESS_TOKEN_PT` (60 dias) + `IG_USER_ID_PT` prontos. Repetir para `--channel en`.
7. App Review (para 100% "à prova de futuro"): submeter `instagram_content_publish` com demo gravada. Alternativa sem review: **System User token** no Business Manager (não expira).
8. O workflow dominical **vigia a validade** e avisa 10 dias antes de expirar (`scripts/refresh_ig_tokens.py`).

## 5. Onde colar tudo (GitHub → Settings → Secrets and variables → Actions)

| Secret | Valor |
|---|---|
| `GEMINI_API_KEY` | chave do item 1 |
| `GROQ_API_KEY` | chave do item 2 |
| `YOUTUBE_CLIENT_ID` | OAuth client (item 3a.5) |
| `YOUTUBE_CLIENT_SECRET` | idem |
| `YOUTUBE_REFRESH_TOKEN_PT` | item 3b — canal FatoToon |
| `YOUTUBE_REFRESH_TOKEN_EN` | item 3b — canal CuriToon |
| `ENABLE_YOUTUBE_UPLOAD` | `true` (só após revisar os 10 primeiros MP4s) |
| `ENABLE_INSTAGRAM_UPLOAD` | `true` (após item 4) |
| `IG_ACCESS_TOKEN_PT` / `IG_ACCESS_TOKEN_EN` | item 4.6 |
| `IG_USER_ID_PT` / `IG_USER_ID_EN` | item 4.6 |
| `YOUTUBE_PRIVACY_STATUS` | `private` durante validação → `public` após auditoria de quota |

**TikTok: nenhum secret** — a fila manual (`data/tiktok_queue.md`) já vai commitada a cada vídeo aprovado.

## 6. Teste de fumaça (validar tudo sem publicar nada)

1. Repo → aba **Actions** → **Daily 3D Cartoon Shorts Factory** → **Run workflow** → channel: `pt`
2. ~20 min depois: baixe o **artifact `short-3d-pt`** e assista ao MP4
3. Se rodou sem publicar (gates off) e o vídeo está bom → os secrets de YouTube/IG estão corretos
4. Ligue `ENABLE_YOUTUBE_UPLOAD=true` → próximo run publica no YouTube
5. Ligue `ENABLE_INSTAGRAM_UPLOAD=true` → próximo run publica Reels + entra na fila TikTok
