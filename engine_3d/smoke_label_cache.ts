// FASE 1 (auditoria) — Testes do cache de texturas de rótulos (makeLabelTexture).
// Roda em node puro com stub de canvas 2D que REGISTRA o texto desenhado:
//   cd engine_3d && npm i --no-save three@0.170.0
//   npx esbuild smoke_label_cache.ts --bundle --platform=node --outfile=smoke_label_cache.cjs && node smoke_label_cache.cjs
import * as THREE from 'three';
import { buildSceneProp, makeLabelTexture, disposeLabelTextureCache, pruneLabelTextureCache, labelRegistryStats } from './src/Props3D';
import { ScenePropSpec } from './src/types';

let pass = 0;
function ok(cond: boolean, label: string, extra?: unknown) {
  if (!cond) {
    console.error('FAIL:', label, extra !== undefined ? JSON.stringify(extra) : '');
    process.exit(1);
  }
  pass++;
  console.log('  ok', pass, '-', label);
}

// ---- Stub de canvas: cada canvas grava o último fillText + conta criações ----
interface StubCtx {
  fillStyle: string; strokeStyle: string; lineWidth: number;
  textAlign: string; textBaseline: string; font: string;
  fillRect: () => void; strokeRect: () => void; fillText: (t: string, x: number, y: number) => void;
  measureText: (t: string) => { width: number };
  __lastText?: string;
}
interface StubCanvas {
  width: number; height: number; getContext: () => StubCtx; __lastText?: string;
}
let canvasesCreated = 0;
(globalThis as unknown as { document: unknown }).document = {
  createElement: (): StubCanvas => {
    canvasesCreated++;
    const ctx: StubCtx = {
      fillStyle: '', strokeStyle: '', lineWidth: 1, textAlign: '', textBaseline: '', font: '',
      fillRect: () => {}, strokeRect: () => {},
      fillText: (t) => { ctx.__lastText = t; canvas.__lastText = t; },
      measureText: () => ({ width: 120 }),
    };
    const canvas: StubCanvas = { width: 0, height: 0, getContext: () => ctx };
    return canvas;
  },
};

// Espionar dispose() de TODA textura (ciclo de vida)
let disposeCount = 0;
const origDispose = THREE.Texture.prototype.dispose;
THREE.Texture.prototype.dispose = function () { disposeCount++; origDispose.call(this); };
// espia dispose POR IDENTIDADE (usado pelos testes G)
const disposePerTex = new Map<THREE.Texture, number>();

const labelTex = (label: string): THREE.CanvasTexture & { image: StubCanvas } =>
  makeLabelTexture(label) as unknown as THREE.CanvasTexture & { image: StubCanvas };

// ---------- TESTE A — Textos diferentes NUNCA compartilham textura ----------
console.log('TESTE A — textos diferentes:');
const tA1 = labelTex('85 MILES');
const tA2 = labelTex('KEY');
const tA3 = labelTex('ANO 1530');
const tA4 = labelTex('83 NOBRES');
ok(tA1 !== tA2 && tA1 !== tA3 && tA1 !== tA4 && tA2 !== tA3 && tA2 !== tA4 && tA3 !== tA4,
  'A1: 4 textos -> 4 texturas DISTINCTAS');
ok(tA1.image.__lastText === '85 MILES', 'A2: textura de "85 MILES" desenha "85 MILES"', tA1.image.__lastText);
ok(tA2.image.__lastText === 'KEY', 'A3: textura de "KEY" desenha "KEY"', tA2.image.__lastText);
ok(tA3.image.__lastText === 'ANO 1530', 'A4: textura de "ANO 1530" desenha "ANO 1530"', tA3.image.__lastText);
ok(tA4.image.__lastText === '83 NOBRES', 'A5: textura de "83 NOBRES" desenha "83 NOBRES"', tA4.image.__lastText);
ok(canvasesCreated === 4, 'A6: exatamente 4 canvases criados (1 por texto)', canvasesCreated);

// ---------- TESTE B — Textos iguais reutilizam (seguro: material é por objeto) ----------
console.log('TESTE B — textos iguais:');
const tB1 = labelTex('85 MILES');
const tB2 = labelTex('85 MILES');
ok(tB1 === tB2 && tB1 === tA1, 'B1: 2 pedidos de "85 MILES" -> MESMA textura (cache hit)');
ok(canvasesCreated === 4, 'B2: NENHUM canvas novo criado (sem recriar textura)', canvasesCreated);
const tB3 = labelTex('85 miles'); // mesma chave: uppercase é EXATAMENTE o desenho
ok(tB3 === tA1, 'B3: "85 miles" -> MESMA textura (casefold idêntico ao render)');
const tB4a = labelTex('85 MILES AWAY!');  // desenha '85 MILES AWAY' (slice 0-14)
const tB4b = labelTex('85 MILES AWAY!!'); // desenha '85 MILES AWAY' (idêntico após slice)
ok(tB4a === tB4b && tB4a !== tA1, 'B4: inputs com MESMA string DESENHADA compartilham; textos desenhados diferentes não');

// ---------- TESTE C — Sequência intercalada retorna sempre o conteúdo certo ----------
console.log('TESTE C — sequência de rótulos:');
const c1 = labelTex('85 MILES'); ok(c1.image.__lastText === '85 MILES' && c1 === tA1, 'C1: 85 MILES -> 85 MILES');
const c2 = labelTex('KEY'); ok(c2.image.__lastText === 'KEY' && c2 === tA2, 'C2: KEY -> KEY');
const c3 = labelTex('85 MILES'); ok(c3.image.__lastText === '85 MILES' && c3 === tA1, 'C3: 85 MILES -> 85 MILES (mesma textura da C1)');
const c4 = labelTex('ANO 1530'); ok(c4.image.__lastText === 'ANO 1530' && c4 === tA3, 'C4: ANO 1530 -> ANO 1530');
const c5 = labelTex('KEY'); ok(c5.image.__lastText === 'KEY' && c5 === tA2, 'C5: KEY -> KEY');
ok(canvasesCreated === 5, 'C6: sequência sem criar canvas novo (5 = 4 do A + 1 do B4)', canvasesCreated);

// ---------- TESTE D — Ciclo de vida e descarte ----------
console.log('TESTE D — ciclo de vida:');
// D1/D2: descartar o material A não pode invalidar a textura usada pelo material B
const texKey = labelTex('KEY');
const matA = new THREE.MeshBasicMaterial({ map: texKey });
const matB = new THREE.MeshBasicMaterial({ map: texKey });
matA.dispose();
ok(matB.map === texKey && matB.map.image && !!matB.map.image.__lastText,
  'D1: descarte do material A NÃO invalida a textura do material B');
ok(disposeCount === 0, 'D2: material.dispose NÃO descarta a textura (map)', disposeCount);
// D3-D5: flush determinístico (contrato: sem objetos de cena vivos)
disposeLabelTextureCache();
ok(disposeCount === 5, 'D3: flush liberou TODAS as texturas do cache (dispose x5 = A + B4)', disposeCount);
const tD4 = labelTex('KEY');
ok(tD4 !== tA2 && tD4.image.__lastText === 'KEY', 'D4: pós-flush, "KEY" recria textura nova com conteúdo certo');
ok(disposeCount === 5, 'D5: recriação não dispara dispose nenhum (5 = contagem pós-flush)', disposeCount);

// A partir daqui, espia dispose em contador zerado
THREE.Texture.prototype.dispose = origDispose;
disposeCount = 0;
THREE.Texture.prototype.dispose = function () { disposeCount++; origDispose.call(this); };

// D6 — 49 rótulos distintos SEQUENCIAIS: cap 256 -> nada sai do cache
console.log('TESTE D6 — 49 distintos sequenciais (cap 256):');
const d6tex: (THREE.CanvasTexture & { image: StubCanvas })[] = [];
for (let i = 0; i < 49; i++) d6tex.push(labelTex(`ROTULO ${i}`));
ok(new Set(d6tex).size === 49 && d6tex.every(t => t.image.__lastText === `ROTULO ${d6tex.indexOf(t)}`),
  'D6a: 49 rótulos distintos -> 49 texturas, cada uma com o seu conteúdo');
ok(disposeCount === 0, 'D6b: NENHUM dispose em 49 inserções (cap 256 > 49)', disposeCount);
ok(labelTex('ROTULO 0') === d6tex[0], 'D6c: re-fetch de "ROTULO 0" -> MESMA textura (sem eviction em 49)');

// D9 — CENÁRIO DO REVISOR (#6): 49 rótulos distintos SIMULTÂNEOS na MESMA cena
console.log('TESTE D9 — 49 rótulos distintos SIMULTÂNEOS em uma cena:');
const mkProp = (lbl: string) => buildSceneProp({
  type: 'custom_3d', parts: [{ shape: 'box', size: [0.6, 0.6, 0.6], pos: [0, 0.5, 0], color: '#8a6a48' }],
  label: lbl, position: [1.55, 0, 0.35], scale: 1.2, triggerSec: 0,
} as unknown as ScenePropSpec, 1.0, 30, true);
const sceneMaps: THREE.Texture[] = [];
let canvBefore = canvasesCreated;
for (let i = 0; i < 49; i++) {
  const sign = mkProp(`SIMULT ${i}`).children.find(c => (c as THREE.Mesh).geometry?.type === 'PlaneGeometry') as THREE.Mesh;
  sceneMaps.push((sign.material as THREE.MeshBasicMaterial).map as THREE.Texture);
}
ok(new Set(sceneMaps).size === 49, 'D9a: 49 props SIMULTÂNEOS -> 49 maps distintos no mesmo frame');
ok(disposeCount === 0, 'D9b: NENHUM descarte durante a construção da cena (nenhuma textura em uso invalidada)', disposeCount);
ok(canvasesCreated - canvBefore === 49, 'D9c: 49 canvases, um por rótulo distinto');
// frame seguinte: reconstrução da MESMA cena — sem churn, sem descarte
let canvBefore2 = canvasesCreated;
const sceneMaps2: THREE.Texture[] = [];
for (let i = 0; i < 49; i++) {
  const sign = mkProp(`SIMULT ${i}`).children.find(c => (c as THREE.Mesh).geometry?.type === 'PlaneGeometry') as THREE.Mesh;
  sceneMaps2.push((sign.material as THREE.MeshBasicMaterial).map as THREE.Texture);
}
ok(sceneMaps2.every((m, i) => m === sceneMaps[i]), 'D9d: frame seguinte reusa TODAS as 49 texturas (cache estável)');
ok(canvasesCreated - canvBefore2 === 0 && disposeCount === 0, 'D9e: reconstrução com 0 canvas novo e 0 dispose (sem churn)');

// D10 — overflow REAL do teto (257 distintos > 256): eviction NUNCA faz dispose
console.log('TESTE D10 — overflow do teto (257 distintos):');
for (let i = 0; i < 257; i++) labelTex(`OVERFLOW ${i}`);
ok(disposeCount === 0, 'D10a: eviction LRU em 257 inserções -> 0 dispose (nunca invalida em uso)', disposeCount);
const ov0a = labelTex('OVERFLOW 0');   // saiu do LRU mas segue no REGISTRO: promoção de volta
const ov0b = labelTex('OVERFLOW 0');
ok(ov0a.image.__lastText === 'OVERFLOW 0' && ov0a === ov0b,
  'D10b: evictada re-buscada -> MESMA textura (promoção via registro, conteúdo correto)');
const ovLast = labelTex('OVERFLOW 256');
ok(ovLast.image.__lastText === 'OVERFLOW 256', 'D10c: o mais recente permanece servido corretamente');
const beforeFlush = disposeCount;
disposeLabelTextureCache();
ok(disposeCount > beforeFlush, 'D11: flush determinístico libera o cache em lote (contrato: sem objetos vivos)');
disposeCount = 0;

// ---------- TESTE E — Regressão: 4 objetos com rótulos diferentes ----------
console.log('TESTE E — regressão estrutural (node não renderiza; visual manual documentado):');
const labels = ['85 MILES', 'KEY', 'ANO 1530', '83 NOBRES'];
const maps: THREE.Texture[] = [];
for (const lbl of labels) {
  const g = mkProp(lbl);
  const sign = g.children.find(c => (c as THREE.Mesh).geometry?.type === 'PlaneGeometry') as THREE.Mesh;
  const mat = sign.material as THREE.MeshBasicMaterial;
  ok(!!mat.map, `E: prop com label "${lbl}" tem placa com map`);
  maps.push(mat.map as THREE.Texture);
  const drawn = ((mat.map as THREE.CanvasTexture).image as StubCanvas).__lastText;
  ok(drawn === lbl, `E: placa de "${lbl}" desenha "${lbl}" (e não outro texto)`, drawn);
}
ok(maps[0] !== maps[1] && maps[0] !== maps[2] && maps[0] !== maps[3] && maps[1] !== maps[2] && maps[1] !== maps[3] && maps[2] !== maps[3],
  'E: 4 objetos -> 4 texturas diferentes nos materiais (bug corrigido de ponta a ponta)');
ok(labelTex('85 MILES') === maps[0], 'E: o map do objeto É a textura cacheada do seu texto (compartilhamento por chave)');
disposeLabelTextureCache();

// ---------- TESTE F — Contagem de referências POR GERAÇÃO (revisão GPU) ----------
// Simula o ciclo real do ThreeSceneCanvas: a CADA frame, pruneLabelTextureCache()
// roda ANTES dos builds (prune avança o gerador); depois os props são construídos
// e re-selam suas texturas como "em uso". Textura sem fetch há >2 frames não tem
// material vivo (cenas morrem por frame) -> dispose determinístico.
console.log('TESTE F — ciclo por geração (prune 1x por frame, antes dos builds):');
THREE.Texture.prototype.dispose = origDispose;
disposeCount = 0;
THREE.Texture.prototype.dispose = function () { disposeCount++; origDispose.call(this); };
const frameBuild = (build?: () => void) => { pruneLabelTextureCache(); if (build) build(); };
const signMapOf = (lbl: string): THREE.Texture => {
  const sign = mkProp(lbl).children.find(c => (c as THREE.Mesh).geometry?.type === 'PlaneGeometry') as THREE.Mesh;
  return (sign.material as THREE.MeshBasicMaterial).map as THREE.Texture;
};

// F1: label usada TODOS os frames -> nunca descartada + MESMA textura (reuso)
disposeLabelTextureCache();
let f1tex: THREE.Texture | undefined;
for (let f = 0; f < 5; f++) {
  let cur: THREE.Texture | undefined;
  frameBuild(() => { cur = signMapOf('EM USO'); });
  if (f1tex === undefined) f1tex = cur;
  else ok(cur === f1tex, `F1 frame ${f}: MESMA textura reaproveitada`);
}
ok(!!f1tex && disposeCount === 0, 'F1: 5 frames usando a label -> 0 dispose (nunca derruba em uso)', disposeCount);

// F2: mesma label em 2 objetos no mesmo frame + no frame seguinte
disposeLabelTextureCache();
disposeCount = 0;
const f2signs: THREE.Texture[] = [];
frameBuild(() => { f2signs.push(signMapOf('PARCEIRO'), signMapOf('PARCEIRO')); });
frameBuild(() => { f2signs.push(signMapOf('PARCEIRO')); });
ok(f2signs[0] === f2signs[1] && f2signs[1] === f2signs[2], 'F2: 2 objetos mesma label + frame seguinte -> MESMA textura');
ok(disposeCount === 0, 'F2b: reuso entre frames com 0 dispose', disposeCount);

// F3: PARAR de usar -> sobrevive ao belt de 2, descartada EXATAMENTE na 3ª.
// IMPORTANTE: durante os frames SEM uso NÃO se faz fetch (fetch = uso real =
// re-sela a geração). Asserts só nos retornos do prune.
disposeLabelTextureCache();
disposeCount = 0;
let idTex: THREE.Texture | undefined;
frameBuild(() => { idTex = signMapOf('IDO'); }); // construído e selado NESTE frame
ok(labelTex('IDO') === idTex, 'F3-pre: build do frame usa a textura cacheada');
const p1 = pruneLabelTextureCache();
ok(p1 === 0, 'F3a: 1º frame sem uso -> 0 dispose (belt 2)', p1);
const p2 = pruneLabelTextureCache();
ok(p2 === 0, 'F3b: 2º frame sem uso -> 0 dispose (belt 2)', p2);
const p3 = pruneLabelTextureCache();
ok(p3 === 1, 'F3c: 3º frame sem uso -> descartada EXATAMENTE 1x', p3);
const f3new = labelTex('IDO');
ok(f3new !== idTex, 'F3d: re-fetch pós-dispose recria a textura (novo objeto)');
ok((f3new as unknown as { image: StubCanvas }).image.__lastText === 'IDO', 'F3e: recriada com o conteúdo correto');

// F4: 49 simultâneos por frame (cena real) + abandono total
disposeLabelTextureCache();
disposeCount = 0;
const f4maps: THREE.Texture[][] = [];
for (let f = 0; f < 4; f++) {
  const mapsFrame: THREE.Texture[] = [];
  frameBuild(() => {
    for (let i = 0; i < 49; i++) mapsFrame.push(signMapOf(`SIMULT ${i}`));
  });
  f4maps.push(mapsFrame);
}
ok(f4maps.every((mf, f) => mf.every((m, i) => m === f4maps[0][i])), 'F4a: 4 frames de cena com 49 rótulos -> texturas estáveis (reuso total)');
ok(disposeCount === 0, 'F4b: 4 frames de cena -> 0 dispose (nenhuma textura em uso derrubada)', disposeCount);
const q1 = pruneLabelTextureCache();
const q2 = pruneLabelTextureCache();
ok(q1 === 0 && q2 === 0, 'F4c: 2 reconciliações sem builds -> belt segura tudo', [q1, q2]);
const q3 = pruneLabelTextureCache();
ok(q3 === 49, 'F4d: 3ª reconciliação sem uso -> TODAS as 49 liberadas, cada uma 1x', q3);
ok(disposeCount === 49, 'F4e: contador de dispose confirma 49 (sem duplo-descarte)', disposeCount);

// F5: flush + prune NÃO fazem double-dispose (entrada sai do Map ao ser liberada)
disposeLabelTextureCache();
disposeCount = 0;
pruneLabelTextureCache(); // avança gerador com cache vazio
labelTex('UNICO');
labelTex('UNICO2');
const beforeF5 = disposeCount;
pruneLabelTextureCache(); pruneLabelTextureCache(); pruneLabelTextureCache(); // 3 frames ociosos
ok(disposeCount === beforeF5 + 2, 'F5: 2 texturas ociosas -> exatamente 2 disposes (sem duplo-descarte)', { antes: beforeF5, depois: disposeCount });
disposeLabelTextureCache();
ok(disposeCount === beforeF5 + 2, 'F5b: flush pós-prune não re-dispõe nada (cache já vazio)', disposeCount);
THREE.Texture.prototype.dispose = origDispose;

// ---------- TESTES G — Registro completo: LRU evictado NUNCA vira órfã ----------
// Arquitetura: eviction tira a chave APENAS do LRU de serviço (labelServeOrder);
// o REGISTRO (labelTexRegistry) mantém {tex, lastFrame} de TODAS as texturas até
// o dispose. O prune percorre o REGISTRO -> textura evictada continua monitorada
// e é descartada (exatamente 1x) quando ociosa >2 frames.
console.log('TESTE G — registro completo de texturas (eviction sem órfãs):');
THREE.Texture.prototype.dispose = origDispose;
disposePerTex.clear();
THREE.Texture.prototype.dispose = function () {
  disposePerTex.set(this, (disposePerTex.get(this) || 0) + 1);
  origDispose.call(this);
};
const disposeTotal = () => [...disposePerTex.values()].reduce((a, b) => a + b, 0);
const timesDisposed = (t?: THREE.Texture) => (t && disposePerTex.get(t)) || 0;

disposeLabelTextureCache();
// G1 — evicção com textura AINDA EM USO: 260 rótulos; no 1º frame o teto do LRU
// força evicção (260 inserts > 256) MAS o registro mantém todas; nos frames
// seguintes as evictadas são RE-BUSCADAS e promovidas de volta (comportamento
// correto: o teto governa chaves OCIOSAS lembradas, não o working set ativo)
const g1tex: THREE.Texture[] = [];
const g1fetch = () => { for (let i = 0; i < 260; i++) g1tex[i] = labelTex(`G1 ${i}`); };
let stats1: { registry: number; served: number; frameId: number } | null = null;
for (let f = 0; f < 4; f++) { pruneLabelTextureCache(); g1fetch(); if (f === 0) stats1 = labelRegistryStats(); }
ok(!!stats1 && stats1.registry === 260 && stats1.served <= 256,
  'G1a: no 1º frame houve EVICÇÃO (served<=256) e o registro guarda TODAS as 260', stats1);
ok(timesDisposed(g1tex[0]) === 0, 'G1b: "G1 0" foi evictada do LRU e EM USO -> 0 dispose');
for (let f = 0; f < 3; f++) { pruneLabelTextureCache(); g1fetch(); }
ok(timesDisposed(g1tex[0]) === 0, 'G1c: 7 frames de uso contínuo da evictada -> segue viva, 0 dispose');
ok(labelTex('G1 0') === g1tex[0], 'G1d: evictada re-buscada -> MESMA textura (promoção, sem duplicar textura)');

// G2 — evictada e ABANDONADA -> dispose EXATAMENTE uma vez
const g1_0 = g1tex[0];
for (let f = 0; f < 4; f++) {
  pruneLabelTextureCache();
  for (let i = 1; i < 130; i++) labelTex(`G1 ${i}`); // apenas subconjunto segue em uso
}
ok(timesDisposed(g1_0) === 1, 'G2: evictada abandonada -> dispose EXATAMENTE 1x (via registro)', timesDisposed(g1_0));
ok(labelTex('G1 0') !== g1_0, 'G2b: re-fetch pós-dispose cria NOVA textura (a antiga já não existe)');

// G3 — reutilização correta pós-evicções + ZERO descarte duplicado
const g3mix = ['G1 5', 'G1 130', 'G1 250', 'G1 0']; // servidas E evictadas-dispostas
const g3first = g3mix.map(l => labelTex(l));
const g3second = g3mix.map(l => labelTex(l));
ok(g3first.every((t, i) => t === g3second[i]), 'G3a: mistura servido/evictado -> MESMAS texturas no re-fetch');
ok(g3first.every((t, i) => (t as unknown as { image: StubCanvas }).image.__lastText === g3mix[i]),
  'G3b: conteúdo correto em cada textura');
ok([...disposePerTex.values()].every(n => n === 1), 'G3c: NENHUMA textura disposta 2x até aqui');

// G4 — FLUSH libera TUDO (dentro E fora do LRU), cada textura exatamente 1x
const regBeforeFlush = labelRegistryStats().registry;
const totalBeforeFlush = disposeTotal();
disposeLabelTextureCache();
ok(disposeTotal() - totalBeforeFlush === regBeforeFlush,
  'G4: flush -> dispose de TODAS as registradas (LRU + evictadas), 1x cada', { registradas: regBeforeFlush, liberadas: disposeTotal() - totalBeforeFlush });
ok(labelRegistryStats().registry === 0 && labelRegistryStats().served === 0, 'G4b: registro e LRU vazios pós-flush');

// G5 — STRESS: 40 frames × 30 rótulos novos + 10 quentes re-buscados por frame.
// Contabilidade EXATA (aut. B): o spy por identidade + o contador de canvases do
// stub provam que TODAS as criadas recebem dispose EXATAMENTE 1x — inclusive as
// 10 quentes — fechando o caminho "criada + removida do registro SEM dispose".
disposePerTex.clear(); // isola a contabilidade deste bloco (sem contaminação)
const canvBeforeG5 = canvasesCreated;
let hot: THREE.Texture[] = [];
for (let f = 0; f < 40; f++) {
  pruneLabelTextureCache();
  hot = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map(i => labelTex(`G5 QUENTE ${i}`));
  for (let i = 0; i < 30; i++) labelTex(`G5 ${f} ${i}`);
}
const createdG5 = canvasesCreated - canvBeforeG5; // diferença: imune a testes anteriores
const statsStress = labelRegistryStats();
ok(createdG5 === 1210, 'G5-0: exatamente 1210 texturas criadas (40×30 novos + 10 quentes)', createdG5);
ok(statsStress.registry <= 130, 'G5a: registro NÃO cresce indefinidamente (1200 criados; vivos = quentes + belt)', statsStress);
ok(statsStress.served <= 256, 'G5b: LRU sempre dentro do teto', statsStress.served);
for (let f = 0; f < 3; f++) pruneLabelTextureCache(); // abandono TOTAL
ok(labelRegistryStats().registry === 0, 'G5c: 3 reconciliações sem uso -> registro ZERADO (todas ociosas dispustas)');
ok(disposePerTex.size === createdG5, 'G5-novo: TODAS as criadas têm registro de dispose — nenhuma órfã escapou', { dispostas: disposePerTex.size, criadas: createdG5 });
ok([...disposePerTex.values()].every(n => n === 1), 'G5d: cada textura EXATAMENTE 1x');
ok(disposeTotal() === createdG5, 'G5e: disposeTotal == criadas (nem falta, nem sobra, sem contaminação)', { total: disposeTotal(), criadas: createdG5 });
ok(hot.length === 10 && hot.every((t, i) => timesDisposed(t) === 1), 'G5-hot: as 10 quentes também EXATAMENTE 1x cada');
const g5hot = labelTex('G5 QUENTE 3');
ok((g5hot as unknown as { image: StubCanvas }).image.__lastText === 'G5 QUENTE 3',
  'G5f: pós-stress, novo pedido recria com conteúdo correto');
disposeLabelTextureCache();
THREE.Texture.prototype.dispose = origDispose;

console.log(`\nFASE 1 — ${pass} checks VERDES (testes A–F + G1–G5 executados)`);
