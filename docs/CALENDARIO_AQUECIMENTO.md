# 🔥 Calendário de Aquecimento — como o ramp-up protege suas contas

**Sua preocupação é exatamente o que o sistema resolve.** O aquecimento tem **3 camadas** de proteção — a primeira trava tudo antes mesmo de renderizar.

---

## Camada 1 — Portão de cadência AUTOMÁTICO (`src/warmup.py`, já implementado e testado)

A primeira coisa que o workflow diário faz é consultar o histórico (salvo no próprio repo, em `data/posted_history.json`) e decidir se pode publicar. **Se travar, o job termina ali: zero minutos de render gastos.**

| Posts publicados no canal | Cadência liberada | O que acontece no cron diário (1×/dia) |
|---|---|---|
| 0–5 | **1 vídeo a cada 48h** | alterna: publica, pula, publica, pula… (runs pulados custam ~2–3 min só de setup) |
| 6–15 | **1 vídeo/dia** | publica todos os dias |
| 16–35 | **2 vídeos/dia** | com 1 cron/dia, continua 1/dia — você sobe de estágio adicionando crons |
| 36+ | **3 vídeos/dia (teto)** | idem — nunca passa do teto |

**Propriedade de segurança mais importante:** você pode adicionar **todos os crons extras desde o dia 1** (`0 14,17,20 * * *`). Os runs extra ficam travados pelo portão até o canal alcançar o estágio correspondente — **é impossível o canal entrar em burst acidental**, nem por erro de cron, nem por esquecimento. A frequência só aumenta quando o histórico cresce.

⚠️ Detalhe honesto: só **publicações** contam para o estágio (vídeos que passaram do quality gate e foram postados). O `--force` existe para casos manuais excepcionais.

## Camada 2 — Quality gate antes de qualquer publicação

Mesmo nos dias liberados, só vai pro ar o que passa de **95/100 + verificação WYHIWYS + CTA**. O sinal que dispara spam nas 3 plataformas não é só volume — é **volume de vídeo fraco/repetitivo**. O gate elimina exatamente isso (e o pipeline já nasce com o padrão v10: chips visíveis, CTA, pan-safety).

## Camada 3 — Higiene humana das contas (a parte que só você faz)

Nenhuma automação resolve "conta criada hoje postando em massa" — isso é sinal comportamental nas plataformas. Checklist por plataforma:

**TikTok (o mais sensível a conta nova):**
- Dias 1–2: só navegar na FYP, curtir, seguir 5–10 contas do nicho
- Dias 3–4: completar perfil (foto, bio), 3–5 comentários genuínos
- Dias 5–7: **primeiro post (só 1)** — pegue da fila `data/tiktok_queue.md`
- Semana 2+: 1/dia; horários **variados** (nunca exatamente 9:00 todo dia); alternar conjuntos de hashtags
- Nunca postar 2 vídeos em menos de 2h de diferença

**YouTube (1 e-mail, 2 Brand Accounts — como no seu canal-dark):**
- Mesmo e-mail → foto de perfil → "Trocar de conta" → criar canal (NÃO pede nova verificação de telefone)
- Completar perfil de cada canal (foto, banner, descrição, "sobre")
- Não fazer upload manual por cima do cron (o portão controla tudo)
- Sem verificação de telefone por enquanto: sem thumb custom/Comunidade (irrelevante para Shorts); upload via API funciona normal. Verificar quando liberar o limite no ano que vem
- Marcar disclosure de IA (já automático no uploader)

**Instagram:**
- Conta Business → perfil completo → 3–4 dias de uso natural antes do 1º Reels
- 1 Reels/dia (o mesmo do pipeline) é seguro para IG **se** original e sem watermark — ambos garantidos
- Monitorar `Account Status` no perfil semanalmente (mostra se perdeu elegibilidade de recomendação)

---

## 📅 Calendário concreto (cada bloco, pt e en, rodam independentes)

| Dias | YouTube (auto) | TikTok (manual) | Instagram |
|---|---|---|---|
| −7 a −1 | criar conta + perfil completo + verificar | criar conta + **aquecer navegando** | criar conta Business + perfil + uso natural |
| 1 | **post #1** (após seu review do MP4 do artifact) | aguardando (aquecimento) | aguardando (aquecimento) |
| 2 | pula (48h) | aquecendo | aquecendo |
| 3 | **post #2** | aquecendo | aquecendo |
| 5–7 | posts #3–4 (48h) | **1º post TikTok (1/dia a partir daqui)** | 1º Reels (1/dia, mesmo vídeo) |
| 8–14 | posts #5–6 → estágio 1/dia | 1/dia (horários variados) | 1/dia |
| Semana 3–4 | 1/dia (posts 7–16) | 1/dia → 2/dia se engajamento bom | 1/dia |
| Semana 5–6 | você adiciona 2º cron → 2/dia | 2/dia | 1/dia |
| Mês 2+ | 2/dia → 3º cron → teto 3/dia (36+ posts) | 2–3/dia | 1/dia (30/mês) |

**Total: ~6 semanas do zero ao ritmo máximo, sem dia de burst.** E os 10 primeiros vídeos de cada bloco você revisa antes de deixar o cron solto (o workflow salva o MP4 como artifact do run — dá para assistir tudo sem publicar nada).

## Regras de ouro resumidas

1. **O portão é one-way seguro:** pode deixar os 3 crons ativos desde o dia 1 — ele nunca deixa passar do estágio.
2. **Volume só sobe com histórico:** cada estágio exige posts reais publicados antes de liberar mais.
3. **Nenhum post manual extra por cima** (nem no YT): a cadência do pipeline é o ritmo do canal.
4. **Se uma conta tomar qualquer aviso:** pare 48–72h (não force com `--force`), revise o Account Status, volte 1 estágio.
5. **Aquecimento de conta ≠ aquecimento de postagem:** TikTok/IG precisam dos dias de navegação ANTES do 1º post; YouTube basta perfil completo.
