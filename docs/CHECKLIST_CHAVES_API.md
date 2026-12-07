# 🔑 Revisão 100% + Todas as Chaves de API — Fábrica de Shorts 3D

**Data da revisão:** código todo compilado, workflows validados, gates testados como no-op seguro.

---

## 1. Revisão completa (o que foi verificado e ajustado hoje)

| Componente | Verificação | Estado |
|---|---|---|
| `main.py` + todos os `src/*.py` | `py_compile` sem erros | ✅ |
| `requirements.txt` × imports reais | 100% coberto (sfx usa `wave`/`struct` stdlib; alinhamento de voz via Groq API — não precisa de nada local) | ✅ |
| Workflow diário (YAML, triggers, matrix en/pt, secrets) | válido: `schedule 0 14 * * *` + `workflow_dispatch` + `concurrency` | ✅ |
| Workflow semanal | válido + novo passo vigia de tokens Instagram | ✅ |
| Gates de upload sem chaves | no-op seguro testado (nada quebra, log claro do motivo) | ✅ |
| TikTok | **corrigido nesta revisão**: agora consulta `creator_info` → valida `privacy_level_options` da conta (hardcode = 403) → init → upload → poll de status assíncrono | ✅ |
| YouTube | adicionado disclosure oficial de IA (`status.containsSyntheticMedia`) | ✅ |
| Render | acelerado: `--concurrency=3` (runner tem 4 vCPU) + `--image-format=jpeg` (~20–30% mais rápido, qualidade 95 imperceptível) | ✅ |
| Cache no Actions | pip + npm + **Chrome Headless do Remotion (88MB)** — cada run diário economiza ~2–4 min | ✅ |
| Quality gate | WYHIWYS determinístico + exigência de CTA (v9 real = 92,87 → barrado; v10 passa) | ✅ |

**Tempo estimado por run no runner 4-core:** setup ~3 min (com cache) + LLM/TTS ~2 min + render 3D ~8–15 min + quality gate ~2 min + uploads ~3 min ≈ **15–25 min por vídeo**. Com 2 vídeos/dia (en+pt): ~600–900 min/mês — cabe até no plano grátis de repo privado (2.000 min); em **público, é ilimitado**.

---

## 2. TODAS as chaves de API (a lista definitiva)

### 🔬 Cérebro (obrigatórias desde a Fase 0)

| Env var | Onde obter | Custo | Observações |
|---|---|---|---|
| `GEMINI_API_KEY` | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) → "Create API key" | Grátis (free tier) | Storyboard + quality gate. Não expira; revogável |
| `GROQ_API_KEY` | [console.groq.com](https://console.groq.com) → API Keys | Grátis | Fallback LLM + Whisper com timestamps de palavra |

### 📺 YouTube (Fase 1)

| Env var | Onde obter | Custo | Observações |
|---|---|---|---|
| `YOUTUBE_CLIENT_ID` / `YOUTUBE_CLIENT_SECRET` | [console.cloud.google.com](https://console.cloud.google.com) → projeto → "APIs & Services" → habilitar **YouTube Data API v3** → "Credentials" → OAuth Client ID (tipo Desktop) | Grátis | Quota: 10.000 u/dia; upload = 1.600 u → até 6 vídeos/dia |
| `YOUTUBE_REFRESH_TOKEN_EN` / `_PT` | Fluxo OAuth 1× **por canal** (dica: os 2 canais podem estar no MESMO e-mail como Brand Accounts; antes de autorizar, troque para o canal certo no seletor da conta Google — o token fica ligado ao canal selecionado) | Grátis | Refresh token **offline não expira por inatividade** — só se você revogar |
| `ENABLE_YOUTUBE_UPLOAD` | Você define `true` | — | Flag de segurança |

### 🎵 TikTok (Fase 2)

| Env var | Onde obter | Custo | Observações |
|---|---|---|---|
| ~~TikTok~~ | **Nada necessário hoje** — postagem é manual: os vídeos vão para a fila `data/tiktok_queue.md` (link de download + legenda pronta). Só crie app/API se quiser automático pós-auditoria (o código `publish_tiktok()` já está pronto) | Grátis | — |

### 📸 Instagram (Fase 3)

| Env var | Onde obter | Custo | Observações |
|---|---|---|---|
| `IG_ACCESS_TOKEN_EN` / `_PT` | Meta for Developers → app Business → Instagram Graph API → App Review com `instagram_content_publish` + `instagram_basic` → token de longa duração (60 dias) ou **System User token** (não expira — recomendado) | Grátis | Conta precisa ser **Business/Creator** + vinculada a uma página do Facebook |
| `IG_USER_ID_EN` / `_PT` | `GET /{page-id}?fields=instagram_business_account` no Graph API Explorer | Grátis | ID numérico da conta IG profissional |
| `ENABLE_INSTAGRAM_UPLOAD` | Você define `true` | — | Flag de segurança |

### ⏰ Infra (opcional)

| Env var | Onde obter | Custo | Observações |
|---|---|---|---|
| `CF_ACCOUNT_ID` / `CF_API_TOKEN` | Dashboard Cloudflare → Workers → API Tokens | Grátis | Cron redundante; sem isso o `schedule` nativo do Actions cobre |
| `GITHUB_TOKEN` | **Automático** (o Actions injeta sozinho) | — | Já cobre o upload de Release usado como `video_url` do Instagram |

### 🚫 Não precisam de chave
Voz (edge-tts), busca de tópicos (DuckDuckGo), render (Remotion/Three.js), quality gate acústico (ffmpeg), históricos.

**Resumo mínimo para começar: 2 chaves (Gemini + Groq). YouTube: +4 valores. TikTok: +2. Instagram: +4.**

---

## 3. TikTok — a verdade sobre "programar horário para ficar público"

Verificado na documentação oficial e guias técnicos (nov/2026):

1. **A API não tem campo de agendamento** — nem no Direct Post nem no Upload. Ferramentas tipo Buffer fazem exatamente o que nosso cron faz: guardam o post e chamam a API no horário certo. Ou seja: **o agendamento = o horário do cron do GitHub Actions** (mude `0 14 * * *` para o horário em que quer o vídeo vivo).
2. **Pré-auditoria (app não auditado):** só posta `SELF_ONLY` (só você vê), máximo 5 usuários/24h, e **a conta precisa estar PRIVADA no momento do post** (senão erro 403 `unaudited_client_can_only_post_to_private_accounts` — o código agora detecta e explica).
3. **Virar público depois:** não existe endpoint para mudar a privacidade de um vídeo já postado — o dono da conta faz manualmente no app (conta pública → post → "Todos": ~5 segundos por vídeo).
4. **Pós-auditoria:** app auditado → Direct Post `PUBLIC_TO_EVERYONE` → publicado na hora do cron, 100% automático igual YouTube. A auditoria pede: produto real (landing page + política de privacidade), demo gravada do fluxo e UX compliance (dropdown de privacidade sem default, etc.). Prazo: 2 dias–2 semanas.
5. **Atalho sem auditoria:** usar um serviço já auditado (Buffer/Metricool etc.) via webhook — plano pago deles; vale como plano B.
6. O agendador nativo do TikTok (web, conta Business, 15 min–10 dias) não tem endpoint de API — não dá para automatizar por lá.

## 4. Instagram — como fica a postagem automática (passo a passo real)

1. Conta IG → **Business/Creator** → vincular a uma página do Facebook.
2. Meta for Developers → app tipo Business → produto **Instagram Graph API**.
3. **App Review** pedindo `instagram_content_publish` + `instagram_basic` (vídeo de demo do fluxo; aprovado em dias).
4. Gerar token: User token de longa duração (**60 dias**) ou **System User token** (não expira — o ideal para 100% automático). Salvar `IG_ACCESS_TOKEN_*` + `IG_USER_ID_*`.
5. A publicação em si **já está implementada**: upload do MP4 como asset de Release do repo (URL pública grátis) → container REELS na Graph API → poll até `FINISHED` → `media_publish` (Reels no feed).
6. O workflow semanal agora **vigia a validade dos tokens** (`scripts/refresh_ig_tokens.py --check-only`) e avisa quando faltam ~10 dias para expirar (ou você colar o token renovado no secret, ou migra para System User e esquece o assunto).

---

## 5. Ordem de ligação (checklist final)

- [ ] **Fase 0:** repo público → secrets `GEMINI_API_KEY` + `GROQ_API_KEY` (uploads todos off) → `workflow_dispatch` manual (channel=pt) → baixar o artifact do run e conferir o MP4
- [ ] **Fase 1 (YouTube):** OAuth client + refresh token de cada canal → `ENABLE_YOUTUBE_UPLOAD=true` → 2 Shorts/dia no ar sozinhos
- [ ] **Fase 2 (TikTok):** nada a configurar — você posta manualmente pela fila `data/tiktok_queue.md` (aqueça a conta 5–7 dias antes do 1º post; veja `ALGORITMO_PLATAFORMAS.md`)
- [ ] **Fase 3 (Instagram):** app review → tokens → `ENABLE_INSTAGRAM_UPLOAD=true`
- [ ] **Fase 4 (opcional):** Cloudflare worker como cron redundante

> Regra de segurança embutida: com os gates off, todo o resto da fábrica roda e o MP4 fica só no artifact — nada é publicado sem você explicitamente ligar cada canal.
