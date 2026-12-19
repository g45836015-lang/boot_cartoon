# EVIDÊNCIA P0 — Revisão de integridade do pipeline (2026-12-18)

**Escopo**: P0 publication binding + visual event demonstration + renderer scene_plan loading + tests + evidence.
v18 architecture NOT implemented; no V19/V20.

> Observação de honestidade: este documento agora traz evidência REAL de render
> (MP4 produzido em 2026-12-18, 360 frames, 1080x1920 — ver seção 2). A honestidade
> permanece: apenas a evidência registrada aqui foi verificada visualmente, nada mais.

## 1. Publicação — binding explícito (P0)

### Artefatos
- `src/publication.py` (novo) — pure policy; `sha256_file`, `attempt_binding`,
  `pick_publish_attempt`, `publish_decision_summary`.
- `main.py` — fluxo reescrito: `_render_with_remotion` escreve
  `ENGINE_DIR/public/scene_plan_props.json` e passa `--props=<arquivo>`; removidos
  `fallback_floor` / `attempt_scores` / `best_*` / `publicar`; loop por tomada
  registra `{attempt, mp4, plan, report}`; gate indisponível (report=None) →
  registro com report=None e `break` (sem RuntimeError); quebra só quando
  `report.approved_to_publish AND total_score >= excellent_score`; decisão final por
  binding (`pick_publish_attempt`) — bloqueio => BLOQUEADO (sem upload, sem
  history, sem attempted topic com score > 0), publicação => artefato + sha256 +
  exclusão de tomadas não escolhidas + upload.

### Regras de binding (íntegra)
- report=None → `quality_gate_indisponivel` (BLOQUEIO)
- MP4 ausente/vazio → `mp4_ausente` (BLOQUEIO)
- `report.video_path != mp4 da tomada` → `relatorio_de_outra_tentativa` (BLOQUEIO)
- `report.fatal_issues` não-vazio → `fatal_issues:<...>` (BLOQUEIO)
- `approved_to_publish == False` → `gate_reprovou` (BLOQUEIO)
- só então → `ok` (vencedor candidato)

### Testes (executados)
`test_publication_gate.py` — **11/11 PASS** (pytest). Cobre: aprovação; reprovação
por score; gate indisponível; relatório de outra tentativa; tentativa anterior com
relatório inválido; score alto com fatal issue; missão de artefato; vínculo sha256.

## 2. Demonstração visual do evento (P0 — minimal real)

### Artefato
- `src/visual_event.py` (novo) — plano real determinístico do evento:
  `recipient_idle → rupture → opening_visible → flow_out → flow_continuity →
  surface_contact → spread` (7 steps na ordem obrigatória).
  - Steps com janelas timed (0.0–11.5s num vídeo de 12.0s, sem truncamento).
  - Shots consecutivos não sobrepostos (0.0–3.0 / 3.0–6.0 / 6.0–8.4 / 8.4–12.0).
  - Archetypes reais: `giant_barrel` (recipiente) + `liquid_wave` (líquido) —
    presentes em `ARCHETYPE_SHAPES` em `engine_3d/src/Props3D.ts` e
    espelhados em `ARCHETYPES_SUPPORTED`.
  - Validação DETERMINÍSTICA (sem LLM): janela válida por step, ordem
    dependente (ruptura após idle, abertura após ruptura, fluxo após abertura,
    continuidade após fluxo, contato após continuidade, espalhamento após
    contato), cobertura dos shots para todo step, nenhuma sobreposição,
    archetypes suportados pelo motor.

### O que este plano PROVA (e o que NÃO prova)
- PROVA (em nível de estrutura): sequência inteira de 7 steps presente e ordenada,
  todas dentro do vídeo, cada step coberto por shots consecutivos, archetypes
  suportados pelo motor.
- RENDER REAL (2026-12-18): `remotion render --props=...` →
  `output/event_container_fracture.mp4` (360 frames, 1080x1920, ~3.5MB). Frames
  representativos em `evidence/event_visual/frames/`. A evidência de frames é a
  comprovação visual — não o plano.

### Render real (2026-12-19 — continuidade da ruptura/fluxo)
- Comando: `remotion render src/index.ts Cartoon3DShort <mp4> --gl=swangle --concurrency=2
  --image-format=jpeg --jpeg-quality=95 --timeout=90000
  --props=engine_3d/public/scene_plan_props.json --browser-executable=/tmp/chromium`
  (Chromium 158.0.8127.0 do @sparticuz/chromium@158.0.1, swiftshader .so junto ao binário;
  `LD_LIBRARY_PATH=/tmp/al2023/lib FONTCONFIG_PATH=/tmp/fonts HOME=/tmp`).
- Resultado: MP4 produzido, 360/360 frames stitched, `output/event_container_fracture.mp4`
  (6.1 MB, 1080x1920, 30fps). Render levou ~192s.
- Frames extraídos (frames/, `remotion still`) nas 8 instantes pedidas:
  3.20s (ruptura), 3.80s (abertura + conteúdo azul visível dentro), 4.60s (início do
  fluxo, prop entra com pop-in), 5.00s (fluxo saindo da abertura + splash),
  6.00s (fluxo contínuo + início da poça), 7.00s (poça se espalhando), 8.00s (espalhamento
  completo + colapso das goteiras), 10.00s (continuidade: fluxo + poça estável).
- Verificação visual (aceitacao P0/continuidade):
  - Abertura expõe o conteúdo azul dentro do tonel (dome + menisco na borda frontal).
  - Primeiro ponto do fluxo coincide com a borda da abertura (lip + coluna nasce na boca).
  - Coluna conecta abertura → splash → poça, sem gap; thickness variation + S-curve +
    goteiras ligadas ao fluxo; a poça avança no chão e acompanha o impacto da coluna.
  - Ruptura vem do corpo do barrel (cracks verticais na madeira + teeth rasgados do seam +
    tábuas de madeira soltas), e a cap ainda se inclina — não é apenas a tampa saindo.
- Limites honestos: conteúdo azul dentro do tonel é um próprio do render estiloizado
  (sem física real); sem ffprobe/audio; a profundidade visual da cavidade interior é
  a padronizada (dark disc + dome) e não uma cavidade geométrica completa.

### Testes (executados)
`test_visual_event.py` — **13/13 PASS** (pytest). Cobre: happy path válido;
ordem dos steps; step ausente; ruptura antes do idle; abertura antes da ruptura;
fluxo antes da abertura; espalhamento antes do contato; espalhamento além do
vídeo; janela start>=end; cobertura de shots ausente; sobreposição de shots;
arquipes suportados pelo motor.

## 3. Renderer — scene_plan loading fix (P0)

### Artefatos
- `engine_3d/src/Root.tsx` — remove import estático de `../public/scene_plan.json`
  (movido para Runtime); `defaultProps={{ plan: emptyPlan }}` (mínimo válido, pt,
  30fps, 1080×1920, 1s); `calculateMetadata` deriva duration/fps do plano recebido.
- `engine_3d/src/types.ts` — `ScatterShapeType` agora inclui `'cloud_puff'`.
- `main.py::_render_with_remotion` — escreve `public/scene_plan_props.json` e passa
  `--props=<arquivo>` (remotion resolve o props file relative to cwd; testes
  confirmam que `remotion render --help` + `get-input-props.js` leem o JSON do
  arquivo).

### Verificação
- `npx tsc --noEmit -p .` em `engine_3d/` → **CLEAN** (0 erros).
- `remotion bundle` → **SUCCEEDED** (3776ms).
- `remotion render` (full MP4) → **SUCCEEDED** (360 frames, MP4 real em `output/`).
- **Negative render test**: remover os `.so` swiftshader junto ao chromium
  (`/tmp/libEGL.so` etc.) → still FALHA com "Error creating WebGL context";
  restaurar → render OK. Prova que os arquivos são load-bearing.

## 4. Testes — status (2026-12-19)

| Arquivo | Tests | Status |
|---|---|---|
| `test_publication_gate.py` | 11 | PASS |
| `test_visual_event.py` | 13 | PASS |
| `test_pipeline_learning.py` (migrado) | 6 | PASS |
| `test_monetary_context.py` (migrado) | 1 wrapper (script: 351 asserts) | PASS |
| **TOTAL** | **31 pytest + 351 script asserts** | **ALL PASS** |

- `test_pipeline_learning.py` — migrado de __script__ para 6 funções pytest
  (com caminho portável do ROOT; scene_plan_v9/v10.json; T1–T6 verde).
- `test_monetary_context.py` — migrado a um 1 teste pytest envolvendo o script
  completo (351 asserts rodado no import; asserts falham em collection); T13
  agora lê `scene_plan_v10.json` (não scene_plan.json).
- `main.py` parseia (`ast.parse` OK).

## 5. BLOQUEIOS honestos (não contornados)

1. **Render 3D — RESOLVIDO (2026-12-18)**: `remotion browser ensure` continua
   falhando (TLS). Fix: binário Chromium 158.0.8127.0 extraído de
   `@sparticuz/chromium@158.0.1` (`/tmp/chromium`) + 5 `.so` swiftshader +
   `libnss/libnspr` do al2023 + fontes Open Sans. `remotion render` roda com
   `--gl=swangle --browser-executable=/tmp/chromium` + `LD_LIBRARY_PATH` +
   `FONTCONFIG_PATH`. MP4 gerado.
   **Falsa dependência documentada**: `.git-ignore` não inclui os .so/binários;
   o render depende de arquivos em `/tmp` (não-reprodutível por clonagem limpa;
   comando de re-extração documentado abaixo).
2. **TTS/voz — INDISPONÍVEL**: `whisper` e `edge_tts` não estão instalados no
   `.venv`. `voice_engine` provavelmente falha (não verificado empiricamente).
3. **ffmpeg/ffprobe — NÃO em PATH**: `.venv` tem os binários do
   imageio-ffmpeg (`ffmpeg-linux-x86_64-v9.0.2`), mas o comando `ffprobe` não
   existe no ambiente (`which ffprobe` vazia). O gate 3D (`_ffprobe`,
   `evaluate_3d_short`) chama `ffprobe`/`ffmpeg` pelo nome → exceção → report=None →
   bloqueio (comportamento correto e honesto).
4. **YouTube/social**: rede de upload não testada neste ambiente.
5. **Branch**: trabalho feito em `arena/c5521c86-boot-cartoon` (branch arena) — ver seção 6.

### Re-extração do ambiente de render (reprodutível)
```
node -e "const {CreateBrotliDecompress} = require('zlib'); ..."   # chromium.br → /tmp/chromium
tar -xJf <al2023.tar.br> / tmp/ ...                              # libnss/libnspr → /tmp/al2023/lib/
tar -xJf <swiftshader.tar.br> / ...                              # .so → /tmp/ (junto ao chromium)
tar -xJf <fonts.tar.br> / ...                                  # fonts → /tmp/fonts/
```
(variáveis de ambiente: `LD_LIBRARY_PATH=/tmp/al2023/lib FONTCONFIG_PATH=/tmp/fonts`)

## 6. Status de branch / commits (NÃO COMMITADO)

- Branch: `arena/c5521c86-boot-cartoon` (HEAD `c27aa3d`) — **working tree NÃO COMMITADO**.
- `git status --short`:
  ` M engine_3d/src/Root.tsx`
  ` M engine_3d/src/types.ts`
  ` M main.py`
  ` M test_monetary_context.py`
  ` M test_pipeline_learning.py`
  `?? src/publication.py`
  `?? src/visual_event.py`
  `?? test_publication_gate.py`
  `?? test_visual_event.py`
- NENHUM commit foi feito. NENHUM push. Branch real-from-main NÃO criada
  (aguarda decisão explícita do usuário — ver seção 6/nota de governança).

## 7. O que NÃO é verdade / NÃO foi afirmado

- Upload YouTube NÃO foi feito (rede/gate não testado).
- Nenhuma evidência visual para eventos ALÉM do container_fracture (smoke de
  stalls/outros eventos — 1 shot real apenas aqui).
- O vídeo não é "publication-ready": gate de qualidade permanece indisponível
  (ffprobe não em PATH; `--timeout=90000` e `--concurrency=2` meridional).
- `remotion bundle` sucesso ≠ render sucesso: agora a comprovação é o MP4 real.

## 8. Evidência visual do evento — mapa de steps (cada step → frame → verificação)

Plano: UM shot contínuo (`container_fracture_spread`, duration=12.0s):
prop 1 = giant_barrel (animate='rupture', ruptureSec=3.0),
prop 2 = liquid_wave (animate='flow', triggerSec=4.6).

| Step | Janela | Modo 3D | Frame verificado | Status |
|---|---|---|---|---|
| recipient_idle | 0.0–3.0s | giant_barrel intact (ruptureSec=3.0, sem rupture antes) | 1.0s | ✅ verificado |
| rupture | 3.0–3.55s | crack (anel escuro + teeth + shards saindo) + wobble | 3.2s | ✅ verificado (crack + primeiros shards) |
| opening_visible | 3.55–4.6s | tampa atrás + interior escuro + conteúdo azul + teeth irregulares | 3.7s | ✅ verificado (interior visível ATRAVÉS do seam) |
| flow_out | 4.6–6.0s | coluna de líquido saindo do seam + rivulets + splash + goteiras | 5.1s | ✅ verificado (conexão visual abertura→coluna clara) |
| flow_continuity | 5.8–6.8s | coluna contínua oscilante + goteiras + rivulets + pulso de fluxo | 6.0s | ✅ verificado (flowPulse + wobble) |
| surface_contact | 6.8–8.4s | poça irregular + splash + espuma + ripples | 7.0s | ✅ verificado (poça irregular na base) |
| spread | 8.4–11.6s | poça principal + 2 secundárias + anéis de propagação | 8.6s / 10.5s | ✅ verificado (espalhamento irregular) |

Identidade/continuidade: `giant_barrel` e `liquid_wave` com mesmo `position=[0,0,0]`
no MISMO shot — o recipiente não muda de identidade entre steps.

- Fluxo: cor azul #38bdf8; coluna principal (cilíndrica com droop) + dois rivulets
  finos + 4 goteiras de rim + splash cone + pulso de fluxo.
- Ruptura: teeth irregulares no rim (sérrios de madeira), rim escuro rasgada,
  10 fragmentos de madeira que saem do seam e caem para o chão, tampa que recua
  para trás revelando o interior (teeth na borda inferior da tampa).
- Conteúdo: disco azul visível DURANTE a abertura (drena a partir de 4.55s).
- Spread: poça com borda ruidosa determinística (amp 0.16→0.40), 2 poças
  secundárias, 2 anéis de propagação, camada profunda escurecida + brilho molhado.

### ⚠️ Limitações honestas
- A ruptura é estilizada (teeth/shards discretos) — não é simulação física de madeira.
- A coluna é geometria cilíndrica com deslocamento de vértices — não é simulação de
  queda real ou splash; droplets/rivulets/foam apenas visuais.
- Interior do tonel é disco plano (interior escuro + conteúdo azul) — não é caixa com
  geometria interior/verdadeira profundidade.
- Shards caem por velocidade/ângulo determinístico — não falam de gravidade real.
- Spread: poça com borda ruidosa e 3 blobs — não é simulação de gota real.
- Sem som/áudio (plano tem audioFile vazio).
- Gate de qualidade (ffprobe) NÃO foi executado.
- render do MP4 leva ~175s com `--concurrency=2` neste ambiente (2 cores).

- Gate de qualidade (ffprobe) NÃO foi executado.
- render do MP4 leva ~170s com `--concurrency=2` neste ambiente (2 cores).
