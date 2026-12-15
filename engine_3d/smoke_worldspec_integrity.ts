// FASE 3 — E2: integridade environment × worldSpec — lado do CONSUMO (render TS).
// Complementa test_environment_worldspec_integrity.py: mostra o que o renderizador
// FAZ com um shot cujo environment diverge do worldSpec (dados reais do fluxo Python).
//   cd engine_3d && npm i --no-save three@0.170.0 cannon-es@0.20.0
//   npx esbuild smoke_worldspec_integrity.ts --bundle --platform=node --outfile=smoke_worldspec_integrity.cjs --log-level=error && node smoke_worldspec_integrity.cjs
// Contadores: ok = comportamento atual confirmado; DEF = divergência reproduzida e
// documentada (nunca contada como aprovado); FAIL = inesperado. Exit 1 só se FAIL > 0.
import * as fs from 'fs';
import * as THREE from 'three';
import { buildDynamicWorld3D, normalizeWorldSpec, mapEnvironmentToWorld } from './src/DynamicWorld3D';
import { resolveCharacterPositions, getEnvironmentColliders } from './src/PhysicsWorld';
import { WorldSpec, ShotSpec } from './src/types';

let pass = 0;
let def = 0;
let fail = 0;
const defList: string[] = [];
const failList: string[] = [];

function ok(cond: boolean, label: string, extra?: unknown) {
  if (cond) { pass++; console.log('  ok', pass, '-', label); }
  else { fail++; failList.push(label); console.error('  FAIL INESPERADO:', label, extra !== undefined ? JSON.stringify(extra) : ''); }
}
function defekt(reproduziu: boolean, label: string, extra?: unknown) {
  if (reproduziu) { def++; defList.push(label); console.log('  DEF-documentado -', label, extra !== undefined ? JSON.stringify(extra) : ''); }
  else { fail++; failList.push('divergência não reproduziu: ' + label); console.error('  FAIL INESPERADO (divergência não reproduziu):', label); }
}

// Stub de canvas 2D (makeGroundTexture/makeSkyTexture usam document.createElement)
const ctxStub: Record<string, unknown> = {
  fillStyle: '', strokeStyle: '', lineWidth: 1, globalAlpha: 1,
  fillRect: () => {}, beginPath: () => {}, moveTo: () => {}, lineTo: () => {},
  ellipse: () => {}, fill: () => {}, stroke: () => {},
  createLinearGradient: () => ({ addColorStop: () => {} }),
};
(globalThis as unknown as { document: unknown }).document = {
  createElement: () => ({ width: 0, height: 0, getContext: () => ctxStub }),
};

// ── Dados reais do catálogo (mesma fonte do render) ──
const WS_STREET = mapEnvironmentToWorld('street_plaza');
const WS_VAULT = mapEnvironmentToWorld('vault_room');

// Divergência REAL medida no fluxo Python (E2, caso E/cadeia A-B-A):
// env final street_plaza carregando o worldSpec que ficou do vault_room (indoor).
const divergentShot = {
  id: 's2', environment: 'street_plaza', lightingMood: 'warm_studio',
  worldSpec: WS_VAULT,
} as unknown as ShotSpec;

console.log('══ T0: fatos de código do consumo (ThreeSceneCanvas/types) ══');
const canvasSrc = fs.readFileSync('src/ThreeSceneCanvas.tsx', 'utf8');
ok(canvasSrc.includes("s.worldSpec\n          ? normalizeWorldSpec(s.worldSpec, prevWorld)\n          : normalizeWorldSpec(mapEnvironmentToWorld(s.environment, s.lightingMood), prevWorld)"),
   'T0: worldCache (L125-127) decide ws ? normalize(ws, prev) : normalize(mapEnvironmentToWorld(env)) — worldSpec VENCE quando presente');
ok(canvasSrc.includes('buildDynamicWorld3D(activeShot.worldSpec || mapEnvironmentToWorld(activeShot.environment, activeShot.lightingMood))'),
   'T0: mundo do shot ativo (L201) tem a mesma precedência (worldSpec || env)');
const typesSrc = fs.readFileSync('src/types.ts', 'utf8');
ok(/worldSpec\?\s*:\s*WorldSpec/.test(typesSrc),
   'T0: ShotSpec.worldSpec é OPCIONAL em types.ts — planos sem ws caem no fallback por env');

console.log('══ T1: shot divergente (env street_plaza × ws vault) — QUEM o render mostra? ══');
let prevWorld: WorldSpec | undefined;
const normalizedDiv = divergentShot.worldSpec
  ? normalizeWorldSpec(divergentShot.worldSpec, prevWorld)
  : normalizeWorldSpec(mapEnvironmentToWorld(divergentShot.environment, divergentShot.lightingMood), prevWorld);
const worldDiv = buildDynamicWorld3D(normalizedDiv);
const worldStreet = buildDynamicWorld3D(mapEnvironmentToWorld('street_plaza', 'warm_studio'));
defekt(worldDiv.bgColor !== worldStreet.bgColor,
   `T1 DEFECT: o shot de RUA renderiza o MUNDO DO VAULT (bgColor ${worldDiv.bgColor} ≠ ${worldStreet.bgColor}) — `
   + 'o worldSpec vence e o environment é ignorado na construção do mundo (replica fiel de L125-127/L201 com funções reais)');
ok(worldDiv.bgColor === WS_VAULT.atmosphere.fogColor,
   `T1: bgColor = fogColor do ws vault (${WS_VAULT.atmosphere.fogColor}) — interior = cor sólida`);
const coherentShot = { id: 's1', environment: 'street_plaza', lightingMood: 'warm_studio' } as unknown as ShotSpec;
const normCoherent = coherentShot.worldSpec
  ? normalizeWorldSpec(coherentShot.worldSpec, prevWorld)
  : normalizeWorldSpec(mapEnvironmentToWorld(coherentShot.environment, coherentShot.lightingMood), prevWorld);
ok(buildDynamicWorld3D(normCoherent).bgColor === worldStreet.bgColor,
   'T2 contraste: shot COERENTE (env street_plaza SEM worldSpec divergente) renderiza o mundo da rua — o fallback por env é coerente por construção');

console.log('══ T3: física/personagens AINDA seguem o environment (estado misto) ══');
ok(getEnvironmentColliders('vault_room').length === 2 && getEnvironmentColliders('street_plaza').length === 0,
   'T3: getEnvironmentColliders usa shot.environment (L216): vault_room tem 2 paredes, street_plaza 0 — a física é dirigida pelo ENV, não pelo ws');
const pose = [{ characterId: 'hero', position: [2.25, 0, -2.0], rotationY: 0, gesture: 'talk', expression: 'excited' }];
const posVault = resolveCharacterPositions(pose as never, 'vault_room', 0);
const posStreet = resolveCharacterPositions(pose as never, 'street_plaza', 0);
ok(JSON.stringify(posVault) !== JSON.stringify(posStreet),
   `T3: resolveCharacterPositions difere por env mesmo com a MESMA pose (${JSON.stringify(posStreet[0])} street × ${JSON.stringify(posVault[0])} vault) `
   + '— no shot divergente, personagens são posicionados p/ street SOBRE o mundo vault (estado misto reproduzido)');
defekt(JSON.stringify(posVault) !== JSON.stringify(posStreet) && worldDiv.bgColor !== worldStreet.bgColor,
   'T3 DEFECT: MESMO shot renderizaria mundo vault + personagens/física de street_plaza — as duas fontes divergem em paralelo no mesmo frame');

console.log('══ T4: partículas atmosféricas — decisão EXTRAÍDA DO CÓDIGO DE PRODUÇÃO e avaliada ══');
// O teste NÃO reproduz a condição manualmente: extrai a expressão EXATA de
// ThreeSceneCanvas.tsx (const isOutdoor = ...) e a avalia via new Function.
// Se a produção deixar de usar o worldSpec (atm) na primeira ramificação, os
// checks T4a (estático) e T4b/T4d (dinâmicos) falham → drift detectado.
function extractProductionExpr(src: string, decl: string): string {
  const i = src.indexOf(decl);
  const end = src.indexOf(';', i);
  return src.slice(i + decl.length, end).trim().replace(/^=\s*/, '').trim();
}
const isOutdoorExpr = extractProductionExpr(canvasSrc, 'const isOutdoor');
ok(/^\s*atm\s*\?\s*!atm\.isIndoor/.test(isOutdoorExpr) && isOutdoorExpr.includes('activeShot.environment'),
   'T4a (estático, produção): a expressão extraída é atm-first — usa o worldSpec quando presente e só cai para o environment como fallback (se a produção inverter/remover o ws, este check vira INESPERADO)');
const fnIsOutdoor = new Function('atm', 'activeShot', `return (${isOutdoorExpr});`);
const atm = divergentShot.worldSpec?.atmosphere;
defekt(fnIsOutdoor(atm, divergentShot) === false,
   `T4 DEFECT (avaliando a expressão REAL de produção): shot de RUA com atm.isIndoor=${atm?.isIndoor} do ws → isOutdoor=false → partículas de INTERIOR — a produção decide pelo worldSpec divergente`);
ok(fnIsOutdoor(undefined, { environment: 'street_plaza' } as unknown as ShotSpec) === true,
   'T4b (fallback de produção): sem worldSpec (planos antigos) a expressão usa o environment → street_plaza é outdoor — compatibilidade intacta');

console.log('══ T5: herança do normalizeWorldSpec PROPAGA a divergência ao shot seguinte ══');
const nextShot = { id: 's3', environment: 'bank_counter', lightingMood: 'warm_studio', worldSpec: {} as WorldSpec } as unknown as ShotSpec;
const normNext = nextShot.worldSpec
  ? normalizeWorldSpec(nextShot.worldSpec, normalizedDiv)
  : normalizeWorldSpec(mapEnvironmentToWorld(nextShot.environment, nextShot.lightingMood), normalizedDiv);
const worldNext = buildDynamicWorld3D(normNext);
defekt(worldNext.bgColor === worldDiv.bgColor,
   'T5 DEFECT: shot seguinte com worldSpec VAZIO HERDA o mundo stale do vault (normalizeWorldSpec com prev) — '
   + 'a divergência se propaga além do shot que a originou');

console.log('══ T6: enquadramento (openFraming/spread) — BLOCO REAL de produção avaliado ══');
// Extrai o bloco real (bigPropScale → scatterN → crowdN → openFraming → spread) e avalia.
const iBig = canvasSrc.indexOf('const bigPropScale');
const iSpreadEnd = canvasSrc.indexOf(';', canvasSrc.indexOf('const spread', iBig));
const framingBlock = canvasSrc.slice(iBig, iSpreadEnd + 1);
ok(framingBlock.includes('activeShot.worldSpec?.perimeterScatter') && framingBlock.includes('const openFraming') && framingBlock.includes('const spread'),
   'T6a (estático, produção): o bloco extraído de ThreeSceneCanvas.tsx calcula openFraming/spread A PARTIR de activeShot.worldSpec.perimeterScatter — decisão vinculada ao ws (se a produção trocar a fonte, este check vira INESPERADO)');
const fnFraming = new Function('activeShot', framingBlock + '\nreturn { bigPropScale, scatterN, crowdN, openFraming, spread };');
const frDiv = fnFraming(divergentShot);
ok(frDiv.scatterN === 0 && frDiv.openFraming === false && frDiv.spread === 1,
   `T6b: shot divergente (ws vault, scatterN=0) → openFraming=false, spread=${frDiv.spread} — CORREÇÃO da alegação original do T6: para o par street×vault a classificação aberto/fechado NÃO diverge (0 e 16 são < 24); a divergência real desse par é o MUNDO (T1), não o enquadramento`);
const frStreet = fnFraming({ ...divergentShot, worldSpec: WS_STREET });
ok(frStreet.scatterN === 16 && frStreet.openFraming === false,
   `T6c: mesmo shot com ws street (scatterN=16) → também fechado — classificação idêntica (fato medido; o scatter muda, a DECISÃO não, para pares do catálogo)`);
const frBoundary = fnFraming({ ...divergentShot, worldSpec: { ...WS_VAULT, perimeterScatter: [{ shapeType: 'boundary_probe', count: 30 }] } as WorldSpec });
ok(frBoundary.openFraming === true && frBoundary.spread === 1.28,
   `T6d (fronteira, ws SINTÉTICO declarado — nenhum world do catálogo atinge o limiar): scatterN=30 ≥ 24 → openFraming=true, spread=1.28 — prova de que a decisão RESPONDE ao scatterN do worldSpec`);
const frCrowd = fnFraming({ ...divergentShot, crowds: [{ count: 40 }] } as unknown as ShotSpec);
const frBig = fnFraming({ ...divergentShot, props: [{ scale: 1.9 }] } as unknown as ShotSpec);
ok(frCrowd.spread === 1.45 && frBig.spread === 1.45,
   `T6e: degraus do spread caracterizados: crowdN=40 → 1.45 e bigPropScale=1.9 → 1.45 (o spread também responde a multidão/escala, não só ao scatter)`);
let catalogMaxScatter = 0;
for (const e of ['street_plaza','market_square','ocean_harbor','battlefield','underground_mine','mansion_exterior','city_rooftop','space_launch','government_hall','bank_counter','vault_room','palace_throne','office_desk','bakery_shop','stage_spotlight','factory_floor']) {
  const n = (mapEnvironmentToWorld(e).perimeterScatter || []).reduce((a, b) => a + (b.count || 0), 0);
  if (n > catalogMaxScatter) catalogMaxScatter = n;
}
ok(catalogMaxScatter < 24,
   `T6f (catálogo real): máximo de scatter_n nos 16 worlds do catálogo TS = ${catalogMaxScatter} < limiar 24 → a reconstrução do worldSpec (Alternativa 2) NÃO muda openFraming/spread para NENHUM par env×ws real — não-regressão provada por enumeração`);

console.log('\n═════════ RESUMO E2 (TS: consumo environment × worldSpec) ═════════');
console.log(`  PASS (comportamento atual confirmado): ${pass}`);
console.log(`  DEF  (divergências reproduzidas e documentadas): ${def}`);
for (const d of defList) console.log(`        - ${d}`);
console.log(`  FAIL (inesperados): ${fail}`);
for (const f of failList) console.log(`        - ${f}`);
if (fail > 0) process.exit(1);
