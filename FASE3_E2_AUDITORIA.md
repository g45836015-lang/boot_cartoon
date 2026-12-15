# FASE 3 — E2: AUDITORIA DE INTEGRIDADE environment × worldSpec

Base: commit `c27aa3d0cd97b4904ccaec5b3b676d8bc69ce76c` (main). Nenhuma modificação de produção.
Testes criados (únicos arquivos novos): `test_environment_worldspec_integrity.py` e `engine_3d/smoke_worldspec_integrity.ts`.
Arquivos já aprovados na E1 preservados integralmente (SHA-256 verificados pré e pós E2).

## 1. Resumo executivo

O `worldSpec` é construído **uma única vez** (`storyboard_director.py` L1938, dentro do loop de finalização), a partir do `environment` **corrente naquele momento** + `narrationText`. Depois dele, **três sites ainda escrevem `shots[i]["environment"]`**: o **antiflicker** (L1033) e o **fallback de env inválido** (L1039), ambos dentro de `_validate_and_fix_geometry` (chamada em L2119), e o **balanceador v10.8** (cap 38% em L2181 e regra dos 3 consecutivos em L2194). Como nada reconstrói o worldSpec, todo shot cujo env é alterado após L1938 entrega ao render `environment` de um cenário e `worldSpec` de outro — comprovado em fluxo real: **12/12 shots divergentes** no caso E e **8/8 realocados** no caso C. O consumo TS agrava: o mundo renderizado segue o `worldSpec` (ThreeSceneCanvas L125-127/L201), mas **física, colisores e personagens seguem o `environment`** (PhysicsWorld L216/246/344/390) — o mesmo frame mistura duas fontes contraditórias (T3), e `normalizeWorldSpec` **propaga** o mundo stale ao shot seguinte quando este vem com ws vazio (T5). Descobertas além do mapeamento preliminar: (1) a validação geométrica **lê o worldSpec** (L1151 — navios preservados se `ground.pattern == "water_waves"`), portanto mover a construção do ws para o final **mudaria o comportamento do validador** (provado em G1/G2: mesmo env, mudando só o ws, o ship é mantido ou removido); (2) existe um **segundo site de escrita de worldSpec** — a continuidade v10.23 (L2105-2117) copia `ground`/`atmosphere` do shot anterior — que roda **antes** da validação e por isso nunca repara as divergências que ela cria (B2/E6); (3) `_build_world_spec` **não usa** `lightingMood` (variável morta desde v10.20(3)), logo a sanitização de mood pós-construção (L1955-1962) **não** diverge o ws; (4) `inject_final_cta`, `_diversify_fillers`, `_cap_custom_hero`, `_bind_prop_triggers`, `structural_lint`, `quality_gate_3d.py` e `monetary_context.py` não escrevem env/ws (verificado por janela de linhas + grep).

## 2. Fluxo real completo de execução (`build_scene_plan`, L1723+)

1. LLM → `raw_plan` (L1861-1862); `shots` do LLM verbatim (env não validado aqui).
2. `_split_into_visual_beats` (L1758) + `_rebalance_beat_text` + `_postprocess_beats` (L1763) — beats; `suggested_env` vem das frases (L263/282/303, **sem validação**).
3. **Merge** (L1887-1894): alinha shots×beats; escreve `environment` **se** ausente **ou** inválido → `b["suggested_env"]` (que pode ser inválido — sobrevive).
4. `_inject_literal_visuals` (L1927) + `_bind_prop_triggers` (L1929): 17 sites de escrita de `env` por ramos semânticos (L1405-1494).
5. `_diversify_fillers` (L1929/1930) + `_cap_custom_hero` (L1930/1931): sem escritas de env/ws.
6. Loop de finalização (L1937-2103): ids de props → **CONSTRUÇÃO do worldSpec (L1938, única)** → tema de multidão → sanitização de `lightingMood` (L1955-1962; lê env, escreve mood) → filtro dinheiro/caixas → escala BIG → framing v10.18/19 (L2070-2103; **lê** `worldSpec.perimeterScatter` em L2077 e `environment` em L2094-2096).
7. **Continuidade v10.23 (L2105-2117)**: shots consecutivos de mesma locação recebem `ground` (e `atmosphere` se mesmo mood) do shot anterior — **escrita de worldSpec #2**.
8. `_validate_and_fix_geometry` (L2119): antiflicker (L1030-1037, escreve env) → fallback de env inválido (L1038-1040, escreve env) → câmeras → personagens → props (**lê worldSpec** em L1151 p/ navios).
9. **Balanceador v10.8 (L2122-2197)**: cap 38% (L2181) e ≤3 consecutivos (L2194) — escreve `environment`; literais protegidos (`_is_literal_env`/DOMAIN_WORDS, substring).
10. `inject_final_cta` (L2201): infoProps do último shot apenas.
11. Retorno do plano; `structural_lint` (main.py L224) e quality gate: somente leitura.

Em `main.py`, `build_scene_plan` é chamado 3× (L178/206/234 — retentativas); nenhuma escrita de env/ws em main.py.

## 3. Matriz de modificações (ordem real)

| # | Função/etapa | Campo alterado | Condição de execução | Altera env? | Altera ws? |
|---|---|---|---|---|---|
| 1 | LLM `chat_json` (L1861) | cria shots (env verbatim) | sempre | define inicial | não |
| 2 | split/postprocess beats (L1758/1763) | beats (`suggested_env`, L263/282/303) | sempre; **sem validação** | não (ainda não há shots) | não |
| 3 | Merge (L1893-1894) | `environment` | env ausente **ou** ∉ VALID_ENVS → `suggested_env` (pode ser inválido) | **SIM** | não (ws não existe) |
| 4 | `_inject_literal_visuals` (L1927; writes L1405-1494) | `environment` (+props/câmera) | 17 ramos semânticos por fala/época | **SIM** (17 sites) | não (antes do ws) |
| 5 | `_bind_prop_triggers` (L1929) | props | sempre | não | não |
| 6 | `_diversify_fillers`/`_cap_custom_hero` (L1930-31) | — | — | não (verificado) | não (verificado) |
| 7 | **Construção worldSpec (L1938)** | cria `worldSpec` | sempre, por shot; dados: env corrente + narrationText (fala > ambiente); mood NÃO usado | — | **cria (única vez)** |
| 8 | Sanitização lightingMood (L1955-1962) | `lightingMood` | sempre (lê env `_env0`) | não | **não** (mood morto no build — provado) |
| 9 | Filtro dinheiro/caixas + BIG_SCALE (L1969-2058) | props | regex de citação | não | não |
| 10 | Framing v10.18/19 (L2070-2103) | `cameraMove`, posições | multidão/escala grande/**scatter_n≥24 (lê ws, L2077)**/ocean crowd (lê env) | não | não (só lê) |
| 11 | **Continuidade v10.23 (L2105-2117)** | `worldSpec.ground` (+`atmosphere`) | shots consecutivos com MESMO env (+ mesmo mood p/ atmosphere) | não | **SIM (site #2)** — sobrescreve ground derivado da fala (provado F4/F5) |
| 12 | **Antiflicker (L1030-1037, via L2119)** | `environment` | prev==next≠cur; cur ∉ {mine,gov,market,mansion}; sem props-âncora | **SIM (pós-ws)** | não (só lê ws, L1151) |
| 13 | **Fallback env inválido (L1038-40, via L2119)** | `environment` | env ∉ VALID_ENVS → street_plaza | **SIM (pós-ws)** | não |
| 14 | **Balanceador cap 38% (L2181)** | `environment` | count(env) > max(3, ⌈38%⌉); não-literal; i<último | **SIM (pós-ws)** | não |
| 15 | **Balanceador consecutivos (L2194)** | `environment` | run>3 mesmo env; não-literal | **SIM (pós-ws)** | não |
| 16 | `inject_final_cta` (L2201) | infoProps | último shot sem CTA | não | não |
| 17 | `structural_lint` (main L224) / quality_gate / monetary | — | — | não (verificado) | não (verificado) |
| 18 | TS: worldCache/ativo (TSCanvas L125-127, 201) | consumo | ws presente → **ws vence**; ausente → env | não | não (lê) |
| 19 | TS: PhysicsWorld (L216/246/344/390) e TSCanvas L277 | consumo | colisores/personagens/superfície por **environment** | não | não (ignora ws) |

Env-writes com worldSpec **já construído**: antiflicker, fallback, cap 38%, consecutivos (4 sites). Env-writes **antes** do ws: merge, inject. Ws-writes: construção (L1938, única) e continuidade (L2112-2117, antes da validação → não repara divergências posteriores).

## 4. Evidências (arquivo:linha)

- Construção única: `storyboard_director.py:1938` `s["worldSpec"] = _build_world_spec(s)`; `_build_world_spec` L849-1023 usa `environment` (L852) e `narrationText` (L851); `mood` (L853) atribuído e nunca usado.
- Merge: L1893-1894; Inject: L1331 (resolução) e writes L1405, 1408, 1411, 1417, 1420, 1423, 1426→1427, 1434, 1439, 1449, 1455, 1462, 1481, 1488, 1491, 1494 (+ escrito final por ramo).
- Continuidade: L2105-2117 (`_cur_ws["ground"] = dict(_prev_ws["ground"])` L2114-2115; atmosphere L2116-2117).
- Validação: antiflicker L1033; fallback L1039; leitura do ws L1151 (`_ground_pat`).
- Balanceador: L2181 (cap) e L2194 (consecutivos); ALT_ENVS L2124-2141; DOMAIN_WORDS L2142-2156; `_is_literal_env` L2158-2163.
- Consumo TS: `ThreeSceneCanvas.tsx` L125-127, 197-201, 212, 362-369, 392; `PhysicsWorld.ts` L216, 246, 344, 390; `types.ts` L291-293 (`worldSpec?` opcional).
- Provas runtime: casos A–G (Python) e T0–T6 (TS) abaixo; ordem das escritas provada por linhas + fluxo real (Seção 0 do teste Python).

## 5. Resultados dos casos A–F

| Caso | Cenário | Resultado | Veredicto |
|---|---|---|---|
| **A** | env inválido `ship_deck` sobrevive ao merge (suggested também inválido) → validação vira street_plaza | ws final **grass** (pré-validação); divergência campo a campo | **DEF reproduzido** (A3). Contraste: suggested ausente → merge corrige ANTES do ws → coerente (A4) |
| **B** | validação altera env com ws já construído (unidade) | fallback: ws grass stale (B1); antiflicker: shot de rua com ws **indoor** de vault (B2) | **DEF reproduzido ×2** |
| **C** | balanceador realoca 8/12 neutros | 8/8 realocados mantêm ws asphalt de street_plaza; os 4 não realocados coerentes | **DEF reproduzido** (C2) + contraste PASS (C3) |
| **D** | `_inject_literal_visuals` muda env (marítimo) | inject roda L1927 **<** L1938 → ws construído DEPOIS reflete ocean (water) | **Coerente (PASS)** — a divergência não nasce no inject |
| **E** | múltiplas alterações (12×ship_deck) + cadeia A-B-A | validação → street, balanceador → bank/gov/market; ws grass preso ao env ORIGINAL; 12/12 divergentes; 6 shots indoor-env × ws outdoor; A-B-A: antiflicker unifica envs e o ws indoor do meio sobrevive ao JSON final | **DEF reproduzido ×3** (E3/E4/E6) — última escrita vence no env; ws não acompanha nenhuma |
| **F** | caminho sem mudanças + continuidade | literal market_square coerente; determinismo byte-idêntico; continuidade copiou ground do anterior (water) SOBRESCREVENDO o sand derivado da fala — por design v10.23(4) | **PASS** (F1-F5); continuidade = ws-write #2 documentado |

Caso adicional **G (dependência)**: validação lê o ws — mesmo env street_plaza, ws water_waves mantém o ship; ws grass o remove (G1/G2). Consequência direta para Alternativa 1.

## 6. Testes criados e resultados

- `test_environment_worldspec_integrity.py` — Seção 0 (ordem real, sites únicos, não-dependência de mood, gate/monetary read-only) + casos A–G. **30 PASS / 7 DEF / 0 FAIL, exit 0**.
- `engine_3d/smoke_worldspec_integrity.ts` — T0 (precedência no consumo, verbatim do canvas) + T1-T6. **8 PASS / 4 DEF / 0 FAIL, exit 0**.
- Execução: `python3 test_environment_worldspec_integrity.py`; `cd engine_3d && npx esbuild smoke_worldspec_integrity.ts --bundle --platform=node --outfile=smoke_worldspec_integrity.cjs --log-level=error && node smoke_worldspec_integrity.cjs` (deps: `npm i --no-save three@0.170.0 cannon-es@0.20.0` — ambas já declaradas no package.json).

## 7. PASS / DEF / FAIL (separação clara)

**DEF (11 = 7 Python + 4 TS)** — divergências reproduzidas no fluxo real/funções reais, NÃO convertidas em PASS:
1. A3: env street_plaza × ws grass (18 campos) — invalid env sobrevive ao merge.
2. B1: validação (fallback) deixa ws stale.
3. B2: antiflicker cria shot de rua com ws indoor (contradição indoor×outdoor).
4. C2: 8/8 realocados com ws asphalt stale.
5. E3: 12/12 divergentes (dupla mudança pós-ws).
6. E4: 6 shots env-interior × ws-outdoor nos dados do render.
7. E6: fluxo E2E completo — ws indoor sobrevive ao JSON final (A-B-A).
8. T1: render mostra o MUNDO do ws (bgColor #e8e2d6 ≠ #87CEEB) — env ignorado no mundo.
9. T3: mesmo frame: mundo vault + física/personagens de street (duas fontes em paralelo).
10. T4: isOutdoor decide pelo ws → partículas de interior em cena de rua.
11. T5: normalizeWorldSpec propaga o mundo stale ao shot seguinte (ws vazio).

**PASS (38 = 30 + 8)**: ordem real das escritas; construção única do ws; não-dependência de mood; gate/monetary/lint read-only; inject coerente (D); contraste merge-corrige (A4); não realocados coerentes (C3); caminho sem mudanças coerente + determinismo (F); continuidade reproduzida (F4/F5); dependência navios×ws (G1/G2); precedência/fallback TS (T0/T2); física env-driven (T3-ok); framing ws-driven (T6).

**FAIL: 0** em ambas as suítes.

## 8. Arquivos modificados (lista exata)

- **Criados**: `test_environment_worldspec_integrity.py` (471 l.); `engine_3d/smoke_worldspec_integrity.ts` (127 l.).
- **Build artifacts** (regeneráveis, não-fonte): `engine_3d/smoke_worldspec_integrity.cjs`; `node_modules` reinstalado `--no-save` (não persiste).
- **Nenhum arquivo existente foi alterado** (E1 verificado por SHA-256 pré/pós; produção por diff).

## 9. SHA-256 dos arquivos de teste

```
fbec09214969d16cde11ad04c7da350a7981105ee38bb9c622374924e066b3d6  test_environment_worldspec_integrity.py
04648e68c82b9d85105f06544fb56b9f2f37085647cce4a0ef511b548572a162  engine_3d/smoke_worldspec_integrity.ts
```

## 10. Zero arquivos de produção modificados

`diff -rq` integral vs clone do remoto (main = `c27aa3d`): **`src/` IDÊNTICO**, **`engine_3d/src/` IDÊNTICO**. E1 intocado: `166e83e1…` (py) e `4c88106a…` (ts) pré/pós E2. Regressões: E1 Python exit 0, E1 TS 39/13/0, `test_monetary_context.py` **351/351**, `py_compile` 6/6 (5 arquivos anteriores + novo).

## 11. Sem commit/push/merge/deploy

Nenhum comando git de escrita executado; `main` inalterada; nada publicado. E3–E6 não iniciadas.

## 12. Alternativas de arquitetura (SEM implementação)

### Alternativa 1 — Construção tardia do worldSpec
- **Mudança**: mover `s["worldSpec"] = _build_world_spec(s)` (L1938) para após o balanceador (antes de `inject_final_cta`, L2201), e reordenar a continuidade (L2105-2117) para depois dessa construção.
- **Arquivos**: apenas `src/storyboard_director.py`. **Funções**: `build_scene_plan` (único call site da construção).
- **Benefícios**: elimina a divergência na raiz por construção — ws sempre reflete o env FINAL; modelo mental simples; nenhum duplo registro.
- **Riscos (medidos nesta auditoria)**: (a) a validação **lê o ws** (L1151): com ws ausente, `_ground_pat=""` e o gate de navios muda de comportamento — G1/G2 provam que mudando só o ws o ship é mantido/removido; (b) `scatter_n` (L2077, framing) leria ws inexistente (0 sempre) → câmeras de planos abertos por cenografia densa deixariam de abrir; (c) a continuidade precisa ser reordenada (seu efeito atual acontece sobre envs PRÉ-validação; reordenada, passaria a operar sobre envs FINAIS e também repararia as cadeias do antiflicker — mudança de comportamento, não apenas de ordem).
- **Compatibilidade**: schema de saída idêntico; planos antigos sem ws seguem no fallback TS.
- **Testes necessários**: reexecutar E1+E2 (os DEF A/B/C/E devem desaparecer); nova caracterização do gate de navios (G1/G2 com nova ordem); testes de framing com scatter denso; testes de continuidade pós-validação; determinismo.
- **Regressões possíveis**: navios preservados/removidos em cenários de ws-water; câmera menos aberta em cenas densas; continuidade copiando grounds em novos pares same-env criados pela validação.

### Alternativa 2 — Reconstrução/sincronização pós-mudança (recomendação técnica)
- **Mudança**: manter a construção antecipada (validação e framing continuam exatamente como hoje) e, após o balanceador (antes de L2201), reconstruir: `for s in shots: s["worldSpec"] = _build_world_spec(s)` seguido de re-execução do bloco de continuidade sobre os envs finais.
- **Arquivos**: apenas `src/storyboard_director.py` (idealmente extraindo `_rebuild_worldspecs(shots)` + `_apply_scene_continuity(shots)` reutilizáveis). **Funções**: `build_scene_plan`; helpers novos internos.
- **Benefícios**: env×ws coerente no JSON final; comportamento do validador (navios, G1/G2) e do framing (scatter_n) preservados bit-a-bit durante o pipeline; custo desprezível (construção pura de dicts, O(shots)); continuidade mantida com semântica estendida (agora também repara cadeias do antiflicker).
- **Riscos**: dois pontos de construção (mitigável com helper único — risco de esquecimento em edições futuras); ws construído 2× por shot (custo trivial); efeitos de continuidade sobre envs finais precisam de caracterização nova (pares same-env criados pelo antiflicker/balanceador passam a ser normalizados — desejável, mas é mudança de saída).
- **Compatibilidade**: a mais alta — nenhuma etapa intermediária muda de comportamento; só o JSON final fica coerente.
- **Testes necessários**: assert de coerência por shot (ws == ws_expected(env final) salvo continuidade documentada); reexecução E1+E2; regressão de navios (G1/G2 inalterados); regressão de câmera; continuidade sobre cadeias pós-validação.
- **Regressões possíveis**: continuidade pós-validação pode sobrescrever grounds derivados da fala em novas cadeias (mesmo trade-off já aceito em v10.23(4)); dif de JSON em plans existentes (esperado — é a correção).

### Alternativa 3 (defesa em profundidade, complementar) — Guarda de coerência no lint
- **Mudança**: adicionar a `structural_lint` (read-only) uma checagem `env×ws` (ground esperado vs atual) e registrar problema `worldspec_stale:shot{ID}`; opcionalmente o quality gate deduz ponto por `cenario_incoerente`.
- **Arquivos**: `src/storyboard_director.py` (lint) e/ou `src/quality_gate_3d.py` (prompt de dedução).
- **Benefícios**: detecta qualquer drift futuro independente da alternativa escolhida; zero risco de comportamento (não altera dados).
- **Riscos**: não corrige nada sozinha; falso-positivo com a continuidade intencional (precisa exceção documentada).
- **Testes**: lint com plans divergentes sintéticos do próprio E2 e planos coerentes (F).

**Recomendação técnica (não implementada)**: Alternativa 2 + guarda da Alternativa 3 — preserva o comportamento comprovado do validador (dependência G) e do framing, minimiza o risco de regressão e corrige o JSON final; a Alternativa 1 é arquiteturalmente mais limpa, mas muda comportamento de validação (navios) e câmera (scatter_n) que hoje dependem do ws antecipado — exigiria decisão de produto sobre esses trade-offs.

## Limitações desta auditoria
Render TS provado por construção THREE.js real (bgColor/fog/colliders/posições), não por captura pixel-a-pixel (sem GPU). Casos A–E reproduzidos com FakeLLM determinístico (mesmo padrão aprovado na E1/Fase 2); não houve cenário que não pudesse ser reproduzido — os 11 DEF foram todos reproduzidos. A origem última de envs inválidos (LLM real) segue fora de escopo (idem E1). `resolveCharacterPositions` caracterizado com pose única determinística (colisão de parede do vault), não exaustivo.
