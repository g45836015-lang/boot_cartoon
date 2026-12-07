# 🌎 Estrutura de Canais — Bloco BR + Bloco Gringo (1 vídeo → 3 plataformas)

**Seu desenho está correto e o código JÁ é assim:** o workflow roda a matrix `["pt", "en"]` = **2 renders/dia** (um por bloco). Cada render é publicado automaticamente no YouTube + Instagram do bloco e cai na fila manual do TikTok do bloco. Nada de renderizar 1 vídeo por canal.

---

## 1. Resposta direta: quantos canais?

**Mínimo eficiente: 6 contas** (2 blocos × 3 plataformas) — é o que recomendo para começar:

| Bloco | YouTube | Instagram | TikTok | Idioma | Render/dia |
|---|---|---|---|---|---|
| 🇧🇷 **BR** | 1 canal PT | 1 conta Business PT | 1 conta PT | pt-BR | 1 (compartilhado) |
| 🌍 **Gringo** | 1 canal EN | 1 conta Business EN | 1 conta EN | inglês | 1 (compartilhado) |

- **Mesmo nome nas 3 plataformas dentro do bloco** (marca única por bloco) ✓ — sua ideia é a certa: reconhecimento cruzado, e a fila do TikTok já vem com o campo `channel: pt|en` para você não confundir.
- **Nomes DIFERENTES entre os blocos** (ex.: "CurioToon" gringo / "CurioToon BR" ou nomes totalmente distintos) — dois motivos: o algoritmo de cada plataforma classifica melhor uma conta com um idioma/cozinha única, e se um bloco for punido, o outro não carrega a marca.
- **Por que não mais canais agora:** YouTube avalia cada canal isoladamente e pune "canais relacionados" criados para contornar punição (política oficial); Instagram tem vigia de originalidade por conta; TikTok limita 5 usuários/24h por app não auditado (irrelevante para você que posta na mão, mas mais contas = mais trabalho manual sem ganho). **Escale só depois que o 1º bloco estiver monetizado.**

## 2. Regiões: o que dá para escolher e o que NÃO dá

| Plataforma | "Canal gringo" é possível? | Como o dinheiro gringo chega |
|---|---|---|
| **YouTube** | ✅ Sim, e é o mais fácil | O RPM do Short é pago pela **audiência** (país de quem assiste), não pela nacionalidade do canal. Conteúdo em inglês → audiência US/UK/CA/AU → RPM várias vezes maior que BR. Sua conta AdSense fica no Brasil (imposto aqui) — não precisa "conta americana". |
| **Instagram** | ✅ Sim (idioma do conteúdo) | Não tem programa aberto no BR (bônus por convite) → IG é funil de audiência nos dois blocos; audiência gringa no bloco EN cresce mais rápido com conteúdo EN. |
| **TikTok** | ⚠️ **Atenção**: Brasil É elegível ao Creator Rewards ✓, mas **não use VPN/conta fake gringa** — as regras exigem residência no país elegível e proíbem VPN expressamente (penalidade: perda do programa). | **TikTok PT = monetizável no Brasil** (10k seguidores + 100k views/30d + vídeos ≥61s). O TikTok EN também pode ser uma conta BR postando em inglês: algoritmo pode alcançar gringos, mas a monetização seguiria as regras BR. |

**Conclusão de região:** YouTube é onde a estratégia "gringo" vira dinheiro de verdade (audiência EN). TikTok: contas BR honestas (pt e o bloco EN postando em inglês). Nunca mascarar região no TikTok.

## 3. Orçamento de minutos do GitHub (sua preocupação central ✓)

| Cenário | Renders/dia | Min/mês (15–25 min/render) | Repo público (ilimitado) | Repo privado (2.000 min grátis) |
|---|---|---|---|---|
| Hoje: 2 blocos × 1 render | 2 | ~600–900 | ✅ folgado | ✅ cabe (apertado) |
| Ramp completo: 2 blocos × 3 renders | 6 | ~1.800–2.700 | ✅ folgado | ❌ estoura |

- **1 vídeo → 3 plataformas** já está implementado: o `publish_to_social()` do `main.py` manda o mesmo MP4 para YouTube (auto), Instagram (auto) e fila TikTok (manual) — **por bloco de idioma**.
- **Repo público resolve de vez** — e o Instagram já exige asset público de Release, então público é a escolha natural de qualquer forma.
- **Quando o ramp chegar em 2–3 renders/dia por bloco:** adicionar crons extras ao workflow (ex.: `0 13,18,21 * * *`) — o `warmup.py` libera cada execução conforme o estágio do histórico. É 1 linha; eu faço quando chegar lá.

## 4. Secrets por bloco (o que você vai criar em cada plataforma)

| Secret | Bloco BR | Bloco Gringo |
|---|---|---|
| `YOUTUBE_REFRESH_TOKEN_*` | `_PT` (OAuth no canal PT) | `_EN` (OAuth no canal EN) |
| `IG_USER_ID_*` / `IG_ACCESS_TOKEN_*` | `_PT` | `_EN` |
| TikTok | nenhum (fila manual) | nenhum (fila manual) |
| LLMs (compartilhados) | `GEMINI_API_KEY` + `GROQ_API_KEY` | os mesmos |

**YouTube com UM e-mail (como no seu canal-dark) ✓:** no mesmo e-mail Google, crie os 2 canais como **Brand Accounts** (YouTube → foto de perfil → "Trocar de conta" → criar canal). Isso NÃO exige nova verificação de telefone (a verificação é da conta Google, que você já tem). Como gerar os 2 refresh tokens: autorize o OAuth **com o canal certo selecionado** no seletor da conta Google antes de confirmar — um token por canal (`_PT` e `_EN`).

**Consequências de NÃO poder verificar telefone este ano (canais novos sem verificação):**
- ❌ Thumb customizada, postagens na Comunidade e alguns recursos avançados ficam trancados **até verificar** — para Shorts, thumb não é usada (frame automático), então impacto ~zero no nosso pipeline
- ✅ Upload via API, Shorts monetizáveis e YPP não exigem verificação de telefone
- ⚠️ Trade-off do e-mail único: canais vinculados à mesma conta compartilham a "reputação" — se um canal levar strike grave, os vinculados podem ser afetados. Mitigação: manter tudo dentro das políticas (o pipeline v10 já nasce com gate ≥95 + disclosure)

## 5. Roadmap de expansão (depois do 1º bloco monetizado)

O pipeline suporta novos blocos com **1 entrada em `CHANNELS`** (config.py) + 1 slot na matrix do workflow + secrets do bloco — vozes edge-tts prontas para **es-ES/es-MX, de-DE, fr-FR, ja-JP** etc. Sugestão de ordem por RPM/mercado: **es (2º mercado global) → de → ja**. Cada bloco novo = +1 render/dia (~600–900 min/mês no público, irrelevante).

**Cronograma sugerido (condensado do plano geral):**
1. Criar as 6 contas com nomes alinhados (mesmo nome por bloco) + aquecer TikToks 5–7 dias
2. Repo público + secrets de LLM → primeiro `workflow_dispatch` (channel=pt) → conferir MP4
3. YouTube: OAuth dos 2 canais → `ENABLE_YOUTUBE_UPLOAD=true`
4. Instagram: app review → tokens dos 2 blocos → `ENABLE_INSTAGRAM_UPLOAD=true`
5. TikTok: postar manualmente pela fila (`data/tiktok_queue.md`), 1/dia por conta no início
6. Revisar os 10 primeiros vídeos de cada bloco antes de deixar o cron diário solto
