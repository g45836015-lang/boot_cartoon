# 🏭 Plano: Fábrica de Shorts 3D 100% Automática (YouTube + TikTok + Instagram)

**Status do repo (v10):** pipeline fechado ponta a ponta no código — falta só criar o GitHub e ativar em fases.

---

## 1. O que o projeto JÁ TEM (pronto, verificado por mim)

| Peça | Arquivo | Estado |
|---|---|---|
| Pipeline diário completo (tópico→roteiro→voz→storyboard→SFX→render 3D→quality gate→publicar) | `main.py` | ✅ fechado (agora com aprendizados v10) |
| Cron redundante fora do GitHub (não perde agendamento) | `scripts/cloudflare_cron_worker.js` | ✅ só preencher `GITHUB_REPO` |
| Workflow diário com matrix de canais (en/pt) | `.github/workflows/daily_3d_factory.yml` | ✅ agora com `schedule:` nativo + `concurrency` |
| Otimizador semanal (**domingo 12h UTC**): YT Analytics (views/**retenção**/likes/subs) + IG Insights + TikTok CSV manual → veredito por regras + análise LLM → **relatório legível** (`data/relatorio_semanal.md`) + estratégia que alimenta os tópicos da semana | `.github/workflows/weekly_optimizer.yml` + `src/weekly_optimizer.py` | ✅ reconstruído v10 |
| Upload YouTube (OAuth, resumable) | `src/youtube_uploader.py` | ✅ gate `ENABLE_YOUTUBE_UPLOAD` |
| **NOVO** Upload TikTok (Content Posting API) | `src/social_publishers.py` | ✅ gate `ENABLE_TIKTOK_UPLOAD` |
| **NOVO** Upload Instagram Reels (Graph API + asset de Release como `video_url` pública) | `src/social_publishers.py` | ✅ gate `ENABLE_INSTAGRAM_UPLOAD` |
| **NOVO** Histórico com `tiktok_publish_id`/`instagram_post_id` | `main.py` | ✅ |
| Quality gate com **WYHIWYS determinístico + CTA obrigatório** (lição v10) | `src/quality_gate_3d.py` | ✅ barraria o defeito do v9 (92,87 < 95) |
| Chips sempre visíveis por ambiente + CTA automático + pan-safety (lição v10) | `src/storyboard_director.py` | ✅ |

## 2. Fluxo diário alvo (como fica rodando)

```
  14:00 UTC ──┬── Cloudflare Worker (cron confiável) ──┐
              └── GitHub Actions schedule (backup) ────┤
                                                       ▼
        daily_3d_factory.yml  (matrix: en e pt em paralelo)
                                                       ▼
   topic_engine → script_writer → voice_engine (TTS)
   → storyboard_director (chips/CTA v10) → sfx_mixer
   → Remotion + Three.js render (runner 4-core: ~20–35 min)
   → quality_gate_3d (score + WYHIWYS + CTA)
   → [reprovado] → auto-reparo de câmera → re-render → re-gate
   → [aprovado > 95] → YouTube + TikTok + Instagram (gates por secret)
   → commit data/posted_history.json + quality_leaderboard.json
   → artifact do MP4 (7 dias, preview manual)
```

   → [aprovado > 95] → YouTube (auto) · TikTok (fila manual: `data/tiktok_queue.md`) · Instagram (auto)

## 3. Custos e limites (números reais)

| Item | Limite | Impacto no projeto |
|---|---|---|
| GitHub Actions **repo público** | grátis (uso justo) | ✅ recomendado — render não vira problema |
| GitHub Actions **repo privado** | 2.000 min/mês grátis | render ~25–35 min/vídeo → ~1.500–2.100 min/mês para 2 vídeos/dia — **apertado**; público resolve |
| Runner `ubuntu-latest` | 4 vCPU / 16 GB | render 2–3× mais rápido que neste sandbox (~50 min → ~20–25 min) |
| YouTube Data API v3 | quota 10.000 u/dia; upload = 1.600 u | até **6 uploads/dia**; 2/dia usam ~3.200 u ✓ |
| TikTok Content Posting API | app **não auditado**: só post privado (`SELF_ONLY`) | começa como "rascunho automático"; após auditoria → público |
| Instagram Graph API (Reels) | conta **Business/Creator** + app review (`instagram_content_publish`) | video_url pública → resolvido via asset de Release do repo (código pronto) |
| Repos público = assets de Release | download público | necessário para o Instagram; alinhado com recomendação de repo público |

## 4. Checklist de secrets (GitHub → Settings → Secrets and variables → Actions)

| Secret | Para quê | Como obter |
|---|---|---|
| `GEMINI_API_KEY` | storyboard + quality gate | aistudio.google.com (free tier) |
| `GROQ_API_KEY` | fallback LLM/Whisper rápido | console.groq.com |
| `CF_ACCOUNT_ID` / `CF_API_TOKEN` | cron redundante | dashboard Cloudflare (opcional) |
| `YOUTUBE_CLIENT_ID` / `YOUTUBE_CLIENT_SECRET` | OAuth YouTube | Google Cloud Console → OAuth client |
| `YOUTUBE_REFRESH_TOKEN_EN` / `_PT` | canais EN/PT (1 por canal) | fluxo OAuth offline (1× por canal) |
| `ENABLE_YOUTUBE_UPLOAD` | `true` só na Fase 2 | manual |
| `ENABLE_INSTAGRAM_UPLOAD` / `IG_ACCESS_TOKEN_EN`·`_PT` / `IG_USER_ID_EN`·`_PT` | Reels | Meta for Developers → app review |
| `MIN_PUBLISH_QUALITY_SCORE` | já fixo `95.0` no workflow | — |

**O `GITHUB_TOKEN` do próprio repo já cobre o upload de Release** (nada a configurar — usado pelo publicador do Instagram).

## 5. Roteiro de ativação em fases (do jeito mais seguro)

**Fase 0 — Criar o repo (hoje)**
1. `git init` no diretório do projeto, `.gitignore` com `output/`, `engine_3d/node_modules/`, `__pycache__/`, `data/*` (ou commitar dados vazios), `.env`
2. Push → **repo público** → o workflow já aparece na aba Actions
3. Preencher só `GEMINI_API_KEY` + `GROQ_API_KEY` (todos os gates de upload `false`)
4. `workflow_dispatch` manual (channel=pt) → conferir artifact do MP4 no run

**Fase 1 — YouTube automático (semana 1)**
- Criar OAuth client + refresh token do canal (script 1×, salvo nos secrets)
- `ENABLE_YOUTUBE_UPLOAD=true` → 2 Shorts/dia publicando sozinhos

**Fase 2 — TikTok (semana 2, opcional e SEM auditoria)**
- Você posta manualmente: todo vídeo aprovado cai em `data/tiktok_queue.md` com link de download (Release do repo) + legenda pronta
- Só se quiser 100% auto no futuro: app no TikTok for Developers → auditoria → `publish_tiktok()` já está pronto no código (`src/social_publishers.py`)
- ⚠️ Monetização TikTok exige vídeos ≥61s (Creator Rewards) — nossos têm 40–58s; veja `ALGORITMO_PLATAFORMAS.md`

**Fase 3 — Instagram Reels (semana 3)**
- Conta Business/Creator vinculada a página do Facebook + app review da Meta
- `ENABLE_INSTAGRAM_UPLOAD=true` (o `video_url` público já é resolvido automaticamente)

**Fase 4 — Fábrica em escala (mês 2+)**
- Adicionar canais: só acrescentar entradas em `CHANNELS` (config.py) + matrix do workflow + secrets `_*_PT`/`_*_EN` equivalentes
- `weekly_optimizer.yml` ajusta estratégia pelo desempenho real (o código já lê `data/posted_history.json`)

## 6. Riscos honestos (e mitigação já embutida)

| Risco | Mitigação |
|---|---|
| Políticas de conteúdo repetitivo/IA nas 3 plataformas | o pipeline já varia tópico (topic engine), estilo e duração; **disclosure de conteúdo gerado por IA** no upload (YouTube pede marcação; TikTok/IG têm toggle) — recomendo ativar |
| Cron do GitHub Actions atrasar (janela de 15–60 min) | worker Cloudflare redundante + `concurrency` anti-duplicação |
| Render falhar em runner | auto-reparo de câmera + re-render no próprio job; artifact sempre salvo (`if: always()`) |
| Qualidade cair sem ninguém olhando | gate ≥95 com **WYHIWYS determinístico** (v10) — nada malfeito é publicado; semanal o optimizer compara com desempenho real |
| Token OAuth expirar | refresh token offline não expira por inatividade (só por revogação) |

## 7. O que eu já modifiquei no projeto nesta sessão (resumo)

1. `src/social_publishers.py` — **novo** (TikTok + Instagram + Release-asset URL pública)
2. `main.py` — publica nas 3 plataformas após o gate; histórico grava ids de TikTok/Instagram
3. `.github/workflows/daily_3d_factory.yml` — cron nativo `0 14 * * *`, `concurrency`, secrets multi-plataforma, timeout 40 min
4. (v10, anterior) storyboard + quality gate com as 3 lições calibradas

Próximo passo natural quando você criar o repo: **Fase 0** — um `git init/push` e o primeiro `workflow_dispatch` manual já entrega o primeiro MP4 gerado na nuvem, sem publicar nada ainda.
