# FASE 3 — E2 COMPLEMENTO: revisão pós-auditoria ChatGPT (props, enquadramento e Alternativa 2)

Referências: branch `audit/fase3-e2` (commit `b9e803974ccee445adb5a8c4054364d69aa4d8c0`) revisada pelo ChatGPT; relatório principal `FASE3_E2_AUDITORIA.md`; base de produção `c27aa3d0cd97b4904ccaec5b3b676d8bc69ce76c` (main, intocada). **Nenhuma modificação de produção; nenhuma implementação de correção.**

Arquivos desta rodada:
- **`engine_3d/smoke_worldspec_integrity.ts`** — ATUALIZADO (T4/T6 production-bound; pedido 1).
- **`test_postbalance_environment_shift.py`** — NOVO (pedido 2/3/4). Criado como arquivo separado **para preservar byte-idêntico** o `test_environment_worldspec_integrity.py` já publicado/revisado em `b9e80397` (SHA `fbec0921…` — verificado inalterado); usa o mesmo harness e funções reais.
- **`FASE3_E2_COMPLEMENTO.md`** — este relatório.

---

## 1. Complementação dos testes TS — T4 e T6 (pedido 1)

Ambos deixam de replicar condições manualmente e passam a **extrair e avaliar o código real de produção** (`src/ThreeSceneCanvas.tsx`) via `new Function`, com **detectores de drift estáticos** que viram INESPERADO (FAIL) se a produção deixar de usar o worldSpec:

**T4 (partículas atmosféricas):**
- **T4a (estático)**: extrai a expressão real `const isOutdoor = …;` do canvas e exige que seja **atm-first** (`atm ? !atm.isIndoor : …` com fallback por `activeShot.environment`). Se a produção remover/inverter o uso do ws → check vira INESPERADO → drift detectado.
- **T4 DEFECT (dinâmico)**: avalia a expressão EXTRAÍDA com o shot divergente real (env street_plaza × ws vault indoor) → `isOutdoor=false` → partículas de INTERIOR em cena de rua (divergência reproduzida sobre o código de produção, não sobre uma cópia).
- **T4b**: avalia sem `atm` (planos antigos) → fallback por environment intacto (compatibilidade).

**T6 (enquadramento openFraming/spread):**
- **T6a (estático)**: extrai o bloco real (`bigPropScale → scatterN → crowdN → openFraming → spread`) e exige que calcule a partir de `activeShot.worldSpec?.perimeterScatter` — decisão vinculada ao ws; troca de fonte vira INESPERADO.
- **T6b/T6c**: avalia o bloco com o shot divergente (ws vault, scatterN=0) e com ws street (16): **ambos fechados** — **CORREÇÃO da alegação original**: para o par street×vault a classificação aberto/fechado NÃO diverge (0 e 16 < 24); a divergência real desse par é o MUNDO (T1), não o enquadramento. A frase original "recebe o enquadramento do cenário ERRADO" era imprecisa e foi substituída por fatos medidos.
- **T6d (fronteira, ws SINTÉTICO declarado)**: scatterN=30 → `openFraming=true`, `spread=1.28` — prova de que a decisão responde ao scatterN do worldSpec (nenhum world do catálogo atinge o limiar — ver T6f).
- **T6e**: degraus do spread caracterizados: crowdN=40 → 1.45; bigPropScale=1.9 → 1.45.
- **T6f (catálogo real)**: enumeração dos 16 worlds do `mapEnvironmentToWorld` → **máximo de scatter_n = 18 < 24** → a reconstrução do ws (Alternativa 2) NÃO muda openFraming/spread para nenhum par env×ws real (**não-regressão provada**).

Resultado da suíte TS atualizada: **15 PASS / 4 DEF / 0 FAIL, exit 0** (antes: 8/4/0; T1, T3, T5 inalterados; T4 reforçado; T6 substituído por 6 checks precisos).

---

## 2. Compatibilidade dos props após o balanceador (pedido 2)

**Descobertas que reenquadram o cenário** (todas medidas no fluxo real, `test_postbalance_environment_shift.py` Seção 0):
- Guards de reversão no inject: `ocean_harbor` (L1485-88 — fala própria **ou contexto** precisa citar o mar) e `office_desk` (L1492-94 — **só a fala própria**) revertem envs ANTES do ws; com texto próprio neutro, ocean/office nunca chegam ao balanceador → o cenário da revisão exige **palavras de mar no contexto da história** (outro beat) com fala própria neutra.
- Props-âncora sobrevivem ao inject sem citação (`allowed_unspoken` L1380: ship, warship_fleet, vault_door, earth_layers, mine_cart, custom_3d, cat_3d, dog_3d) → são exatamente eles que podem atravessar o balanceador vivos.
- `_diversify_fillers` (L363+) REMOVE prop dominante não-citado sem alternativa em `ALT` (ship não tem chave) — com ship em 13/13 shots ele é removido (J7); órfãos exigem contagem ≤ cap de repetição.

**Respostas diretas:**

1. **O prop incompatível permanece? SIM (reproduzido no fluxo real).** Caso I (14 shots: 9 ocean com ship ≤ cap, fala de mar só no beat 1): **3 shots com ship órfão** em `bank_counter`/`government_hall`/`market_square` (I-DEF1) e **4/9 realocados com ws `water_waves` stale** (I-DEF2). Nenhum step pós-balanceador re-checa props×env.
2. **Outros props sujeitos ao mesmo problema (medidos):**
   - **rocket dentro de office_desk** (J1: 3/12) — realocação **ENTRANTE** space→office burla a proibição L1470-71 (que roda no inject); city_rooftop→office é o mesmo caminho de classe.
   - **butter_block em y=1.13 (altura do balcão) fora do bank** (J2: 8 shots em gov/market/street) — posição **assada** no inject com o env pré-balanceador (a regra daria y=0.0; mesma classe: cheese_wheel, flower_3d, bulb_3d, L1500-16).
   - **multidão com formação/posição do convés** (`line`, z=−0.9) fora do ocean (J4: 9 shots) — regra L2094-96 rodou com env ocean.
   - **lightingMood `dramatic_vault` fora do vault** (J3: 8/8) — assado antes do balanceador; afeta `environmentIntensity` 0.45 e a chave de cache de mundos no TS.
   - **warship_fleet**: mesma classe do ship (mesmo gate L1147-57, mesmo `allowed_unspoken`, ausente do `ALT`).
3. **Proteções que IMPENDEM certos órfãos (documentadas):** vault_room literal + vault_door âncora → 0/12 realocados (J5a) → `vault_reveal` não vira órfão; computer_3d não alcançável (guard txt-only reverte office pré-ws e o computer é removido — J6b, 0/12); dominância de repetição remove ship 13/13 (J7).
4. **Outros efeitos colaterais da alteração tardia:** ws stale water em terra (I-DEF2); convés TS desaparece nos shots que saíram do ocean enquanto o ship órfão permanece (K3/I-DEF3); mood/intensidade inconsistentes (J3); multidões mal posicionadas (J4).
5. **Verificações necessárias após a última alteração de environment (checklist L, com âncoras):** re-validar props×env (navios/warship L1147-57; computer/rocket×office L1467-71; battlefield L1479-81; ocean L1485-88; bakery/office L1489-94); re-posicionar props com altura de balcão (L1500-16); re-sanitizar lightingMood (L1946-62); re-checar multidões do deck (L2094-96); rebuild do worldSpec + re-aplicar continuidade (L1938/L2105-17); opcionalmente re-checar demotion de `vault_reveal` (L1041-42) se a re-sincronização voltar a alterar env; **não** re-executar cap 38%/consecutivos (não alteram env).

Resultado da suíte Python do complemento: **24 PASS / 7 DEF / 0 FAIL, exit 0** (I-DEF1..3, J1..J4; FAIL 0).

---

## 3. Enquadramento após a reconstrução (pedido 3)

| Aspecto | Muda com o rebuild? | Evidência |
|---|---|---|
| `perimeterScatter` (conteúdo renderizado) | **SIM** (correção esperada — passa a refletir o env final) | K3; T6b/c |
| `scatterN` | **SIM** (ex.: ocean 12 → bank 0) | K1/K3 |
| `openFraming` / `spread` | **NÃO para nenhum par do catálogo** — máx. scatter_n 16 (Python) e 18 (TS) < limiar 24 | K1 + T6f (enumeração dos 16 envs nas duas linguagens) |
| Decisões de câmera em Python (`cameraMove`, `_OPEN_CAMS`, `_THIRDS`) | **NÃO** — já **baked** antes do balanceador; rebuild não as toca (comparação de snapshot antes×depois idêntica, K2); e como scatter nunca cruza 24, a decisão não dependia do scatter | K2 |
| Posicionamento de personagens e multidões (Python) | **NÃO muda com o rebuild** (K2) — mas já está stale em relação ao env final por causa do balanceador (J4) | K2/J4 |
| Mundo TS (bg/fog/ground/deck) | **SIM** — correção esperada; interage com órfãos (navio sem água) | T1/K3 |

**Separação esperado × regressão:** mundos renderizados mudando = **correção** (é o objetivo); openFraming/spread/câmera/posições estáveis = **não-regressão provada**; convés sumindo com navio órfão em terra = consequência visível do **órfão não resolvido** (reforça a necessidade da re-sincronização de props — não é regressão do rebuild em si).

---

## 4. Reavaliação da Alternativa 2 (pedido 4 — SEM implementação)

**O que a Alternativa 2 (rebuild do ws) resolve:** a divergência core env×ws no JSON final (I-DEF2 desaparece; dados internamente consistentes).

**O que ela NÃO resolve (novos riscos medidos):**
1. **Props órfãos persistem** (I-DEF3): navio sobre chão de pedra sem convés — pior na prática, pois os dados ficam "consistentes" com o impossível.
2. **Rocket em office** (J1), **manteiga flutuante** (J2), **mood stale** (J3), **multidão do convés em terra** (J4) — nenhum é tocado pelo rebuild.
3. Importante: esses 4 defeitos **já existem HOJE no produto** (independem da Alternativa 2 — são efeitos da alteração tardia de env em si).

**Alternativa 2 REVISADA (Alt-2′) — reconstrução + re-sincronização pós-balanceador** (ainda sem implementar):
- **Escopo ampliado**: após o balanceador (antes de `inject_final_cta`, L2201): (a) rebuild do ws (`_build_world_spec`) + re-aplicar a continuidade v10.23; (b) **re-executar apenas os gates de props×env com o env final** (navios L1147-57 — que, com o ws reconstruído, removeria os ships órfãos automaticamente, pois env≠ocean + ws sem water + sem `_noun`/citação; computer/rocket L1467-71; battlefield/ocean/bakery/office L1479-94); (c) re-posicionar props de altura de balcão (L1500-16); (d) re-sanitizar mood (L1946-62); (e) re-checar multidões do deck (L2094-96). Recomendação de fatoração: extrair helpers reutilizáveis (`_rebuild_worldspecs`, `_apply_scene_continuity`, `_revalidate_props_vs_env`) em vez de duplicar código.
- **Vantagens**: JSON final integralmente coerente (env×ws×props×mood×crowds); validador e framing preservados bit-a-bit durante o pipeline (dependência navios×ws G1/G2 intocada durante a validação); custo desprezível (O(shots)); corrige também 4 defeitos que hoje chegam ao produto.
- **Riscos**: dois pontos de mutação de props/ws (mitigável com helpers únicos); re-executar gates com env final pode REMOVER props que hoje sobrevivem (mudança de saída — desejada, mas precisa de caracterização por caso: ex. ship órfão removido é correção; rocket do space realocado a office seria removido — decisão de produto a confirmar com o auditor); continuidade sobre envs finais pode sobrescrever grounds derivados da fala em novas cadeias (trade-off já aceito em v10.23(4)); risco de esquecimento em edições futuras (mitigado pela Alternativa 3).
- **Comportamento que PRECISA ser preservado**: resultado da validação geométrica (navios×ws — G1/G2); cap 38%/consecutivos/literais; antiflicker; sanitização de mood para o env vigente na validação; framing Python (não re-executar); determinismo; schema de saída.
- **Testes de regressão necessários**: reexecutar E1 + E2 + complemento (os DEF I-DEF2, A/B/C/E da E2 devem desaparecer; I-DEF1/J1..J4 devem desaparecer APENAS se a re-sincronização for incluída — caso contrário permanecem e devem continuar documentados); novos testes por gate re-executado (ship removido pós-realloc; rocket removido ao entrar em office; butter reposicionada; mood re-sanitizado; crowd reposicionada); determinismo byte-idêntico; dif de JSONs de histórias reais (bateria de regressão visual).
- **Regressões possíveis**: remoção "a mais" de props em casos de borda (prop legítimo cuja citação ficou noutro beat — o gate usa fala própria+ws, mesmo critério atual); mudança de enquadramento NÃO esperada (provado K1/T6f); dupla aplicação de continuidade sobre mesmos shots (idempotência precisa ser garantida/testada).

**Comparação atualizada:** a Alternativa 1 (construção tardia) continua com os riscos medidos (muda o validador — navios — e o framing Python leria ws ausente) **e** não resolve sozinha os órfãos J1/J2/J3/J4 (que nascem do balanceador independentemente do ws). A Alternativa 3 (guarda de coerência no lint) continua complementar e agora ganha 3 novos checks úteis: `prop_incompativel:shot{ID}`, `mood_stale:shot{ID}`, `crowd_stale:shot{ID}`.

**Veredicto (recomendação técnica, não implementada): Alt-2′ (rebuild + re-sincronização) + guarda da Alt-3.** A Alt-2 "pura" (só rebuild) é INSUFICIENTE — torna os dados coerentes com um props impossível; a re-sincronização passa a ser obrigatória, não opcional. Sem escolha/implementação por conta própria — decisão final com o auditor.

---

## 5. Resultados das suítes desta rodada

| Suíte | PASS | DEF | FAIL | Exit |
|---|---|---|---|---|
| `test_postbalance_environment_shift.py` (novo) | 24 | 7 | 0 | 0 |
| `engine_3d/smoke_worldspec_integrity.ts` (atualizado) | 15 | 4 | 0 | 0 |

DEF (todos reproduzidos, nenhum convertido em PASS): Python — I-DEF1 (ship órfão ×3), I-DEF2 (ws water em terra ×4/9), I-DEF3 (Alt-2 pura mantém órfão), J1 (rocket em office ×3/12), J2 (manteiga y=1.13 ×8), J3 (mood dramatic_vault ×8/8), J4 (multidão do convés ×9). TS — T1, T3, T4, T5 (T4 agora avaliando a expressão real de produção).

Regressões: E1 py exit 0 e E1 ts exit 0 (hashes `166e83e1…`/`4c88106a…` intocados); E2 original py exit 0 (hash `fbec0921…` intocado); `test_monetary_context.py` **351/351**; `py_compile` **7/7**; `diff -rq` produção vs clone do remoto (main = `c27aa3d`) → **`src/` e `engine_3d/src/` IDÊNTICOS**.

## 6. Arquivos, hashes e conformidade

- **Criados/Atualizados nesta rodada** (a publicar em `audit/fase3-e2-complemento`; o SHA-256 deste próprio relatório é informado na resposta da entrega, pois é alterado por esta citação):
  - `test_postbalance_environment_shift.py` — `SHA-256 4990a53d7b17ee73c8adbf64e053c547a2faecfe835688b31c3bff5b39ad24dc`
  - `engine_3d/smoke_worldspec_integrity.ts` — `SHA-256 c70f8e9fed573fb39b37d3e47a60d3960df55e41151037e3090513a4a3bed380` (ATUALIZADO; a versão revisada anterior permanece na branch `audit/fase3-e2`, hash `04648e68…`)
- **Zero arquivos de produção modificados**; E1/E2 originais byte-idênticos; sem commit/push/merge/deploy nesta rodada ainda (push do complemento aguarda PAT, mesmo procedimento aprovado da E2); E3–E6 não iniciadas.

## 7. Limitações
Cenários reproduzidos com FakeLLM determinístico (padrão aprovado) — a ocorrência real depende do LLM produzir envs ocean/office/space com falas neutras no shot e contexto doméstico adequado; contagens exatas (3 órfãos, 4/9, 8/8, 9 etc.) valem para estas amostras determinísticas; prova de render segue por construção THREE.js (sem GPU); a simulação da Alt-2 no teste é uma reconstrução real do ws via `_build_world_spec` + comparação de snapshots, não uma implementação da alternativa.
