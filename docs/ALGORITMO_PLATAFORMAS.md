# 📊 Algoritmos das 3 Plataformas — Pesquisa completa para a Fábrica de Shorts 3D

**Objetivo:** crescer sem cair em spam/shadowban/desmonetização, com cadência segura desde o dia 1.
**Contexto:** canal novo, estilo dark/faceless, vídeos 3D cartoon com narração IA (40–58s), 100% originais.
**Data da pesquisa:** dez/2026 (políticas vigentes verificadas nas fontes oficiais).

---

## 1. YouTube Shorts — o mais importante (e o mais duro com IA)

### Como o algoritmo decide (oficial + verificável)
- Avaliação **por canal, não por vídeo**: revisores analisam seus uploads mais recentes, os mais vistos, os temas centrais e metadados [2](https://www.viibeo.com/blog/faceless-youtube-inauthentic-content-policy-2026), [5](https://www.revid.ai/youtube-ai-monetization-policy). Um padrão de "template" nos vídeos recentes desmonetiza o canal inteiro.
- **Out/2026:** as recomendações de Shorts passaram a priorizar conteúdo original e reduzir alcance de quem re-sobe conteúdo de outros — a punição por não-originalidade chega **antes** da revisão de monetização [4](https://milesinsights.com/youtube-inauthentic-content-policy/).
- **Jan/2026:** onda de remoções — 16 canais com 35M de inscritos e 4,7 bi de views apagados sob a política renovada [1](https://www.techtimes.com/articles/320629/20260715/youtube-wiped-35m-subscribers-over-ai-slop-now-its-judging-your-taste.htm). Estudo Kapwing: 21% dos primeiros 500 Shorts mostrados a contas novas eram "AI slop" — o YouTube está **filtrando ativamente** conteúdo IA genérico de contas novas.

### A regra que decide seu canal: "inauthentic content" (desde jul/2025, em 3 categorias desde jul/2026) [3](https://support.google.com/youtube/answer/1311392?hl=en), [5](https://www.revid.ai/youtube-ai-monetization-policy)
| ❌ Não monetiza | ✅ Oficialmente permitido |
|---|---|
| Mesmo template/voz/música/legenda em todo vídeo, trocando só o tema | Mesma intro/outro, **desde que o miolo seja diferente** |
| "Personagens na mesma situação com o mesmo desfecho repetidamente" | **Série com personagens fixos em episódios com história distinta** ← *é exatamente o nosso formato (hero/npc)* |
| Slideshows, texto rolando, listas sem narrativa | **"Usar IA para visualizar um personagem único e narrativa que você inventou"** ← *citado VERBATIM como exemplo permitido* |
| "Impressão de produção em massa" sem perspectiva original | IA como **ferramenta** para pesquisa/roteiro/edição de conteúdo com valor original |

⚠️ **O risco real do nosso pipeline:** a voz, a trilha (marimba), o estilo de legenda e a estrutura de 16 shots são idênticos em todo vídeo. A política pune o **padrão de similaridade** [2](https://www.viibeo.com/blog/faceless-youtube-inauthentic-content-policy-2026). Mitigações práticas (baratas no código):
1. **Variar o padrão do hook** entre vídeos (o LLM já gera hooks; vale restringir repetição — posso adicionar no `script_writer` uma lista de "hooks já usados" para não repetir estrutura).
2. **Alternar personas de voz** (edge-tts tem dezenas: Andrew/Thalita/Guy/Aria...) por vídeo ou por semana.
3. **Vary music key/tempo** no `sfx_mixer` (seed aleatória já existe — ampliar faixa).
4. **Você revisa manualmente os 10 primeiros vídeos** antes de deixar o cron solto (recomendação direta dos guias de faceless [2](https://www.viibeo.com/blog/faceless-youtube-inauthentic-content-policy-2026)).
5. **Disclosure de IA marcado** (já implementado no uploader — `containsSyntheticMedia`); disclosing não pune alcance, NÃO disclosing conteúdo realista sintético pune [4](https://milesinsights.com/youtube-inauthentic-content-policy/). (Cartoon estilizado nem é obrigatório, mas marcamos por segurança.)
6. Nunca narrar "conselhos" de **saúde/dinheiro/lei/política** como especialista — categoria 3 proíbe monetizar qualquer canal com persona IA nessas áreas [3](https://support.google.com/youtube/answer/1311392?hl=en). Curiosidades históricas/geek estão seguras.

### Cadência segura (seu ramp está PERFEITO)
O YouTube **não publica limite diário** — o sinal de spam é similaridade + volume [2](https://www.viibeo.com/blog/faceless-youtube-inauthentic-content-policy-2026). Sua curva (1/2 dias → 1/dia → 2/dia → teto 3/dia) é exatamente a recomendada; **agora ela está automatizada** no `src/warmup.py` (estágios por tamanho de histórico, validados em teste).

### Monetização (metas)
- YPP: 1.000 inscritos + **10M views de Shorts em 90 dias** (ou 4.000h de watch time/12m). Shorts paga ~45% da receita de anúncios ao criador.
- Apelação de desmonetização: janela de **21 dias**; guias recomendam apelar com **vídeo** (não só texto) mostrando o envolvimento humano criativo [1](https://www.techtimes.com/articles/320629/20260715/youtube-wiped-35m-subscribers-over-ai-slop-now-its-judging-your-taste.htm).

---

## 2. TikTok — cadência e aquecimento (você postando manualmente ✓)

### Por que manual é a escolha certa
- App não auditado só posta privado (`SELF_ONLY`) com **conta privada** no momento do post, máximo 5 usuários/24h [2](https://developers.tiktok.com/docs/en/content-sharing-guidelines) (pesquisa anterior). Sem endpoint de agendamento na API [4](https://reeling.app/blog/tiktok-content-posting-api-guide).
- **Agora implementado:** todo vídeo aprovado cai em `data/tiktok_queue.md` com link para download (Release do repo) + **legenda pronta para copiar/colar**. Você abre, baixa, posta. Nenhum secret do TikTok necessário.

### Aquecimento de conta nova (obrigatório segundo os guias) [4](https://clout.wtf/blog/tiktok-shadowban-guide), [2](https://multilogin.com/blog/tiktok-shadow-ban/)
| Dias | Ação |
|---|---|
| 1–2 | Só navegar na FYP, curtir, seguir 5–10 contas do nicho |
| 3–4 | Completar perfil (foto, bio), 3–5 comentários genuínos |
| 5–7 | **Primeiro vídeo (só 1)**, continuar interagindo naturalmente |
| Semana 2+ | 1–2/dia; aumentar devagar |

### Sinais de spam que o TikTok detecta [2](https://multilogin.com/blog/tiktok-shadow-ban/), [3](https://socialk.it/en/blog/tiktok-posting-frequency-guide)
- Postar em **intervalos exatos** (ex.: todo dia 9h00min) → **varie o horário** quando for postar manualmente
- Mesma **lista de hashtags** em todos os vídeos → alternar conjuntos
- Vários vídeos em **minutos** (burst) → nunca agrupar posts
- Conteúdo com **marca d'água de outra plataforma** → o nosso MP4 é nativo, sem watermark ✓ (grande vantagem dos que só cross-postam)
- Zona segura: **1–3/dia espaçados ≥2–4h**; arriscado 6–10/dia; flag em 10+/dia [2](https://multilogin.com/blog/tiktok-shadow-ban/)

### 💰 Aviso importante de monetização no TikTok
O **Creator Rewards Program** só paga vídeos com **≥1 minuto** (mire 61s+), conta **Pessoal** (não Business), 10k seguidores + 100k views/30 dias, e **Brasil é elegível** ✓ [1](https://www.tiktok.com/legal/page/global/tiktok-creator-rewards-program-eea/en), [4](https://www.sozee.ai/resources/tiktok-creator-fund-eligibility/). **Nossos vídeos de 40–58s não geram receita no TikTok** — eles constroem audiência. Quando quiser monetizar lá: adicionar no pipeline uma variante "tt" com duração-alvo de 60–75s (é só mudar `target_duration` por canal — me avise que eu implemento).

---

## 3. Instagram Reels — sinais e regras

### O algoritmo (oficial, Mosseri/Meta)
- **Três sinais que mais pesam:** watch time, likes e **sends por alcance** (compartilhamentos na DM pesam MAIS que likes para alcançar não-seguidores) [1](https://fliki.ai/blog/instagram-reels-algorithm), [5](https://socialpanda.io/blog/instagram-algorithm-explained-how-it-works-in-2026/).
- Distribuição em "escada": pequena amostra → melhor performado → público maior; ~45% dos Reels recomendados têm menos de 1 dia [1](https://fliki.ai/blog/instagram-reels-algorithm).
- Requisitos técnicos de recomendação: **≤3 min** ✓ (o nosso tem 43s), 9:16 sem bordas ✓, alta resolução ✓, **sem marca d'água** ✓ (publicamos o arquivo nativo direto), texto não cobrindo a tela ✓, hook nos primeiros 3s ✓ (nosso roteiro é hook-first), palavras-chave na **legenda** (não nos comentários) [3](https://fridai.fansnetwork.ai/en/blog/instagram-algorithm-2026).
- **Hashtags: máximo 5 por post** (cap oficial desde dez/2025) — nossas listas têm exatamente 5 ✓; Mosseri: hashtags não aumentam alcance significativamente [4](https://flocksocial.com/blog/instagram-algorithm).
- **Originalidade (desde abr/2026):** contas que postam principalmente conteúdo não-original **saem das recomendações** (seguidores ainda veem); recuperação exige % de posts originais nos últimos 30 dias. Só adicionar watermark/borda/crédito não torna original [2](https://www.virallized.com/how-does-the-instagram-algorithm-work). Nossa animação é 100% gerada = original ✓.
- **Label "AI-generated profile"** só para perfis com pessoa IA — cartoon/animadores IA **não precisam** [1](https://fliki.ai/blog/instagram-reels-algorithm).
- **Monitore o Account Status** (perfil → menu → Account Status): ali o Instagram diz abertamente se sua conta perdeu elegibilidade de recomendação [3](https://fridai.fansnetwork.ai/en/blog/instagram-algorithm-2026).

### Cadência
- FAQ oficial: quem mais cresce líquido posta **10+ Reels/mês** (≈ 3/semana); consistência > volume; contas pequenas seguram 3–5/semana com qualidade [2](https://www.virallized.com/how-does-the-instagram-algorithm-work), [5](https://socialpanda.io/blog/instagram-algorithm-explained-how-it-works-in-2026/).
- Pausas longas (~1 mês) zeram sinais — os primeiros posts de volta rendem menos [1](https://fliki.ai/blog/instagram-reels-algorithm) → nunca deixe o canal sumir por semanas.
- **Trial Reels** (manual): mostra o Reel só para não-seguidores antes; se performa bem em 72h, compartilha com seguidores — ótimo para testar hooks sem queimar o feed [2](https://www.virallized.com/how-does-the-instagram-algorithm-work).
- Monetização Reels no Brasil: sem programa aberto (bônus por convite) → IG é canal de **audiência/funil** no início; monetize via YT/TikTok.

---

## 4. Plano de cadência integrado (o que fica rodando)

| Plataforma | Semana 1–2 | Semana 3–6 | Depois | Automação |
|---|---|---|---|---|
| **YouTube** | 1/2 dias (automático pelo `warmup.py`) | 1/dia | 2/dia → teto 3/dia | ✅ total |
| **TikTok** | aquecimento 3–7 dias + 1 post/dia à mão | 1–2/dia à mão | 2–3/dia no teto | 📥 fila (`tiktok_queue.md`) |
| **Instagram** | 3/semana | 4–5/semana | 5–7/semana (10+/mês) | ✅ auto (após Fase 3) |

O `warmup.py` **controla o ramp do YouTube automaticamente** lendo o histórico — o estágio sobe sozinho conforme os posts se acumulam, exatamente sua curva. TikTok é você na mão (varie horário/hashtags — o arquivo da fila lembra isso). Instagram entra depois, já com cap natural dos guias.

## 5. Checklist anti-desmonetização (colado no projeto)

- [x] **Originalidade estrutural**: personagens fixos + histórias distintas por vídeo (exemplo OFICIAL permitido do YouTube)
- [x] **Disclosure de IA** no upload do YouTube (`containsSyntheticMedia`)
- [x] **Quality gate ≥95 + WYHIWYS**: nada genérico/quebrado vai pro ar
- [x] **Ramp-up automático** (warmup.py): sem burst no canal novo
- [x] **Sem watermark** em plataforma nenhuma (MP4 nativo)
- [x] **Hashtags ≤5** (padrão Instagram) e sem repetição da mesma lista no TikTok (fila manual)
- [ ] **Você revisa os 10 primeiros vídeos** antes de deixar o cron diário solto (recomendado por todos os guias)
- [ ] **Variar hooks/vozes/trilha** — posso implementar no `script_writer`/`voice_engine` quando você quiser (anti-"mesmo template")
- [ ] **Nunca**: persona IA dando conselho de saúde/dinheiro/lei/política (categoria 3 do YouTube) — manter em curiosidades/história/ciência leve
