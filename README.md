# Cartoon 3D Auto Factory (`Three.js + Remotion + Python`)

Fábrica 100% automatizada e gratuita (`$0`) de YouTube Shorts em **animação 3D estilizada** (estilo Ricks Clips), para canais em **Inglês (`en`)** e **Português Brasil (`pt`)**, com nicho misto (**curiosidades bizarras reais + dinheiro & história em 2ª pessoa**).

## As 6 Regras Aplicadas Automaticamente
1. **Personagens 3D Estilizados + Rigging Determinístico** (`engine_3d/src/Character3D.ts`): cabeça esférica expressiva, pernas apoiadas em `y=0`, acessórios (`beret`, `scarf`, `suit_tie`, `glasses`, `crown`, `chef_hat`, `hard_hat`, `cap`).
2. **7 Ambientes 3D Completos** (`engine_3d/src/Environments3D.ts`): nunca fundo cinza vazio (`bank_counter`, `vault_room`, `street_plaza`, `factory_floor`, `office_desk`, `stage_spotlight`, `city_rooftop`).
3. **InfoProps 3D Integrados** (`engine_3d/src/Props3D.ts`): placas, calendários e contadores 3D que entram em cena no instante exato dos números narrados.
4. **22 Expressões Faciais + 5 Extras** (`engine_3d/src/FaceAtlas.ts`): trocas de expressão escondidas durante piscadas de olho (`sweat_drop`, `tear_drop`, `anger_vein`, `blush`, `sparkle`).
5. **Gestos Sincronizados Antecipados**: extração exata de timestamps palavra-por-palavra via Groq Whisper (`whisper-large-v3-turbo`), disparando gestos `5–6` frames (`~0.18s`) antes da palavra-chave.
6. **Câmera 9:16 Contínua + Auto-Reparo Quality Gate (`> 95.0`)**: 9 movimentos de câmera alternados a cada tomada, legendas seguras acima dos controles (`bottom: 560`), trava multimodal Gemini + FFmpeg e auto-reparo de câmera caso alguma tomada fique obstruída.

## Secrets no GitHub Actions (Settings -> Secrets and variables -> Actions)
- `GEMINI_API_KEY`
- `GROQ_API_KEY`
- `CF_ACCOUNT_ID` e `CF_API_TOKEN`
- `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN_EN`, `YOUTUBE_REFRESH_TOKEN_PT`
- `ENABLE_YOUTUBE_UPLOAD`: `"true"` (ou `"false"` para apenas gerar os artifacts MP4 de teste)

## Automação Diária + Semanal via Cloudflare Cron
1. Edite `GITHUB_REPO` em `scripts/cloudflare_cron_worker.js` para o seu repositório (`"SeuUsuario/cartoon-3d-factory"`).
2. Configure Cron Triggers no Cloudflare Worker:
   - Diário: `0 14 * * *` -> dispara `daily_3d_factory.yml` (`en` e `pt` em paralelo)
   - Domingo: `0 23 * * 0` -> dispara `weekly_optimizer.yml`

## 🚀 v10 — Multi-plataforma + aprendizado do último vídeo

Esta versão incorpora as melhorias calibradas quadro a quadro do último render (v10):

- **Chips informativos sempre visíveis**: tabela `SAFE_CHIP_POS_BY_ENV` por ambiente (o antigo clamp universal os tornava invisíveis em mansion/market/bank)
- **CTA automático** "INSCREVA-SE!/SUBSCRIBE!" como end-card no último shot de todo vídeo
- **Pan-safety**: props nas bordas são puxados para dentro do quadro em `pan_left`/`pan_right`
- **Quality gate com verificação WYHIWYS determinística**: cruza narração×visual (40+ tokens PT/EN) e barria o defeito do v9 (92,87 < 95)
- **Ramp-up automático** (`src/warmup.py`): 1/48h → 1/dia → 2/dia → teto 3/dia conforme o histórico cresce; runs bloqueados custam ~2 min (morrem antes do render)
- **Publicação**: YouTube (auto, com disclosure de IA) · Instagram Reels (auto) · TikTok (**fila manual** em `data/tiktok_queue.md` com legenda pronta)
- **Otimizador dominical**: retenção/views/likes por canal (YT Analytics + IG Insights) → veredito + estratégia que alimenta os tópicos da semana (`data/relatorio_semanal.md`)

### Setup das chaves
Guia completo clique-por-clique: **`docs/GUIA_CHAVES_PASSO_A_PASSO.md`**
Scripts auxiliares:
- `python3 scripts/get_youtube_refresh_token.py --channel pt --secrets client_secret.json`
- `python3 scripts/setup_instagram_tokens.py --short-token XXX --app-id X --app-secret Y --channel pt`

### Documentação
| Doc | Assunto |
|---|---|
| `docs/PLANO_AUTOMACAO_100.md` | Arquitetura da fábrica, custos, fases de ativação |
| `docs/CHECKLIST_CHAVES_API.md` | Todas as chaves (o que é, onde criar, validade) |
| `docs/ALGORITMO_PLATAFORMAS.md` | Pesquisa dos algoritmos YT/TikTok/IG + anti-desmonetização |
| `docs/ESTRUTURA_CANAIS.md` | Blocos BR/Gringo, regiões, minutos do Actions |
| `docs/CALENDARIO_AQUECIMENTO.md` | Ramp-up dia a dia das contas |
| `docs/CRIACAO_DOS_CANAIS.md` | Nomes, bios, avatares/banners (pasta `branding/`) |

### Teste
`python3 test_pipeline_learning.py` — valida warm-up, CTA, chips, WYHIWYS com planos reais (6/6 ✓)
