import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { Custom3DPart, InfoPropSpec, ScenePropSpec } from './types';

let cachedGlobeTex: THREE.CanvasTexture | null = null;
function getGlobeTexture(): THREE.CanvasTexture {
  if (cachedGlobeTex) return cachedGlobeTex;
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 256;
  const ctx = c.getContext('2d')!;
  const grad = ctx.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, '#0284c7');
  grad.addColorStop(0.5, '#0369a1');
  grad.addColorStop(1, '#0284c7');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 512, 256);

  // Calotas polares
  ctx.fillStyle = '#e0f2fe';
  ctx.fillRect(0, 0, 512, 22);
  ctx.fillRect(0, 234, 512, 22);

  // Continentes estilizados
  ctx.fillStyle = '#22c55e';
  const blobs = [
    [95, 82, 42, 34, 0.2],
    [130, 152, 24, 42, 0.15],
    [255, 76, 48, 28, -0.1],
    [262, 134, 34, 44, 0.1],
    [355, 86, 62, 38, -0.15],
    [412, 168, 30, 22, 0.2],
  ];
  for (const [x, y, rx, ry, rot] of blobs) {
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, rot, 0, Math.PI * 2);
    ctx.fill();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  cachedGlobeTex = tex;
  return tex;
}

// v10.23.1 FASE 1 (auditoria): cache de rótulos POR TEXTO — antes um único slot
// (`cachedLabelTex`) devolvia a PRIMEIRA textura para TODAS as chamadas seguintes,
// independente do texto (todo rótulo do vídeo exibia o texto do primeiro!). A chave
// é EXATAMENTE a string desenhada (`slice(0,14).toUpperCase()`, sem trim) — mesma
// chave ⇔ mesmo conteúdo renderizado; textos visualmente diferentes nunca colapsam.
// ARQUITETURA DE DUAS RESPONSABILIDADES (v10.23.1 FASE 1, revisão GPU #2):
// 1) LRU DE SERVIÇÃO (labelServeOrder, teto 256) — quais CHAVES o cache serve para
//    reuso; eviction remove a chave APENAS daqui (nunca faz dispose).
// 2) REGISTRO COMPLETO (labelTexRegistry) — TODA textura criada pelo sistema fica
//    aqui com seu lastFrame ATÉ o dispose definitivo. Texturas removidas do LRU
//    CONTINUAM registradas e monitoradas — a versão anterior tinha o buraco de
//    órfãs: sair do Map do cache fazia o prune nunca mais encontrá-las (VRAM sem
//    gestão). O REGISTRO é a ÚNICA estrutura que dispõe; ao dispor, a entrada sai
//    dele -> cada textura recebe dispose EXATAMENTE UMA VEZ e não sobra referência
//    permanente. Fetch de textura evictada ainda-viva a PROMOVE de volta ao LRU
//    (mesmo objeto, sem duplicar textura).
// CONTAGEM DE REFERÊNCIAS POR GERAÇÃO: todo material com rótulo vive em tempNodes,
// reconstruído A CADA FRAME pelo ThreeSceneCanvas (rigs/mundos memoizados não usam
// labels) — "em uso hoje" ⇔ "foi buscado neste frame". pruneLabelTextureCache roda
// 1× por frame ANTES dos builds, percorre o REGISTRO e faz dispose SOMENTE de
// entradas não buscadas há > idleFrames frames (cena de frame antigo já não existe)
// — libera VRAM deterministicamente sem nunca derrubar textura em uso. Segurança
// residual: mesmo num material persistente hipotético, dispose() não invalida o
// objeto Texture (canvas vive via material.map.image) — three.js re-uploda no
// próximo uso. Liberação total determinística: disposeLabelTextureCache() percorre
// o REGISTRO inteiro (inclusive evictadas do LRU) — chamar SOMENTE sem objetos de
// cena vivos. Textura é imutável após o desenho e cada sign cria SEU material
// (map por instância) — compartilhar a MESMA textura entre textos iguais é seguro.
// (Diagnóstico GPU: GC não libera VRAM; 1 contexto WebGL = 1 página Remotion = 1
// vídeo; o prune cobre o DENTRO do render, o fim da página cobre o resto.)
const labelTexRegistry = new Map<string, { tex: THREE.CanvasTexture; lastFrame: number }>();
const labelServeOrder = new Map<string, true>();
const LABEL_CACHE_CAP = 256;
let _labelFrameId = 0;

function labelCacheKey(label: string): string {
  // idêntica à derivação do texto DESENHADO (txt) lá embaixo — não "normalizar"
  // além disso: trim/casefolding extra fariam textos diferentes parecerem iguais
  return String(label ?? '').slice(0, 14).toUpperCase();
}

// v10.15: etiqueta GRAVADA no objeto (nome da história, data) — identidade visual única
// v10.23.1 FASE 1: exportada para uso direto pelos testes do cache
export function makeLabelTexture(label: string): THREE.CanvasTexture {
  const key = labelCacheKey(label);
  const reg = labelTexRegistry.get(key);
  if (reg) {
    // hit — servida OU evictada-ainda-viva: re-sela a geração e (re)assume o LRU
    labelServeOrder.delete(key);
    labelServeOrder.set(key, true);
    reg.lastFrame = _labelFrameId;
    return reg.tex;
  }
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 128;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#0f172a';
  ctx.fillRect(0, 0, 512, 128);
  ctx.strokeStyle = '#facc15';
  ctx.lineWidth = 6;
  ctx.strokeRect(8, 8, 496, 112);
  ctx.fillStyle = '#fde68a';
  ctx.font = 'bold 64px sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  const txt = label.slice(0, 14).toUpperCase();
  const size = ctx.measureText(txt).width > 440 ? 44 : 64;
  ctx.font = `bold ${size}px sans-serif`;
  ctx.fillText(txt, 256, 66);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  labelTexRegistry.set(key, { tex, lastFrame: _labelFrameId });
  labelServeOrder.set(key, true);
  if (labelServeOrder.size > LABEL_CACHE_CAP) {
    // EVICTION LRU: a chave sai APENAS da ordem de SERVIÇÃO — o REGISTRO mantém
    // {tex, lastFrame}, então o prune continua monitorando e a disporá quando
    // ociosa (>2 frames sem fetch). Nunca dispose aqui: pode estar em uso.
    const oldestKey = labelServeOrder.keys().next().value as string;
    labelServeOrder.delete(oldestKey);
  }
  return tex;
}

// v10.23.1 FASE 1 (revisão GPU): RECONCILIAÇÃO POR GERAÇÃO — a "contagem de
// referências" implícita do pipeline. Chamar 1× POR FRAME, ANTES dos builds de
// props (ThreeSceneCanvas é o único caller de produção). Percorre o REGISTRO
// COMPLETO (não só o LRU — evictadas continuam aqui) e faz dispose apenas de
// entradas não buscadas há > idleFrames frames; cada entrada dispensada sai do
// registro e do LRU -> dispose EXATAMENTE uma vez, sem órfãs e sem duplo-descarte.
export function pruneLabelTextureCache(idleFrames = 2): number {
  _labelFrameId++;
  let disposed = 0;
  for (const [key, entry] of labelTexRegistry) {
    if (_labelFrameId - entry.lastFrame > idleFrames) {
      entry.tex.dispose();
      labelTexRegistry.delete(key);
      labelServeOrder.delete(key);
      disposed++;
    }
  }
  return disposed;
}

// v10.23.1 FASE 1: liberação DETERMINÍSTICA de TODAS as rótulos (flush). Percorre
// o REGISTRO COMPLETO — inclusive texturas removidas do LRU — e limpa as duas
// estruturas. CONTRATO: chamar apenas quando NENHUM material/objeto de cena vivo
// referencia as texturas (fim do render / entre vídeos). Em produção NÃO há caller
// (o Remotion reusa o cache entre frames por design); existe para testes e
// liberação explícita.
export function disposeLabelTextureCache(): void {
  for (const entry of labelTexRegistry.values()) entry.tex.dispose();
  labelTexRegistry.clear();
  labelServeOrder.clear();
}

// v10.23.1 FASE 1: introspecção para testes (tamanhos reais das duas estruturas)
export function labelRegistryStats(): { registry: number; served: number; frameId: number } {
  return { registry: labelTexRegistry.size, served: labelServeOrder.size, frameId: _labelFrameId };
}

let cachedBillTex: THREE.CanvasTexture | null = null;
function getBillTexture(): THREE.CanvasTexture {
  if (cachedBillTex) return cachedBillTex;
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 128;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#22c55e';
  ctx.fillRect(0, 0, 256, 128);
  ctx.strokeStyle = '#14532d';
  ctx.lineWidth = 8;
  ctx.strokeRect(10, 10, 236, 108);
  ctx.fillStyle = '#bbf7d0';
  ctx.beginPath();
  ctx.ellipse(128, 64, 34, 24, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = '#14532d';
  ctx.font = 'bold 34px sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText('$', 128, 65);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  cachedBillTex = tex;
  return tex;
}

let cachedContractTex: THREE.CanvasTexture | null = null;
function getContractTexture(): THREE.CanvasTexture {
  if (cachedContractTex) return cachedContractTex;
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 320;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#fefcf5';
  ctx.fillRect(0, 0, 256, 320);
  ctx.strokeStyle = '#cbd5e1';
  ctx.lineWidth = 6;
  ctx.strokeRect(8, 8, 240, 304);
  ctx.fillStyle = '#1e293b';
  ctx.font = 'bold 26px serif';
  ctx.textAlign = 'center';
  ctx.fillText('CONTRATO', 128, 50);
  ctx.fillStyle = '#64748b';
  for (let y = 84; y <= 216; y += 22) {
    ctx.fillRect(30, y, y === 216 ? 130 : 196, 8);
  }
  // Selo de cera vermelho + assinatura
  ctx.fillStyle = '#dc2626';
  ctx.beginPath();
  ctx.arc(185, 258, 24, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#1e3a8a';
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(32, 265);
  ctx.bezierCurveTo(65, 242, 95, 282, 130, 255);
  ctx.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  cachedContractTex = tex;
  return tex;
}

function easeOutBack(t: number): number {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}

function makeTextCanvasTexture(
  title: string,
  subtitle: string | undefined,
  bgColor: string,
  accentColor: string,
  textColor = '#111827',
  isCalendar = false
): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 360;
  const ctx = c.getContext('2d')!;

  ctx.fillStyle = bgColor;
  ctx.fillRect(0, 0, c.width, c.height);

  // Borda estilizada
  ctx.strokeStyle = accentColor;
  ctx.lineWidth = 18;
  ctx.strokeRect(9, 9, c.width - 18, c.height - 18);

  if (isCalendar) {
    ctx.fillStyle = accentColor;
    ctx.fillRect(0, 0, c.width, 98);
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 54px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(subtitle || '★', c.width / 2, 52);

    ctx.fillStyle = textColor;
    ctx.font = 'bold 94px sans-serif';
    ctx.fillText(title, c.width / 2, 228);
  } else {
    ctx.fillStyle = textColor;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const fontSize = title.length >= 10 ? 54 : title.length > 6 ? 72 : 94;
    ctx.font = `900 ${fontSize}px sans-serif`;
    ctx.fillText(title, c.width / 2, subtitle ? 148 : 180, 444);

    if (subtitle) {
      ctx.fillStyle = accentColor;
      ctx.font = 'bold 40px sans-serif';
      ctx.fillText(subtitle, c.width / 2, 258);
    }
  }

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

// v10.19 item 2: monta as primitivas de um custom_3d com `parts` (1 mesh por parte,
// máx 12) — o objeto REAL da história (trem, canhão, emu, avião, moinho) desenhado
// por composição leve de box/cylinder/sphere/cone/torus. NUNCA caixa/cofre genérico.
export function buildCustomPartsMeshes(g: THREE.Group, parts: Custom3DPart[]): void {
  for (const part of parts) {
    if (!part || !Array.isArray(part.size) || !Array.isArray(part.pos)) continue;
    const sx = Number(part.size[0]) || 0.1;
    const sy = Number(part.size[1]) || 0.1;
    const sz = Number(part.size[2]) || 0.1;
    let geo: THREE.BufferGeometry;
    switch (part.shape) {
      case 'cylinder':
        // size = [raioTopo, raioBase, altura]
        geo = new THREE.CylinderGeometry(Math.max(0.012, sx), Math.max(0.012, sy), Math.max(0.03, sz), 12);
        break;
      case 'sphere':
        geo = new THREE.SphereGeometry(Math.max(0.012, sx), 10, 8);
        geo.scale(1, Math.max(0.08, sy), Math.max(0.08, sz));
        break;
      case 'cone':
        geo = new THREE.ConeGeometry(Math.max(0.012, sx), Math.max(0.03, sy), 10);
        break;
      case 'torus':
        geo = new THREE.TorusGeometry(Math.max(0.03, sx), Math.max(0.012, sy), 6, 14);
        break;
      default:
        geo = new THREE.BoxGeometry(Math.max(0.012, sx), Math.max(0.012, sy), Math.max(0.012, sz));
    }
    const mat = new THREE.MeshStandardMaterial({
      color: part.color || '#6b7280',
      roughness: part.metal ? 0.32 : 0.62,
      metalness: part.metal ? 0.72 : 0.06,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.set(
      Math.max(-3, Math.min(3, Number(part.pos[0]) || 0)),
      Math.max(0, Math.min(4, Number(part.pos[1]) || 0)),
      Math.max(-3, Math.min(3, Number(part.pos[2]) || 0))
    );
    if (part.rot) {
      mesh.rotation.set(
        Math.max(-3.3, Math.min(3.3, Number(part.rot[0]) || 0)),
        Math.max(-3.3, Math.min(3.3, Number(part.rot[1]) || 0)),
        Math.max(-3.3, Math.min(3.3, Number(part.rot[2]) || 0))
      );
    }
    mesh.castShadow = true;
    g.add(mesh);
  }
}

// v10.22 item 1: ARQUÉTIPOS COMPOSTOS PARAMÉTRICOS — geradores bem proporcionados
// (cor/escala parametrizáveis) que substituem primitivas soltas mal-formadas do LLM.
export const ARCHETYPE_SHAPES = new Set(['liquid_wave', 'giant_barrel', 'collapsible_building', 'quadruped_animal', 'wheeled_carriage', 'wood_bridge', 'medieval_tower', 'campfire', 'anvil_forge', 'heavy_gate', 'training_arrow', 'training_target', 'creature_beast']);

// ---------- v10.23 (2): SILHUETAS COMPOSTAS ----------
// Shapes do LLM que antes caíam no fallback (placa/pilar cinza) ganham anatomia
// própria e reconhecível: navio com proa pontiaguda/cabine/chaminé, tesoura com
// lâminas cruzadas em X, canhão com cano articulado em elevação.
function buildShipBoat(g: THREE.Group, spec: ScenePropSpec): void {
  const hullCol = spec.color || '#6b4a2f';
  const hullMat = new THREE.MeshStandardMaterial({ color: hullCol, roughness: 0.7 });
  const whiteMat = new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.55 });
  const darkMat = new THREE.MeshStandardMaterial({ color: '#2f333b', roughness: 0.5, metalness: 0.4 });
  // casco alongado + PROA PONTIAGUDA (cone deitado apontando +x, rotação ASSADA
  // na geometria para evitar ambiguidade de ordem de Euler)
  const hull = new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.42, 0.72), hullMat);
  hull.position.y = 0.34;
  hull.castShadow = true;
  const bowGeo = new THREE.ConeGeometry(0.34, 0.85, 4);
  bowGeo.rotateY(Math.PI / 4); // seção em losango
  bowGeo.rotateZ(-Math.PI / 2); // eixo do cone -> +x (proa para frente)
  bowGeo.scale(1, 1, 0.62); // achata a seção
  const bow = new THREE.Mesh(bowGeo, hullMat);
  bow.position.set(1.28, 0.38, 0);
  bow.castShadow = true;
  const keel = new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.16, 0.5), hullMat);
  keel.position.y = 0.08;
  // cabine BRANCA com janelas acesas + chaminé
  const cabin = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.48, 0.56), whiteMat);
  cabin.position.set(-0.45, 0.76, 0);
  cabin.castShadow = true;
  const winMat = new THREE.MeshStandardMaterial({ color: '#fde68a', emissive: '#fbbf24', emissiveIntensity: 0.5, roughness: 0.3 });
  for (const wx of [-0.62, -0.45, -0.28]) {
    const win = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.13, 0.02), winMat);
    win.position.set(wx, 0.82, 0.29);
    g.add(win);
  }
  const funnel = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.15, 0.5, 10), new THREE.MeshStandardMaterial({ color: '#b3413a', roughness: 0.6 }));
  funnel.position.set(0.18, 1.0, 0);
  const funnelCap = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.06, 10), darkMat);
  funnelCap.position.set(0.18, 1.27, 0);
  // mastro com verga
  const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.045, 1.4, 6), hullMat);
  mast.position.set(0.62, 1.08, 0);
  const yard = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.06, 0.95), hullMat);
  yard.position.set(0.62, 1.62, 0);
  g.add(hull, bow, keel, cabin, funnel, funnelCap, mast, yard);
}

function buildGiantScissors(g: THREE.Group, spec: ScenePropSpec): void {
  const steelMat = new THREE.MeshStandardMaterial({ color: spec.color || '#d7e2ee', roughness: 0.28, metalness: 0.85 });
  const darkMat = new THREE.MeshStandardMaterial({ color: '#2f333b', roughness: 0.45, metalness: 0.55 });
  const gripMat = new THREE.MeshStandardMaterial({ color: '#b91c1c', roughness: 0.55 });
  // LÂMINAS CRUZADAS EM X (dicas afiadas para cima, pivot no cruzamento).
  // Geometria alinhada ao pivot (0, 0.72): dir_s = (s·sin 0.42, cos 0.42)
  const pivotY = 0.72;
  const sinA = Math.sin(0.42), cosA = Math.cos(0.42);
  for (const s of [1, -1]) {
    const dirX = s * sinA, dirY = cosA;
    const blade = new THREE.Mesh(new THREE.BoxGeometry(0.11, 1.2, 0.035), steelMat);
    blade.rotation.z = -s * 0.42;
    blade.position.set(dirX * 0.28, pivotY + dirY * 0.28, 0);
    blade.castShadow = true;
    g.add(blade);
    const tip = new THREE.Mesh(new THREE.ConeGeometry(0.055, 0.32, 6), steelMat);
    tip.rotation.z = -s * 0.42;
    tip.position.set(dirX * 1.04, pivotY + dirY * 1.04, 0);
    g.add(tip);
    // cabos/argolas colineares NO LADO OPOSTO ao fio (tesoura real)
    const grip = new THREE.Mesh(new THREE.BoxGeometry(0.09, 0.55, 0.045), gripMat);
    grip.rotation.z = -s * 0.42;
    grip.position.set(-dirX * 0.30, pivotY - dirY * 0.30, 0);
    g.add(grip);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.17, 0.05, 8, 18), gripMat);
    ring.position.set(-dirX * 0.68, pivotY - dirY * 0.68, 0);
    ring.rotation.z = -s * 0.42;
    g.add(ring);
  }
  const pivot = new THREE.Mesh(new THREE.SphereGeometry(0.09, 10, 8), darkMat);
  pivot.position.set(0, pivotY, 0);
  g.add(pivot);
}

function buildArticulatedCannon(g: THREE.Group, spec: ScenePropSpec): void {
  const steelMat = new THREE.MeshStandardMaterial({ color: spec.color || '#374151', roughness: 0.4, metalness: 0.75 });
  const darkMat = new THREE.MeshStandardMaterial({ color: '#2f333b', roughness: 0.5, metalness: 0.5 });
  const woodMat = new THREE.MeshStandardMaterial({ color: '#6b4a2f', roughness: 0.72 });
  // carreta com rodas (reaproveita a linguagem do wheeled_carriage)
  const carriage = new THREE.Mesh(new THREE.BoxGeometry(0.72, 0.14, 0.52), woodMat);
  carriage.position.y = 0.44;
  carriage.castShadow = true;
  g.add(carriage);
  for (const wz of [0.28, -0.28]) {
    const wheel = new THREE.Mesh(new THREE.TorusGeometry(0.28, 0.075, 8, 16), darkMat);
    wheel.position.set(0.05, 0.3, wz);
    wheel.rotation.y = Math.PI / 2;
    g.add(wheel);
  }
  // CANO ARTICULADO: culatra curta + junta esférica + tubo longo em elevação ~19°
  // (rotation.z NEGATIVO: +y vira +x·sin|θ| — cano aponta PARA FRENTE/cima)
  const breech = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.19, 0.48, 12), steelMat);
  breech.rotation.z = -1.25;
  breech.position.set(-0.18, 0.86, 0);
  const joint = new THREE.Mesh(new THREE.SphereGeometry(0.17, 12, 10), darkMat);
  joint.position.set(0.03, 1.0, 0);
  const tube = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.13, 1.05, 12), steelMat);
  tube.rotation.z = -1.25;
  tube.position.set(0.6, 1.14, 0);
  tube.castShadow = true;
  const muzzle = new THREE.Mesh(new THREE.TorusGeometry(0.11, 0.035, 8, 16), darkMat);
  muzzle.rotation.y = Math.PI / 2;
  muzzle.position.set(1.1, 1.3, 0);
  g.add(breech, joint, tube, muzzle);
}

const SILHOUETTE_BUILDERS: Record<string, (g: THREE.Group, spec: ScenePropSpec) => void> = {};
for (const k of ['ship_boat', 'boat', 'sailboat', 'fishing_boat', 'vessel', 'ship', 'barco', 'navio']) SILHOUETTE_BUILDERS[k] = buildShipBoat;
for (const k of ['scissors', 'tesoura', 'shears', 'giant_scissors']) SILHOUETTE_BUILDERS[k] = buildGiantScissors;
for (const k of ['cannon', 'canhao', 'canhão', 'artillery']) SILHOUETTE_BUILDERS[k] = buildArticulatedCannon;

function buildLiquidWaveFlow(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  // FLUXO: o líquido SAI da abertura do tonel (rim y≈1.5) e cai até o chão.
  // A coluna nasce DENTRO da abertura (logo sobre a borda frontal do seam) e cai
  // em direção à câmera. O conteúdo azul visível dentro do seam é o "indicador"
  // de continuidade entre a abertura e a coluna.
  const trig = typeof spec.triggerSec === 'number' ? spec.triggerSec : 0;
  const dt = Math.max(0, shotTimeSec - trig);
  const liquidTop = spec.color || '#38bdf8';
  const deep = new THREE.Color(liquidTop).multiplyScalar(0.58).getStyle();
  const body = new THREE.MeshStandardMaterial({ color: liquidTop, roughness: 0.16, metalness: 0.08, emissive: liquidTop, emissiveIntensity: 0.26 });
  const rippleMat = new THREE.MeshStandardMaterial({ color: liquidTop, roughness: 0.22, metalness: 0.08, transparent: true, opacity: 0.34 });
  const foamMat = new THREE.MeshStandardMaterial({ color: '#e0f2fe', roughness: 0.5, transparent: true, opacity: 0.55 });

  const rimX = 0.0;          // alinhado ao seam (aberto ao centro)
  const rimY = 1.50;         // top do fluxo ≈ altura da abertura
  const rimZ = 0.84;         // flexível: largada na borda frontal do seam

  // a coluna encolhe quando o conteúdo acabou — o barril esvaziamento visual
  // o fluxo continua visível por todo o shot — continuidade da abertura ao impacto

  const H = 1.46;
  const streamGeo = new THREE.CylinderGeometry(0.098, 0.078, H, 18, 30);
  const posAttr = streamGeo.attributes.position as THREE.BufferAttribute;
  for (let i = 0; i < posAttr.count; i++) {
    const y = posAttr.getY(i);
    const t = (y + H / 2) / H;                       // 0 (base) → 1 (topo)
    // curva: a coluna nasce DENTRO da abertura (t≈1, z≈0.50) e arrasta a
    // água sobre a borda frontal do seam — a coluna cai DE FORA do tonel, livre
    const droop = -0.10 + 0.52 * Math.pow(1 - t, 0.62);
    const swerve = Math.sin(shotTimeSec * 2.2 + t * 3.0) * 0.13 * (1 - t);   // S-curva: sway cresce na base
    const wing = Math.sin(shotTimeSec * 3.4 + t * 5.2) * 0.045 * (1 - t);
    const wobbleX = Math.sin(t * 4.6 + shotTimeSec * 8.2) * 0.032 * (1 - t)
                  + Math.sin(t * 2.1 + shotTimeSec * 3.1) * 0.070 * t
                  + swerve + wing;
    const wobbleZ = Math.cos(t * 5.6 + shotTimeSec * 7.3) * 0.032 * (1 - t)
                  + Math.sin(t * 3.2 + shotTimeSec * 4.2) * 0.025 * t;
    const thickness = (0.88 + 0.46 * t) * (1.0 + 0.19 * Math.sin(t * 8.5 + shotTimeSec * 6.8))
                    * (1.0 + 0.14 * Math.sin(t * 2.6 + shotTimeSec * 2.4));   // estrias irregulares
    const origX = posAttr.getX(i);
    const origZ = posAttr.getZ(i);
    const origR = Math.sqrt(origX * origX + origZ * origZ);
    const theta = Math.atan2(origZ, origX);
    posAttr.setX(i, Math.cos(theta) * origR * thickness + wobbleX);
    posAttr.setZ(i, Math.sin(theta) * origR * thickness + droop + wobbleZ);
  }
  streamGeo.computeVertexNormals();
  const stream = new THREE.Mesh(streamGeo, body);
  stream.position.set(rimX, rimY - H / 2, rimZ);      // topo ≈ rim y=1.50
  stream.position.x += Math.sin(shotTimeSec * 7.4) * 0.018;
  const flowPulse = 0.92 + Math.sin(shotTimeSec * 11.0) * 0.12;
  stream.scale.set(flowPulse, 1, flowPulse);
  stream.rotation.z = Math.sin(shotTimeSec * 6.6) * 0.045;
  g.add(stream);

  // lip de líquido na borda frontal da abertura — conecta visualmente a coluna à abertura
  const lip = new THREE.Mesh(new THREE.SphereGeometry(0.115, 14, 10), body);
  lip.position.set(rimX + Math.sin(shotTimeSec * 5.3) * 0.04, rimY - 0.012, rimZ - 0.04);
  lip.scale.set(1.45, 0.40, 0.58);
  g.add(lip);

  // rivulets — dois fios finos aclopados ao fluxo principal (conectados por origem)
  for (let i = 0; i < 2; i++) {
    const rivGeo = new THREE.CylinderGeometry(0.046, 0.028, H * 0.86, 10, 18);
    const rivPos = rivGeo.attributes.position as THREE.BufferAttribute;
    const H2 = H * 0.86;
    for (let j = 0; j < rivPos.count; j++) {
      const y = rivPos.getY(j);
      const t = (y + H2 / 2) / H2;
      const droop = 0.40 * Math.pow(1 - t, 0.62);
      const swerve = Math.sin(shotTimeSec * 2.2 + t * 3.0) * 0.11 * (1 - t);
      const wobble = Math.sin(t * 5.2 + shotTimeSec * 7.0 + i * 1.7) * 0.036 * (1 - t)
                  + Math.sin(t * 2.4 + shotTimeSec * 2.9 + i * 2.1) * 0.060 * t
                  + swerve;
      const thickness = (0.78 + 0.36 * t) * (1.0 + 0.19 * Math.sin(t * 8.0 + shotTimeSec * 7.4 + i * 1.9));
      const origX = rivPos.getX(j);
      const origZ = rivPos.getZ(j);
      const origR = Math.sqrt(origX * origX + origZ * origZ);
      const theta = Math.atan2(origZ, origX);
      rivPos.setX(j, Math.cos(theta) * origR * thickness + wobble);
      rivPos.setZ(j, Math.sin(theta) * origR * thickness + droop + Math.cos(t * 4.6 + shotTimeSec * 6.3 + i * 1.9) * 0.028 * (1 - t));
    }
    rivGeo.computeVertexNormals();
    const riv = new THREE.Mesh(rivGeo, body);
    riv.position.set(rimX + (i === 0 ? -0.13 : 0.13), rimY - H2 / 2 + 0.02, rimZ + 0.03);
    riv.scale.set(0.85, 1, 0.85);
    g.add(riv);
  }

  // goteiras ao longo do fluxo — caem da abertura para o chão
  for (let i = 0; i < 6; i++) {
    const cycle = (shotTimeSec * 2.1 + i * 0.169) % 1.0;
    const drop = new THREE.Mesh(new THREE.SphereGeometry(0.055, 8, 8), body);
    const yDrop = rimY - 0.06 - cycle * 1.40;
    const zDrop = rimZ + 0.06 + Math.pow(cycle, 0.55) * 0.42;
    drop.position.set(
      rimX + Math.sin(i * 1.9 + shotTimeSec * 7.0) * 0.11,
      yDrop,
      zDrop
    );
    const ds = 1.0 - cycle * 0.30;
    drop.scale.set(ds, ds * 1.28, ds);
    g.add(drop);
  }

  // Splash — cone irregular na base da coluna (onde pousa no chão)
  const landing = new THREE.Mesh(new THREE.ConeGeometry(0.15, 0.14, 14), body);
  landing.rotation.x = Math.PI + Math.sin(shotTimeSec * 9.0) * 0.06;
  landing.position.set(rimX + Math.sin(shotTimeSec * 2.2) * 0.13, 0.075, rimZ + 0.42);
  landing.scale.setScalar(1.0);
  g.add(landing);

  // (5) CONTINUIDADE — os espirros não param: a coluna oscila, as goteiras seguem
  // alternando, e o pulso de fluxo varia em ritmo rápido (o fluxo não se interrompe).

  // Ripples de espuma na zona de contato — mostram o impacto da coluna no chão
  for (let k = 0; k < 2; k++) {
    const rippleT = (shotTimeSec * 1.4 + k * 0.40) % 1.0;
    const ripple = new THREE.Mesh(new THREE.TorusGeometry(0.09 + rippleT * 0.26, 0.011, 6, 20), foamMat);
    ripple.rotation.x = Math.PI / 2;
    ripple.position.set(rimX + Math.sin(shotTimeSec * 2.2) * 0.13, 0.030, rimZ + 0.38 + rippleT * 0.12);
    ripple.scale.set(1.4, 1.0, 1);
    g.add(ripple);
  }

  // (6) SUPERFÍCIE — poça irregular (sem circulo perfeito)
  const surfaceT = Math.max(0, dt - 0.9);   // poça nasce logo que a coluna começa a cair
  if (surfaceT > 0) {
    const spreadP = Math.min(1, surfaceT / 4.4);
    const puddleZ = 1.28 + spreadP * 0.26;
    const puddleX = 0.10 + Math.sin(shotTimeSec * 2.2) * 0.02;   // poça fica estagnada no chão
    const puddleR = Math.min(1.16, 0.26 + surfaceT * 0.27);
    // helper — poça irregular com borda ruidosa (determinístico)
    const irregularDisc = (radius: number, seed: number): THREE.CircleGeometry => {
      const geo = new THREE.CircleGeometry(radius, 46);
      const pp = geo.attributes.position as THREE.BufferAttribute;
      for (let i = 0; i < pp.count; i++) {
        const px = pp.getX(i);
        const py = pp.getY(i);
        const origR = Math.sqrt(px * px + py * py);
        if (origR < 0.01) continue;
        const ang = Math.atan2(py, px);
        const noise = Math.sin(ang * 3.3 + seed) * 0.20 + Math.sin(ang * 5.7 + seed * 1.7) * 0.13 + Math.sin(ang * 8.9 + seed * 2.3) * 0.08;
        const amp = 0.16 + spreadP * 0.24;
        const s = 1 + noise * amp;
        pp.setX(i, px * s);
        pp.setY(i, py * s);
      }
      geo.computeVertexNormals();
      return geo;
    };

    // poça principal — várias camadas (borda profunda + corpo + brilho molhado)
    const deepDisc = new THREE.Mesh(irregularDisc(puddleR * 1.06, 2.3), new THREE.MeshStandardMaterial({ color: deep, roughness: 0.2, metalness: 0.06, transparent: true, opacity: 0.88 }));
    deepDisc.rotation.x = -Math.PI / 2;
    deepDisc.scale.set(1.28, 1.06 + spreadP * 0.28, 1);
    deepDisc.position.set(puddleX, 0.020, puddleZ);
    g.add(deepDisc);

    const puddle = new THREE.Mesh(irregularDisc(puddleR, 1.2), body);
    puddle.rotation.x = -Math.PI / 2;
    puddle.scale.set(1.22, 0.98 + spreadP * 0.26, 1);
    puddle.position.set(puddleX, 0.028, puddleZ);
    g.add(puddle);

    // brilho central — líquido "molhado"
    const shine = new THREE.Mesh(irregularDisc(puddleR * 0.62, 4.1), new THREE.MeshStandardMaterial({ color: '#dbeafe', roughness: 0.08, metalness: 0.0, transparent: true, opacity: 0.5 }));
    shine.rotation.x = -Math.PI / 2;
    shine.scale.set(1.15, 1.15, 1);
    shine.position.set(puddleX, 0.036, puddleZ);
    g.add(shine);

    // (7) ESPALHAMENTO — poças secundárias (gotas estaladas) + anéis de propagação
    if (spreadP > 0.22) {
      const secGeo = irregularDisc(0.30, 5.7);
      const sec = new THREE.Mesh(secGeo, body);
      sec.rotation.x = -Math.PI / 2;
      sec.scale.set(spreadP + 0.25, spreadP + 0.25, 1);
      sec.position.set(puddleX + 1.10 * spreadP, 0.022, puddleZ + 0.34 * spreadP);
      g.add(sec);
      const sec2Geo = irregularDisc(0.22, 8.4);
      const sec2 = new THREE.Mesh(sec2Geo, body);
      sec2.rotation.x = -Math.PI / 2;
      sec2.scale.set(spreadP + 0.18, spreadP + 0.18, 1);
      sec2.position.set(puddleX - 0.92 * spreadP, 0.020, puddleZ + 0.18 * spreadP);
      g.add(sec2);
    }
    for (let k = 0; k < 2; k++) {
      const rippleT = (shotTimeSec * 0.85 + k * 0.42) % 1.0;
      const ripple = new THREE.Mesh(new THREE.TorusGeometry(puddleR * (1.10 + k * 0.13 + rippleT * 0.16), 0.016, 6, 38), rippleMat);
      ripple.rotation.x = Math.PI / 2;
      ripple.position.set(puddleX, 0.045 + k * 0.006, puddleZ);
      ripple.scale.set(1.22, 0.98 + spreadP * 0.26, 1);
      g.add(ripple);
    }
  }
}

function buildLiquidWave(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  if (spec.animate === 'flow') {
    buildLiquidWaveFlow(g, spec, shotTimeSec);
    return;
  }
  // Onda gigante que AVANÇA em direção à câmera durante o shot (tsunami/cerveja/lava)
  const waveCol = spec.color || '#1E90FF';
  const geo = new THREE.PlaneGeometry(4.6, 10.5, 26, 34);
  const posAttr = geo.attributes.position as THREE.BufferAttribute;
  const trig = typeof spec.triggerSec === 'number' ? spec.triggerSec : 0;
  const dt = Math.max(0, shotTimeSec - trig);
  const prog = Math.min(1, dt / 2.8);
  const t = shotTimeSec * 1.0;
  for (let i = 0; i < posAttr.count; i++) {
    const x = posAttr.getX(i);
    const y = posAttr.getY(i); // vira -z após a rotação
    const h =
      0.62 +
      0.3 * Math.sin(x * 1.25 + t * 3.6) * Math.cos(y * 0.85 - t * 2.3) +
      0.13 * Math.sin(x * 3.1 + y * 2.0 + t * 5.2);
    posAttr.setZ(i, h);
  }
  posAttr.needsUpdate = true;
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(
    geo,
    new THREE.MeshStandardMaterial({ color: waveCol, roughness: 0.22, metalness: 0.12, emissive: waveCol, emissiveIntensity: 0.14 })
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(0, 0.18, -8.6 + 7.8 * prog);
  mesh.receiveShadow = true;
  g.add(mesh);
}

function buildGiantBarrel(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  // Tonel de madeira — altura 2.7m * scale. animate='rupture': o CORPO do tonel
  // rachar (rachadura irregular na altura do seam + fragmentos soltando) e a
  // tampa UPPER part inclinar para fora. A abertura é uma RACHADURA IRREGULAR
  // (teeth dentados + interior escuro + conteúdo azul), tudo conectado ao corpo.
  const wood = spec.color || '#8a6a48';
  const woodMat = new THREE.MeshStandardMaterial({ color: wood, roughness: 0.72 });
  const darkMat = new THREE.MeshStandardMaterial({ color: '#2f333b', roughness: 0.4, metalness: 0.7 });
  const ruptureMode = spec.animate === 'rupture';
  const ruptureAt = ruptureMode ? (spec.ruptureSec ?? 0) : 0;
  const cracking = ruptureMode && shotTimeSec >= ruptureAt;
  const dt = Math.max(0, shotTimeSec - ruptureAt);
  const opening = ruptureMode && dt >= 0.55;
  const crackProgress = ruptureMode && !opening && cracking ? Math.min(1, dt / 0.55) : 0;
  // tremor da ruptura (encurta de faz 1→0)
  const wobble = crackProgress > 0 && crackProgress < 1 ? Math.sin(dt * 28) * 0.07 * (1 - crackProgress) : 0;

  const rimY = 1.52;                  // altura do rim (seam)
  const lowerH = 1.52;

  // --- Corpo inferior (stays intact; the barrel breaks AT the seam) ---
  const lowerBody = new THREE.Mesh(new THREE.CylinderGeometry(0.82, 0.74, lowerH, 20), woodMat);
  lowerBody.position.y = 0.76;
  lowerBody.castShadow = true;
  g.add(lowerBody);

  // --- Cracks verticais no corpo — a madeira ceding (crescentes durante a rachadura) ---
  if (cracking) {
    const crackMat = new THREE.MeshStandardMaterial({ color: '#2b1809', roughness: 0.95 });
    const crackGroup = new THREE.Group();
    const crackHeights = [0.42, 0.70, 0.36, 0.60, 0.50];
    for (let k = 0; k < 5; k++) {
      const ang = 0.50 + k * 0.52 + Math.sin(k * 2.1) * 0.28;   // arco frontal-direita
      const hgt = crackHeights[k] * (cracking ? Math.min(1, 0.45 + crackProgress * 0.6) : 1);
      const width = 0.030 + (k % 2) * 0.018;
      const crack = new THREE.Mesh(new THREE.BoxGeometry(width, hgt, 0.04), crackMat);
      const r = 0.805;
      crack.position.set(Math.cos(ang) * r, rimY - 0.10 - hgt / 2, Math.sin(ang) * r);
      crack.rotation.y = Math.PI / 2 - ang;
      crack.rotation.x += Math.sin(k * 1.7) * 0.10;
      crack.rotation.z += Math.cos(k * 2.3) * 0.10;
      crackGroup.add(crack);
    }
    g.add(crackGroup);
  }

  // --- Cintas fixas no corpo inferior — nunca flutuantes ---
  const hoopLower = new THREE.Mesh(new THREE.TorusGeometry(0.86, 0.045, 8, 24), darkMat);
  hoopLower.rotation.x = Math.PI / 2;
  hoopLower.position.y = 0.42;
  g.add(hoopLower);
  const hoopMidLower = new THREE.Mesh(new THREE.TorusGeometry(0.87, 0.045, 8, 24), darkMat);
  hoopMidLower.rotation.x = Math.PI / 2;
  hoopMidLower.position.y = 1.3;
  g.add(hoopMidLower);

  // --- Teeth / borda rasgada — jagged teeth ATTACHED to the lower rim ---
  if (cracking) {
    const toothMat = new THREE.MeshStandardMaterial({ color: '#241407', roughness: 0.9 });
    const teeth = 18;
    const vis = cracking ? Math.min(1, crackProgress * 1.4 + 0.12) : 0;
    for (let k = 0; k < teeth; k++) {
      const ang = (k / teeth) * Math.PI * 2 + Math.sin(k * 1.7) * 0.16;
      // teeth na FRONTE (facing camera) são curtos — deixam a abertura visível;
      // teeth na parte de trás são altos (bordo rasgado)
      const frontness = Math.sin(ang);   // +1 = frente
      const isFront = frontness > 0.3;
      const h = isFront ? 0.045 + (k % 3) * 0.02 : 0.12 + (k % 3) * 0.055;
      const tooth = new THREE.Mesh(new THREE.BoxGeometry(0.055, h, 0.15), toothMat);
      const r = 0.79;
      tooth.position.set(Math.cos(ang) * r, rimY + 0.02 + h * 0.20 * vis, Math.sin(ang) * r);
      tooth.rotation.y = Math.PI / 2 - ang;
      tooth.scale.set(1, 0.3 + 0.7 * vis, 1);
      g.add(tooth);
    }
    // rachadura escura — faixa fina, não um aro sólido
    const crackBand = new THREE.Mesh(
      new THREE.CylinderGeometry(0.84, 0.84, 0.05, 24, 1, true),
      new THREE.MeshStandardMaterial({ color: '#1a0e06', roughness: 0.95, side: THREE.DoubleSide })
    );
    crackBand.position.y = rimY - 0.02;
    crackBand.scale.set(1 + crackProgress * 0.04, 0.4 + 0.6 * Math.max(crackProgress, opening ? 1 : 0), 1 + crackProgress * 0.04);
    g.add(crackBand);
    // interior escuro — a cavidade visível ATRAVÉS do seam
    const interior = new THREE.Mesh(new THREE.CylinderGeometry(0.72, 0.72, 0.05, 22), new THREE.MeshStandardMaterial({ color: '#140d09', roughness: 0.97 }));
    interior.position.y = rimY - 0.055;
    g.add(interior);
  }

  // --- Fragmentos (shards) — soltam do seam durante cracking, caem para o chão depois ---
  if (cracking) {
    const N = 10;
    for (let k = 0; k < N; k++) {
      const ang = (k / N) * Math.PI * 2 + 0.35;
      const seed = k * 0.61;
      // tábua de madeira — dimensões/cores varia × k (parisson realista)
      const shardColors = ['#4a2c14', '#3a2a18', '#5b3a1e'];
      const plankGeo = [[0.09, 0.06, 0.36], [0.075, 0.05, 0.24], [0.06, 0.045, 0.16]][k % 3];
      const shardMat = new THREE.MeshStandardMaterial({ color: shardColors[k % 3], roughness: 0.9 });
      const shard = new THREE.Mesh(new THREE.BoxGeometry(plankGeo[0], plankGeo[1], plankGeo[2]), shardMat);
      if (!opening) {
        const vis = Math.min(1, crackProgress * 1.3);
        const r = 0.74 + crackProgress * 0.24;
        shard.position.set(Math.cos(ang) * r, rimY + crackProgress * 0.14 + Math.cos(seed) * 0.02, Math.sin(ang) * r);
        shard.lookAt(0, rimY, 0);
        shard.rotation.z = crackProgress * (1.3 + Math.sin(seed) * 0.5);
        shard.scale.setScalar(Math.max(0.05, vis));
      } else {
        const t = dt - 0.55;
        const fall = Math.min(1, t / 0.75);
        const landY = Math.max(0.12, 1.59 - t * 1.45);   // vem do topo do crack
        const r = 0.92 + Math.min(1.55, t * 0.75);
        shard.position.set(Math.cos(ang) * r, landY, Math.sin(ang) * r);
        shard.lookAt(0, landY, 0);
        shard.rotation.x += fall * 1.7;
        shard.scale.setScalar(1.0);
      }
      g.add(shard);
    }
  }

  // --- Conteúdo visível dentro da abertura — líquido enchenche até o rim ---
  if (opening) {
    const liquidCol = spec.color || '#38bdf8';
    const dome = new THREE.Mesh(
      new THREE.CylinderGeometry(0.72, 0.72, 0.16, 26),
      new THREE.MeshStandardMaterial({ color: liquidCol, roughness: 0.12, metalness: 0.05, emissive: liquidCol, emissiveIntensity: 0.50 })
    );
    dome.position.y = rimY - 0.03;   // topo ≈ rimY + 0.05
    g.add(dome);
    // meniscus na borda frontal da abertura — líquido "over the rim", conecta
    // conteúdo → stream (első ponto do flow coincide com a abertura)
    const meniscus = new THREE.Mesh(
      new THREE.CylinderGeometry(0.72, 0.72, 0.14, 22, 1, true, -0.85, 1.70),
      new THREE.MeshStandardMaterial({ color: liquidCol, roughness: 0.16, metalness: 0.05, emissive: liquidCol, emissiveIntensity: 0.50, side: THREE.DoubleSide })
    );
    meniscus.position.y = rimY - 0.02;
    g.add(meniscus);
  }

  // --- Corpo superior — virou após ruptura ---
  const upperGroup = new THREE.Group();
  const upperBody = new THREE.Mesh(new THREE.CylinderGeometry(0.74, 0.80, 1.0, 20), woodMat);
  upperBody.position.y = 0.5;
  upperBody.castShadow = true;
  upperGroup.add(upperBody);
  const upperCap = new THREE.Mesh(new THREE.CylinderGeometry(0.72, 0.72, 0.07, 20), new THREE.MeshStandardMaterial({ color: '#5b3d23', roughness: 0.8 }));
  upperCap.position.y = 1.02;
  upperGroup.add(upperCap);
  const bung = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.08, 10), darkMat);
  bung.position.set(0.28, 1.06, 0.12);
  upperGroup.add(bung);
  const hoopTop = new THREE.Mesh(new THREE.TorusGeometry(0.78, 0.045, 8, 24), darkMat);
  hoopTop.rotation.x = Math.PI / 2;
  hoopTop.position.y = 0.42;
  upperGroup.add(hoopTop);                  // cintura DO TOPO — segue a ruptura
  upperGroup.position.y = rimY;
  if (cracking) {
    const openT = opening ? 1 : crackProgress;
    const ease = 1 - Math.pow(1 - openT, 2);
    // tampa recua/abre — revela o interior; a ruptura continua centrada no seam
    upperGroup.rotation.z = -ease * 0.08;
    upperGroup.rotation.x = -ease * 0.22;
    upperGroup.position.x = ease * 0.14;
    upperGroup.position.y = rimY - ease * 0.06;
    upperGroup.rotation.y = ease * -0.06;
    // serrilhado no pé da tampa — borda rasgada da parte superior
    if (opening) {
      const upperTooth = new THREE.MeshStandardMaterial({ color: '#241407', roughness: 0.9 });
      const teeth = 10;
      for (let k = 0; k < teeth; k++) {
        const ang = (k / teeth) * Math.PI * 2 + Math.sin(k * 2.3) * 0.22;
        const frontness = Math.sin(ang);
        const isFront = frontness > 0.3;
        const h = isFront ? 0.05 + (k % 3) * 0.02 : 0.08 + (k % 3) * 0.035;
        const tooth = new THREE.Mesh(new THREE.BoxGeometry(0.055, h, 0.12), upperTooth);
        const r = 0.74;
        tooth.position.set(Math.cos(ang) * r, -0.04, Math.sin(ang) * r);
        tooth.rotation.y = Math.PI / 2 - ang;
        tooth.rotation.z = 0.15;
        upperGroup.add(tooth);
      }
    }
  }
  g.add(upperGroup);

  if (wobble !== 0) {
    g.rotation.z = wobble;
    g.rotation.x = wobble * 0.6;
  }
}

function buildCollapsibleBuilding(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  // Prédio empilhado em blocos: DESABA de forma determinística (sincronizado com a onda)
  const wall = spec.color || '#c9a87c';
  const wallMat = new THREE.MeshStandardMaterial({ color: wall, roughness: 0.75 });
  const roofMat = new THREE.MeshStandardMaterial({ color: '#8a4a3a', roughness: 0.7 });
  const trig = typeof spec.triggerSec === 'number' ? spec.triggerSec : 0;
  const dt = Math.max(0, shotTimeSec - trig);
  const blocks: Array<[number, number, number, number]> = [
    // [w, h, d, yBase]
    [1.5, 0.62, 1.3, 0.31],
    [1.28, 0.55, 1.1, 0.9],
    [1.0, 0.5, 0.9, 1.43],
  ];
  blocks.forEach(([w, h, d, y0], i) => {
    const delay = 0.45 + i * 0.28;
    const fall = Math.max(0, dt - delay);
    const sink = Math.min(1.1, 2.6 * fall * fall);
    const tilt = Math.min(0.55, fall * 0.8) * (i % 2 === 0 ? 1 : -1);
    const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), wallMat);
    b.position.set(0, Math.max(h * 0.28, y0 - sink), 0);
    b.rotation.z = tilt;
    b.castShadow = true;
    g.add(b);
  });
  const roofFall = Math.max(0, dt - (0.45 + 3 * 0.28));
  const roof = new THREE.Mesh(new THREE.ConeGeometry(0.8, 0.55, 4), roofMat);
  roof.position.set(Math.min(0.5, roofFall * 0.5), Math.max(0.25, 1.96 - Math.min(1.6, 2.8 * roofFall * roofFall)), 0);
  roof.rotation.z = Math.min(0.8, roofFall * 0.9);
  roof.rotation.y = Math.PI / 4;
  roof.castShadow = true;
  g.add(roof);
}

function buildQuadrupedAnimal(g: THREE.Group, spec: ScenePropSpec): void {
  // Anatomia estilizada parametrizada por cor (cavalo, gado, anta...) — proporção real
  const bodyCol = spec.color || '#7a5230';
  const dark = new THREE.Color(bodyCol).multiplyScalar(0.72).getStyle();
  const bodyMat = new THREE.MeshStandardMaterial({ color: bodyCol, roughness: 0.66 });
  const legMat = new THREE.MeshStandardMaterial({ color: dark, roughness: 0.68 });
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.62, 12, 9), bodyMat);
  body.scale.set(1.0, 0.52, 0.5);
  body.position.y = 0.86;
  body.castShadow = true;
  g.add(body);
  for (const [lx, lz] of [[0.3, 0.14], [0.3, -0.14], [-0.28, 0.14], [-0.28, -0.14]] as Array<[number, number]>) {
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.05, 0.58, 8), legMat);
    leg.position.set(lx, 0.29, lz);
    g.add(leg);
  }
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.115, 0.5, 8), bodyMat);
  neck.position.set(0.52, 1.12, 0);
  neck.rotation.z = -0.7;
  g.add(neck);
  const head = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.16, 0.15), bodyMat);
  head.position.set(0.76, 1.33, 0);
  g.add(head);
  const tail = new THREE.Mesh(new THREE.ConeGeometry(0.06, 0.36, 6), legMat);
  tail.position.set(-0.64, 1.02, 0);
  tail.rotation.z = 0.7;
  g.add(tail);
}

function buildWheeledCarriage(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  // Chassi com RODAS QUE GIRAM — serve para canhão, carroça, carrinho de mão, vagão
  const bodyCol = spec.color || '#8a6a48';
  const bodyMat = new THREE.MeshStandardMaterial({ color: bodyCol, roughness: 0.7 });
  const darkMat = new THREE.MeshStandardMaterial({ color: '#2f333b', roughness: 0.45, metalness: 0.55 });
  const chassis = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.16, 0.62), bodyMat);
  chassis.position.y = 0.5;
  chassis.castShadow = true;
  g.add(chassis);
  const load = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.38, 0.55), bodyMat);
  load.position.set(-0.06, 0.78, 0);
  load.rotation.z = 0.12;
  load.castShadow = true;
  g.add(load);
  for (const wz of [0.3, -0.3]) {
    const wheel = new THREE.Mesh(new THREE.TorusGeometry(0.3, 0.085, 8, 16), darkMat);
    wheel.position.set(0.38, 0.3, wz);
    wheel.rotation.y = Math.PI / 2;
    wheel.rotation.x = shotTimeSec * 2.4; // RODAS GIRANDO durante o shot
    g.add(wheel);
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.1, 10), darkMat);
    hub.position.set(0.38, 0.3, wz);
    hub.rotation.z = Math.PI / 2;
    g.add(hub);
  }
  for (const hz of [0.17, -0.17]) {
    const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.9, 8), bodyMat);
    handle.position.set(-0.72, 0.56, hz);
    handle.rotation.z = -0.2;
    g.add(handle);
  }
}

// ---------- EVENTO 2: PONTE DE MADEIRA DESABANDO ----------
// New additive archetype (does NOT touch existing builders or the barrel/liquid event).
// Deterministic per-frame choreography:
//   intact -> instability (mid-deck sags + supports lean) -> rupture (supports
//   break, planks/beams/rails/posts DETACH for real) -> fall (independent quadratic
//   fall per part, staggered) -> impact (splash cone + foam + ripple rings at each
//   impact point) -> consequence (wood floats on the surface, bobbing and drifting).
// The whole bridge NEVER moves as one object; every part moves independently.
function buildWoodBridge(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  const t = shotTimeSec;
  const ruptureSec = typeof spec.ruptureSec === 'number' ? spec.ruptureSec : 5.0;
  const instabilitySec = ruptureSec - 2.0;   // sag starts ~2.0s before the break
  const gFall = 4.6;                        // gravity (m/s^2) — deliberate slow collapse
  const waterY = 0.0;
  const deckY = 1.0;                         // plank-center height of the deck

  const plankTones = ['#8a6a48', '#7a5c3c', '#96714e', '#84613f'];
  const plankMats = plankTones.map((c) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.74 }));
  const beamMat = new THREE.MeshStandardMaterial({ color: '#5e3f24', roughness: 0.72 });
  const columnMat = new THREE.MeshStandardMaterial({ color: '#6b4a2f', roughness: 0.8 });
  const railMat = new THREE.MeshStandardMaterial({ color: '#5b3d23', roughness: 0.72 });
  const postMat = new THREE.MeshStandardMaterial({ color: '#7a5a38', roughness: 0.72 });
  const splashMat = new THREE.MeshStandardMaterial({ color: '#38bdf8', roughness: 0.18, emissive: '#38bdf8', emissiveIntensity: 0.22, transparent: true, opacity: 0.9 });
  const foamMat = new THREE.MeshStandardMaterial({ color: '#e0f2fe', roughness: 0.45, transparent: true, opacity: 0.6 });
  const rippleMat = new THREE.MeshStandardMaterial({ color: '#7dd3fc', roughness: 0.3, transparent: true, opacity: 0.42 });

  // helper: impact splash (cone + foam puff + expanding ripple rings + droplets)
  const emitImpact = (x: number, z: number, tImpact: number, radiusMult: number, splashSeed: number): void => {
    const ds = t - tImpact;
    if (ds < 0 || ds > 2.4) return;
    // ripple rings — active for ~2.3s, expanding
    for (let k = 0; k < 3; k++) {
      const ringT = (ds - 0.16 * k) / 0.9;
      if (ringT < 0 || ringT > 1) continue;
      const r = (0.13 + ringT * 0.46) * radiusMult;
      const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.014 * radiusMult, 6, 26), rippleMat.clone());
      (ring.material as THREE.MeshStandardMaterial).opacity = Math.max(0, 0.42 * (1 - ringT));
      ring.rotation.x = Math.PI / 2;
      ring.position.set(x, waterY + 0.012 + k * 0.004, z);
      ring.scale.set(1.28, 1.0, 1);
      g.add(ring);
    }
    // short-lived splash cone + foam puff + droplets
    if (ds <= 1.05) {
      const fade = Math.max(0, 1 - ds / 1.0);
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.15 * radiusMult, 0.20 * radiusMult, 12), splashMat.clone());
      (cone.material as THREE.MeshStandardMaterial).opacity = fade * 0.9;
      cone.rotation.x = Math.PI + Math.sin(t * 9.0 + splashSeed) * 0.08;
      cone.position.set(x, waterY + 0.055 + 0.10 * fade, z);
      cone.scale.set(1 + ds * 1.1, Math.max(0.15, 1 - ds * 0.75), 1 + ds * 1.1);
      g.add(cone);
      const foam = new THREE.Mesh(new THREE.SphereGeometry(0.10 * radiusMult, 10, 8), foamMat.clone());
      (foam.material as THREE.MeshStandardMaterial).opacity = fade * 0.62;
      foam.position.set(x, waterY + 0.028, z);
      foam.scale.set(1.2 + ds * 1.8, 0.42, 1.2 + ds * 1.8);
      g.add(foam);
      for (let d = 0; d < 4; d++) {
        const dT = ds * 1.45 - 0.05 * d;
        if (dT < 0 || dT > 0.85) continue;
        const ang = splashSeed * 2.4 + d * 1.9 + Math.sin(splashSeed + d) * 0.9;
        const dr = 0.16 + d * 0.07;
        const droplet = new THREE.Mesh(new THREE.SphereGeometry(0.045 * radiusMult, 7, 6), splashMat.clone());
        (droplet.material as THREE.MeshStandardMaterial).opacity = Math.max(0, 0.92 - ds * 0.55);
        droplet.position.set(
          x + Math.cos(ang) * dr * Math.min(1, dT * 2.4),
          waterY + 0.05 + 0.42 * Math.sin(Math.PI * Math.min(1, dT)) * (1 - 0.42 * dT),
          z + Math.sin(ang) * dr * Math.min(1, dT * 2.4)
        );
        g.add(droplet);
      }
    }
  };

  // continuous water reaction: every floating part wakes a soft ripple (tied to the part)
  const emitWakeRipple = (x: number, z: number, accent: number): void => {
    const pulse = 0.5 + 0.5 * Math.sin(t * 1.7 + accent * 2.1);
    const rr = new THREE.Mesh(new THREE.TorusGeometry(0.36 + 0.26 * pulse, 0.012, 6, 24), rippleMat.clone());
    (rr.material as THREE.MeshStandardMaterial).opacity = 0.20 + 0.14 * pulse;
    rr.rotation.x = Math.PI / 2;
    rr.position.set(x, waterY + 0.008, z);
    rr.scale.set(1.4, 1.0, 1);
    g.add(rr);
  };

  // part wrapper: falls from y0 (sagged pose at startT) -> contactY, then floats
  const fallAndFloat = (
    x0: number, y0: number, z0: number,
    startT: number, contactY: number,
    accent: number, dir: number,
    bobAmp: number, tumble: number
  ): { y: number; rotX: number; rotZ: number; impactT: number; impacted: boolean } => {
    const dt = t - startT;
    if (dt <= 0) {
      return { y: y0, rotX: 0, rotZ: 0, impactT: 0, impacted: false };
    }
    const yFall = y0 - 0.5 * gFall * dt * dt;
    if (yFall > contactY) {
      const fallP = Math.min(1, dt / 0.51);
      return {
        y: yFall,
        rotX: fallP * tumble * dir,
        rotZ: fallP * 0.34 * (accent % 2 === 0 ? 1 : -1),
        impactT: 0,
        impacted: false,
      };
    }
    const impactT = startT + Math.sqrt((2 * (y0 - contactY)) / gFall);
    const ds = t - impactT;
    const bob = Math.sin(t * 2.2 + accent * 1.3) * bobAmp;
    const yFloat = contactY + bob;
    const rotX = Math.sin(t * 1.9 + accent * 1.1) * 0.065;
    const rotZ = Math.sin(t * 1.7 + accent * 0.9) * 0.085;
    // first 0.6s after impact, lerp from the tumbling pose to the floating pose
    const settle = Math.min(1, ds / 0.6);
    const fallP = 1;
    return {
      y: yFloat,
      rotX: (fallP * tumble * dir * (1 - settle)) + rotX * settle,
      rotZ: (fallP * 0.34 * (accent % 2 === 0 ? 1 : -1) * (1 - settle)) + rotZ * settle,
      impactT,
      impacted: true,
    };
  };

  // instability sag shared by every deck part — grows quadratically from the sag start
  const sagAt = (time: number, k: number): number => {
    const localS = Math.max(0, time - instabilitySec);
    return Math.min(0.40, 0.062 * localS * localS) * (1 - 0.10 * Math.abs(k));
  };

  // --- deck planks (9): independent instability + gradual fall + float ---
  for (let i = 0; i < 9; i++) {
    const x = -1.5 + i * 0.375;
    const isCritical = Math.abs(i - 4) <= 1;    // center planks release first
    const delay = 0.06 + Math.abs(i - 4) * 0.16;   // staggered separation
    const startT = isCritical ? ruptureSec - 0.35 : ruptureSec + delay;
    const contactY = 0.10;
    const seed = i * 1.7 + 0.4;
    const plank = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.09, 1.5), plankMats[i % plankMats.length]);
    plank.castShadow = true;
    plank.receiveShadow = true;

    if (t < instabilitySec) {
      plank.position.set(x, deckY, 0);
    } else if (t < startT) {
      // instability: mid-deck sags (quadratic, per-plank) — a REAL geometry
      // change, never whole-bridge motion
      const localS = t - instabilitySec;
      const sag = sagAt(t, Math.abs(i - 4));
      const slope = sag * 0.9 * (x < 0 ? -1 : 1) * Math.min(1, Math.abs(i - 4) * 0.5 + 0.5);
      plank.position.set(x, deckY - sag, 0);
      plank.rotation.z = slope + Math.sin(i * 2.1) * 0.04 * Math.min(1, localS * 0.7);
      plank.rotation.x = Math.sin(t * 9.0 + i * 1.3) * 0.035 * Math.min(1, localS * 0.5)
                         + localS * 0.014 * (i % 2 === 0 ? 1 : -1);
    } else {
      // fall from the sagged position — the collapse is continuous, not a pop
      const y0 = deckY - sagAt(startT, Math.abs(i - 4));
      const res = fallAndFloat(x, y0, 0, startT, contactY, i, (i % 2 === 0 ? 1 : -1), 0.072, 0.62);
      if (!res.impacted) {
        plank.position.set(x, res.y, 0);
        plank.rotation.x = res.rotX;
        plank.rotation.z = res.rotZ;
      } else {
        const drift = 0.09 + (i % 3) * 0.055;
        const zDrift = Math.min(0.85, Math.max(0, t - res.impactT) * drift);
        plank.position.set(x, res.y, zDrift);
        plank.rotation.x = res.rotX;
        plank.rotation.z = res.rotZ;
        emitImpact(x, zDrift, res.impactT, 1.0, seed);
        emitWakeRipple(x, zDrift, seed);
      }
    }
    g.add(plank);
  }

  // --- under-deck beams (2): progressive support loss then fall + splash + float ---
  for (const [beamZ, beamDelay] of [[0.55, 0.10], [-0.55, 0.30]] as Array<[number, number]>) {
    const y0 = 0.86;
    const contactY = 0.09;
    const startT = ruptureSec + beamDelay;
    const beam = new THREE.Mesh(new THREE.BoxGeometry(3.7, 0.15, 0.14), beamMat);
    beam.castShadow = true;
    if (t < instabilitySec) {
      beam.position.set(0, y0, beamZ);
    } else if (t < startT) {
      // beam sags progressively + shears at the ends — loss of support
      const localS = t - instabilitySec;
      const sag = Math.min(0.20, 0.05 * localS * localS);
      beam.position.set(0, y0 - sag, beamZ);
      beam.rotation.z = Math.sin(t * 6.4) * 0.014 * Math.min(1, localS * 0.6)
                        + localS * 0.010 * (beamZ > 0 ? 1 : -1);
    } else {
      const y0eff = y0 - Math.min(0.20, 0.05 * (startT - instabilitySec) * (startT - instabilitySec));
      const res = fallAndFloat(0, y0eff, beamZ, startT, contactY, 40 + Math.round(beamZ * 10), beamZ > 0 ? 1 : -1, 0.032, 0.38);
      if (!res.impacted) {
        beam.position.set(0, res.y, beamZ);
        beam.rotation.z = res.rotZ;
        beam.rotation.x = res.rotX;
      } else {
        const zDrift = Math.min(0.75, Math.max(0, t - res.impactT) * 0.11);
        beam.position.set(0, res.y, beamZ + zDrift);
        beam.rotation.x = res.rotX;
        beam.rotation.z = res.rotZ;
        emitImpact(0, beamZ + zDrift, res.impactT, 1.6, 47 + (beamZ > 0 ? 1 : -1));
        emitWakeRipple(0, beamZ + zDrift, 47 + (beamZ > 0 ? 1 : -1));
      }
    }
    g.add(beam);
  }

  // --- support columns (4): lean -> break progressively (tilt + sink into water) ---
  for (const [cx, cz, colDir] of [[1.15, 0.5, 1], [1.15, -0.5, 1], [-1.15, 0.5, -1], [-1.15, -0.5, -1]] as Array<[number, number, number]>) {
    const column = new THREE.Mesh(new THREE.BoxGeometry(0.24, 1.07, 0.24), columnMat);
    column.castShadow = true;
    if (t < instabilitySec) {
      column.position.set(cx, 0.255, cz);
    } else if (t < ruptureSec - 0.15) {
      // creak: lean inward toward the mid-deck + wobble (NOT movement of the whole bridge)
      const localS = t - instabilitySec;
      column.rotation.z = -0.050 * localS * colDir;
      column.rotation.z += Math.sin(t * 13.0 + cx) * 0.018 * Math.min(1, localS * 0.6);
      column.position.set(cx, 0.255, cz);
    } else {
      // break: columns shear out — tilt harder + sink into the water
      const dt = t - (ruptureSec - 0.15);
      column.rotation.z = colDir * Math.min(0.95, 0.35 + dt * 1.55);
      column.position.set(cx + colDir * Math.min(0.26, dt * 0.34), 0.255 - Math.min(0.42, 0.16 + dt * 0.38), cz);
    }
    g.add(column);
  }

  // --- railing top rails (2): detach, fall, splash, float ---
  for (const [railZ, railDelay] of [[0.68, 0.15], [-0.68, 0.40]] as Array<[number, number]>) {
    const y0 = 1.63;
    const contactY = 0.085;
    const startT = ruptureSec + railDelay;
    const rail = new THREE.Mesh(new THREE.BoxGeometry(3.75, 0.07, 0.07), railMat);
    rail.castShadow = true;
    if (t < instabilitySec) {
      rail.position.set(0, y0, railZ);
    } else if (t < startT) {
      const localS = t - instabilitySec;
      const sag = Math.min(0.22, 0.055 * localS * localS);
      rail.position.set(0, y0 - sag, railZ);
      rail.rotation.z = 0.040 * localS * (railZ > 0 ? 1 : -1) * 0.5;
      rail.rotation.x = Math.sin(t * 5.4 + railZ) * 0.018 * Math.min(1, localS * 0.5);
    } else {
      const y0eff = y0 - Math.min(0.22, 0.055 * (startT - instabilitySec) * (startT - instabilitySec));
      const res = fallAndFloat(0, y0eff, railZ, startT, contactY, 60 + Math.round(railZ * 10), railZ > 0 ? 1 : -1, 0.030, 0.30);
      if (!res.impacted) {
        rail.position.set(0, res.y, railZ);
        rail.rotation.z = res.rotZ;
        rail.rotation.x = res.rotX;
      } else {
        const zDrift = Math.min(0.70, Math.max(0, t - res.impactT) * 0.10);
        rail.position.set(0, res.y, railZ + zDrift);
        rail.rotation.x = res.rotX;
        rail.rotation.z = res.rotZ;
        emitImpact(0, railZ + zDrift, res.impactT, 2.2, 60 + Math.round(railZ * 10));
        emitWakeRipple(0, railZ + zDrift, 60 + Math.round(railZ * 10));
      }
    }
    g.add(rail);
  }

  // --- railing posts (10): each detaches, falls, splashes, floats ---
  for (const [sideZ, sideDir] of [[0.68, 1], [-0.68, -1]] as Array<[number, number]>) {
    for (let i = 0; i < 5; i++) {
      const px = -1.5 + i * 0.75;
      const y0 = 1.36;
      const contactY = 0.11;
      const delay = 0.06 + (Math.abs(px) / 1.5) * 0.30;
      const startT = ruptureSec + delay;
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.5, 0.06), postMat);
      post.castShadow = true;
      if (t < instabilitySec) {
        post.position.set(px, y0, sideZ);
      } else if (t < startT) {
        const localS = t - instabilitySec;
        const sag = Math.min(0.09, 0.022 * localS * localS);
        post.position.set(px, y0 - sag, sideZ);
        post.rotation.x = Math.sin(t * 6.1 + px) * 0.028 * Math.min(1, localS * 0.5)
                          + localS * 0.012 * (i % 2 === 0 ? 1 : -1);
      } else {
        const y0eff = y0 - Math.min(0.09, 0.022 * (startT - instabilitySec) * (startT - instabilitySec));
        const res = fallAndFloat(px, y0eff, sideZ, startT, contactY, 70 + i * 3 + (sideZ > 0 ? 1 : 0), sideDir, 0.030, 0.46);
        if (!res.impacted) {
          post.position.set(px, res.y, sideZ);
          post.rotation.x = res.rotX;
          post.rotation.z = res.rotZ;
        } else {
          const postDrift = 0.06 + (i % 5) * 0.02;
          const zDrift = Math.min(0.55, Math.max(0, t - res.impactT) * postDrift);
          post.position.set(px, res.y, sideZ + zDrift);
          // wet posts tip slightly in the water — reads as floating debris
          post.rotation.x = res.rotX + Math.sin(t * 1.5 + i * 1.2) * 0.30;
          post.rotation.z = res.rotZ;
          emitImpact(px, sideZ + zDrift, res.impactT, 0.85, 70 + i * 3 + (sideZ > 0 ? 1 : 0));
          emitWakeRipple(px, sideZ + zDrift, 70 + i * 3 + (sideZ > 0 ? 1 : 0));
        }
      }
      g.add(post);
    }
  }
}


// stone texture for the tower — procedural brick coursing, cached at module scope
let _stoneTowerTex: THREE.CanvasTexture | null = null;
function getStoneTowerTexture(): THREE.CanvasTexture {
  if (_stoneTowerTex) return _stoneTowerTex;
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 512;
  const ctx = canvas.getContext('2d') as CanvasRenderingContext2D;
  ctx.fillStyle = '#7a6b5a';
  ctx.fillRect(0, 0, 256, 512);
  let s = 424242 >>> 0;
  const r = (): number => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
  const rowH = 40;
  for (let y = 0; y < 512; y += rowH) {
    const row = Math.floor(y / rowH);
    const offset = (row % 2) * 40;
    for (let x = -offset; x < 256; x += 78) {
      const tone = 0.84 + r() * 0.24;
      ctx.fillStyle = `rgb(${Math.round(128 * tone)}, ${Math.round(112 * tone)}, ${Math.round(90 * tone)})`;
      ctx.fillRect(x + 3, y + 3, 72, rowH - 6);
      ctx.fillStyle = 'rgba(0,0,0,0.16)';
      ctx.fillRect(x + 3, y + rowH - 7, 72, 4);
    }
  }
  _stoneTowerTex = new THREE.CanvasTexture(canvas);
  _stoneTowerTex.wrapS = THREE.RepeatWrapping;
  _stoneTowerTex.wrapT = THREE.RepeatWrapping;
  _stoneTowerTex.repeat.set(2.4, 2.7);
  _stoneTowerTex.anisotropy = 2;
  return _stoneTowerTex;
}


// ---------- v10.24 (3): TORRE MEDIEVAL ATINGIDA POR UM RAIO ----------
// EVENTO 3. Torre de pedra clássica (cilindro texturizado + merlões + cúpula + bandeira)
// sob tempestade (céu escuro + chuva procedural + relâmpagos distantes). Um raio central
// desce do céu até a torre: trajetória legível (segmentos descia em progressão), ponto de
// impacto identificável (flash + anel + faíscas + luz local) e DANO LOCALIZADO e PERSISTENTE
// (rachaduras escuras, afundamento, pedras deslocadas, merlão arrancado, fragmentos de pedra
// que despenca da região de impacto e repousam no chão). Tudo determinístico — sem física
// real; "impacto" é um pico de luz + faíscas + gestos de dano, não colisão simulada.
function buildMedievalTower(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  const t = shotTimeSec;
  const impactSec = typeof spec.impactSec === 'number' ? spec.impactSec : 5.0;
  const boltStart = impactSec - 1.0;         // bolt begins descending
  const damageSec = impactSec + 0.6;         // cracks/dent/loose stones appear
  const fragmentDetach = impactSec + 0.9;    // fragments detach from the hit region
  const rainStart = impactSec - 3.5;         // rain arrives ~3.5s before the strike
  const gFall = 4.6;                         // deliberate slow fall (consistent with wood_bridge)
  const groundY = 0.085;

  // ---- deterministic seeded rng (same sequence every frame) ----
  let seed = 1337 >>> 0;
  const rng = (): number => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };

  // ---- stone texture for the tower body (procedural canvas, cached at module scope) ----
  const stoneTex = getStoneTowerTexture();

  // ---------- tower body ----------
  const bodyMat = new THREE.MeshStandardMaterial({ map: stoneTex, color: '#b0a08a', roughness: 0.92 });
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.85, 0.93, 3.4, 26, 1), bodyMat);
  body.position.y = 1.7;
  body.castShadow = true;
  body.receiveShadow = true;
  g.add(body);

  // slightly recessed collar ring at the top
  const collar = new THREE.Mesh(
    new THREE.CylinderGeometry(0.94, 0.94, 0.18, 26),
    new THREE.MeshStandardMaterial({ color: '#716451', roughness: 0.95 })
  );
  collar.position.y = 3.42;
  collar.castShadow = true;
  g.add(collar);

  // battlements — 10 blocks around the top; the one at the impact azimuth is MISSING once damaged
  const battleMat = new THREE.MeshStandardMaterial({ color: '#6e6355', roughness: 0.95 });
  const hitA = 0.32; // azimuth of the strike, radians around the tower (0 = front/+z)
  const damageP = THREE.MathUtils.clamp((t - damageSec) / 0.45, 0, 1);
  for (let i = 0; i < 10; i++) {
    const a = (i / 10) * Math.PI * 2 + 0.3;
    const isMissing = damageP > 0 && i === 0; // block at azimuth ~0.3 is gone
    if (isMissing) continue;
    const block = new THREE.Mesh(new THREE.BoxGeometry(0.27, 0.25, 0.21), battleMat);
    block.position.set(Math.sin(a) * 0.87, 3.62, Math.cos(a) * 0.87);
    block.rotation.y = a;
    block.castShadow = true;
    g.add(block);
  }

  // conical roof — silhouette of a real keep
  const roof = new THREE.Mesh(
    new THREE.ConeGeometry(1.02, 0.78, 26),
    new THREE.MeshStandardMaterial({ color: '#3c4655', roughness: 0.85 })
  );
  roof.position.y = 3.97;
  roof.castShadow = true;
  g.add(roof);

  // flag pole + waving pennant
  const pole = new THREE.Mesh(
    new THREE.CylinderGeometry(0.032, 0.032, 0.46, 8),
    new THREE.MeshStandardMaterial({ color: '#2f2a24', roughness: 0.7 })
  );
  pole.position.y = 4.42;
  g.add(pole);
  const flag = new THREE.Mesh(
    new THREE.PlaneGeometry(0.37, 0.22),
    new THREE.MeshStandardMaterial({
      color: '#b33930',
      roughness: 0.8,
      side: THREE.DoubleSide,
    })
  );
  flag.position.set(0.21, 4.47, 0);
  flag.rotation.y = Math.sin(t * 3.4) * 0.22;
  flag.rotation.z = Math.sin(t * 4.9 + 0.6) * 0.09;
  g.add(flag);

  // arched doorway (front) + step
  const door = new THREE.Mesh(
    new THREE.BoxGeometry(0.52, 0.95, 0.10),
    new THREE.MeshStandardMaterial({ color: '#241d16', roughness: 0.9 })
  );
  door.position.set(0, 0.46, 0.945);
  door.castShadow = true;
  g.add(door);
  const step = new THREE.Mesh(
    new THREE.BoxGeometry(0.74, 0.10, 0.34),
    new THREE.MeshStandardMaterial({ color: '#675d52', roughness: 0.95 })
  );
  step.position.set(0, 0.05, 0.98);
  step.receiveShadow = true;
  g.add(step);

  // slit windows — dark insets on the tower face
  const winMat = new THREE.MeshStandardMaterial({ color: '#1d1812', roughness: 0.95 });
  const windowDefs: Array<[number, number]> = [
    [0.0, 1.72], [0.62, 1.28], [-0.62, 2.28], [0.0, 2.85],
  ];
  for (const [a, y] of windowDefs) {
    const win = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.40, 0.06), winMat);
    win.position.set(Math.sin(a) * 0.88, y, Math.cos(a) * 0.88);
    win.rotation.y = a;
    g.add(win);
  }

  // ---------- clouds (dark storm clouds, slight drift) ----------
  const cloudDefs = [
    { x: -2.35, y: 5.30, z: -1.30, s: 1.55, seed: 0.0 },
    { x: -0.80, y: 5.55, z: -1.80, s: 1.20, seed: 1.4 },
    { x: 0.75, y: 5.30, z: -1.55, s: 1.45, seed: 2.8 },
    { x: 2.15, y: 5.40, z: -1.10, s: 1.25, seed: 4.2 },
    { x: 1.05, y: 4.92, z: 0.55, s: 0.95, seed: 5.6 },
  ];
  const flashCenters = [0.85, 2.1, 2.85, 3.6, 4.35, 6.4, 7.7, 9.0, 10.6];
  let ambientFlash = 0;
  for (const c of flashCenters) {
    const p = Math.max(0, 1 - Math.abs(t - c) / 0.20);
    if (p > ambientFlash) ambientFlash = p;
  }
  const impactFlash = t >= impactSec && t <= impactSec + 0.5
    ? Math.max(0, 1 - (t - impactSec) / 0.5)
    : 0;
  const effFlash = Math.max(ambientFlash * 0.85, impactFlash);
  const cloudMat = new THREE.MeshStandardMaterial({
    color: '#26303f',
    roughness: 0.98,
    emissive: '#aebccd',
    emissiveIntensity: effFlash * 1.35,
  });
  for (const cnd of cloudDefs) {
    const cloud = new THREE.Mesh(new THREE.SphereGeometry(cnd.s, 12, 10), cloudMat);
    cloud.position.set(
      cnd.x + Math.sin(t * 0.55 + cnd.seed) * 0.20,
      cnd.y,
      cnd.z
    );
    cloud.scale.set(1.45, 0.62, 1.0);
    g.add(cloud);
    const cap = new THREE.Mesh(new THREE.SphereGeometry(cnd.s * 0.62, 10, 8), cloudMat);
    cap.position.set(cnd.x + cnd.s * 0.85, cnd.y + 0.16, cnd.z + 0.1);
    cap.scale.set(1.3, 0.75, 1.0);
    g.add(cap);
  }

  // distant-flash light — illuminates the tower/ground like a lightning strike
  const flashLight = new THREE.PointLight('#cfe2ff', 0, 17);
  flashLight.position.set(0.0, 4.8, 0.6);
  flashLight.intensity = effFlash * 5.0;
  g.add(flashLight);

  // ---------- rain (procedural streaks) ----------
  const rainAlpha = THREE.MathUtils.clamp((t - rainStart) / 0.9, 0, 1) * 0.42;
  if (rainAlpha > 0.01) {
    const rainMat = new THREE.MeshBasicMaterial({
      color: '#a9c2dd',
      transparent: true,
      opacity: rainAlpha,
      depthWrite: false,
    });
    const spanH = 4.9;
    const streakGeo = new THREE.BoxGeometry(0.022, 0.42, 0.022);
    for (let i = 0; i < 56; i++) {
      const x = -2.9 + rng() * 5.8;
      const z = -2.2 + rng() * 4.6;
      const sp = 3.3 + rng() * 0.9;
      const off = rng() * 100;
      const y = 4.9 - ((t * sp + off) % spanH);
      const streak = new THREE.Mesh(streakGeo, rainMat);
      streak.position.set(x, y, z);
      streak.rotation.x = 0.18;
      streak.rotation.z = 0.07;
      g.add(streak);
    }
  }

  // ---------- lightning bolt ----------
  // path: upper cloud -> front face of the tower at the strike azimuth
  const hitPt = new THREE.Vector3(Math.sin(hitA) * 0.865, 2.55, Math.cos(hitA) * 0.865);
  const topPt = new THREE.Vector3(0.30, 5.10, 0.92);
  const SEGS = 12;
  const pts: THREE.Vector3[] = [];
  for (let k = 0; k <= SEGS; k++) {
    const f = k / SEGS;
    const jx = (k === 0 || k === SEGS) ? 0 : (rng() - 0.5) * 0.22;
    const jz = (k === 0 || k === SEGS) ? 0 : (rng() - 0.5) * 0.10;
    pts.push(new THREE.Vector3(
      THREE.MathUtils.lerp(topPt.x, hitPt.x, f) + jx,
      THREE.MathUtils.lerp(topPt.y, hitPt.y, f),
      THREE.MathUtils.lerp(topPt.z, hitPt.z, f) + jz
    ));
  }
  const progress = THREE.MathUtils.clamp((t - boltStart) / (impactSec - boltStart), 0, 1);
  const showBolt = t >= boltStart && t <= impactSec + 0.42;
  const boltFade = t > impactSec ? Math.max(0, 1 - (t - impactSec) / 0.40) : 1;
  if (showBolt && boltFade > 0) {
    const segsToDraw = t > impactSec ? SEGS : Math.max(1, Math.round(progress * SEGS));
    for (let k = 0; k < segsToDraw; k++) {
      const p0 = pts[k];
      const p1 = pts[k + 1];
      const dir = p1.clone().sub(p0);
      const len = dir.length();
      if (len < 0.001) continue;
      const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());
      const mid = p0.clone().add(p1).multiplyScalar(0.5);
      const core = new THREE.Mesh(
        new THREE.BoxGeometry(0.075, len + 0.07, 0.075),
        new THREE.MeshBasicMaterial({ color: '#f4faff', transparent: true, opacity: 0.98 * boltFade, depthWrite: false })
      );
      core.position.copy(mid);
      core.quaternion.copy(q);
      g.add(core);
      const glow = new THREE.Mesh(
        new THREE.BoxGeometry(0.24, len + 0.07, 0.24),
        new THREE.MeshBasicMaterial({
          color: '#b8d4ff',
          transparent: true,
          opacity: 0.30 * boltFade,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        })
      );
      glow.position.copy(mid);
      glow.quaternion.copy(q);
      g.add(glow);
    }
  }

  // ---------- impact flash: glow + expanding ring + sparks + local light ----------
  const sparkPre = [];
  for (let i = 0; i < 7; i++) {
    sparkPre.push({ a: rng() * Math.PI * 2, sp: 0.55 + rng() * 0.9, len: 0.10 + rng() * 0.12 });
  }
  if (impactFlash > 0) {
    const glow = new THREE.Mesh(
      new THREE.SphereGeometry(0.30 + (1 - impactFlash) * 0.22, 10, 8),
      new THREE.MeshBasicMaterial({ color: '#eaf6ff', transparent: true, opacity: 0.92 * impactFlash, depthWrite: false })
    );
    glow.position.copy(hitPt).add(new THREE.Vector3(0, 0, 0.06));
    g.add(glow);

    const ringP = 1 - impactFlash;
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.14 + ringP * 0.55, 0.018, 6, 28),
      new THREE.MeshBasicMaterial({ color: '#cfe2ff', transparent: true, opacity: 0.8 * impactFlash, depthWrite: false, side: THREE.DoubleSide })
    );
    ring.position.copy(hitPt).add(new THREE.Vector3(0, 0, 0.08));
    ring.rotation.y = hitA;
    g.add(ring);

    const sparkMat = new THREE.MeshBasicMaterial({ color: '#ffe9a8', transparent: true, opacity: 0.9 * impactFlash, depthWrite: false });
    for (const sp of sparkPre) {
      const spread = 0.12 + (1 - impactFlash) * sp.sp;
      const spark = new THREE.Mesh(new THREE.BoxGeometry(0.032, sp.len, 0.032), sparkMat);
      spark.position.set(
        hitPt.x + Math.sin(sp.a) * spread * 0.55,
        hitPt.y + Math.cos(sp.a) * spread * 0.55,
        hitPt.z + 0.10
      );
      spark.rotation.z = sp.a;
      g.add(spark);
    }
    const impactLight = new THREE.PointLight('#cfe2ff', 0, 5.2);
    impactLight.position.copy(hitPt).add(new THREE.Vector3(0, 0, 0.25));
    impactLight.intensity = impactFlash * 7.5;
    g.add(impactLight);
  }

  // ---------- local damage: cracks + dent + loose stones (persist after impact) ----------
  if (damageP > 0) {
    const crackDefs = [
      { a: 0.30, y: 2.36, len: 0.95, tilt: 0.18, w: 0.050 },
      { a: 0.13, y: 2.68, len: 0.62, tilt: -0.30, w: 0.044 },
      { a: 0.48, y: 2.36, len: 0.74, tilt: 0.44, w: 0.044 },
      { a: 0.30, y: 2.94, len: 0.50, tilt: -0.16, w: 0.040 },
    ];
    for (const cd of crackDefs) {
      const crack = new THREE.Mesh(
        new THREE.BoxGeometry(cd.w, cd.len, 0.03),
        new THREE.MeshBasicMaterial({ color: '#171310', transparent: true, opacity: 0.90 * damageP })
      );
      crack.position.set(Math.sin(cd.a) * 0.885, cd.y, Math.cos(cd.a) * 0.885);
      crack.rotation.y = cd.a;
      crack.rotation.z = cd.tilt;
      g.add(crack);
    }

    // recessed dent at the hit point
    const dent = new THREE.Mesh(
      new THREE.BoxGeometry(0.52, 0.46, 0.05),
      new THREE.MeshStandardMaterial({ color: '#2b221a', roughness: 1.0, transparent: true, opacity: 0.95 * damageP })
    );
    dent.position.set(Math.sin(hitA) * 0.858, hitPt.y, Math.cos(hitA) * 0.858);
    dent.rotation.y = hitA;
    g.add(dent);

    // loose stones — displaced from the wall at the hit zone
    const looseDefs = [
      { a: 0.26, y: 2.64, d: 0.13, s: 0.14, rx: 0.4, ry: 0.7, rz: 0.5 },
      { a: 0.44, y: 2.46, d: 0.10, s: 0.115, rx: 0.9, ry: 1.9, rz: 0.2 },
      { a: 0.14, y: 2.28, d: 0.14, s: 0.125, rx: 0.2, ry: 2.6, rz: 0.9 },
    ];
    const looseMat = new THREE.MeshStandardMaterial({ color: '#7a6b58', roughness: 0.92 });
    for (const ld of looseDefs) {
      const rr = 0.875 + ld.d * 0.55;
      const loose = new THREE.Mesh(new THREE.BoxGeometry(ld.s, ld.s * 0.78, ld.s * 0.82), looseMat);
      loose.position.set(
        Math.sin(ld.a + ld.d * 0.9) * rr,
        ld.y,
        Math.cos(ld.a + ld.d * 0.9) * rr
      );
      loose.rotation.set(ld.rx, ld.ry, ld.rz);
      loose.castShadow = true;
      g.add(loose);
    }
  }

  // ---------- fragments: detach from the hit region, fall, rest on the ground ----------
  const frags: Array<{
    size: number; y0: number; x0: number; z0: number; delay: number;
    drift: number; rotSpd: number; spin: number; restRX: number; restRY: number; restRZ: number;
  }> = [];
  for (let i = 0; i < 7; i++) {
    const size = 0.10 + rng() * 0.13;
    const y0 = 2.15 + rng() * 0.85;
    const x0 = 0.27 + (rng() - 0.5) * 0.5;
    const z0 = 0.80 + (rng() - 0.5) * 0.14;
    const delay = rng() * 0.55;
    const drift = (rng() - 0.5) * 1.15;
    const rotSpd = 2.5 + rng() * 3.0;
    const spin = rng() * Math.PI * 2;
    const restRX = 0.18 + rng() * 0.30;
    const restRY = rng() * Math.PI * 2;
    const restRZ = 0.10 + rng() * 0.22;
    frags.push({ size, y0, x0, z0, delay, drift, rotSpd, spin, restRX, restRY, restRZ });
  }
  const fragMat = new THREE.MeshStandardMaterial({ color: '#6f6455', roughness: 0.95 });
  const fragDarkMat = new THREE.MeshStandardMaterial({ color: '#5d5344', roughness: 0.95 });
  for (const f of frags) {
    const detachT = fragmentDetach + f.delay;
    const size = f.size;
    const geo = new THREE.BoxGeometry(size, size * 0.78, size * 0.86);
    const mat = (frags.indexOf(f) % 2 === 0) ? fragMat : fragDarkMat;
    const mesh = new THREE.Mesh(geo, mat);
    mesh.castShadow = true;
    if (t < detachT) {
      // attached at the hit region (slightly jutting out) — invisible before damage
      if (t < damageSec) { continue; }
      mesh.position.set(f.x0, f.y0, f.z0 + 0.03);
      mesh.rotation.set(0.3, f.spin, 0.4);
    } else {
      const dt = t - detachT;
      const contactT = Math.sqrt((2 * (f.y0 - groundY)) / gFall);
      const yFall = f.y0 - 0.5 * gFall * dt * dt;
      if (yFall > groundY) {
        // falling — tumbling + linear drift; drift already eased by the fall itself
        const drift = (f.drift / contactT) * dt;
        mesh.position.set(f.x0 + drift, yFall, f.z0 + drift * 0.22);
        mesh.rotation.set(f.spin + dt * f.rotSpd, f.spin * 0.7 + dt * f.rotSpd * 0.6, dt * f.rotSpd * 0.8);
      } else {
        // resting on the ground
        mesh.position.set(f.x0 + f.drift, groundY, f.z0 + f.drift * 0.22);
        mesh.rotation.set(f.restRX, f.restRY, f.restRZ);
        // dust puff at the contact moment — reads as impact of the stone
        const ds = t - (detachT + contactT);
        if (ds > 0 && ds < 0.48) {
          const p = ds / 0.48;
          const puff = new THREE.Mesh(
            new THREE.SphereGeometry(0.14 + p * 0.42, 8, 6),
            new THREE.MeshBasicMaterial({ color: '#8a8074', transparent: true, opacity: 0.42 * (1 - p), depthWrite: false })
          );
          puff.position.set(mesh.position.x, 0.055, mesh.position.z);
          puff.scale.set(1.3, 0.42, 1.3);
          g.add(puff);
        }
      }
    }
    g.add(mesh);
  }
}


// ---------- v10.24: FOGUEIRA (evento VIAJANTE ACENDE UMA FOGUEIRA) ----------
// Em estado apagado (chamas/luz zeradas) a montagem lê como uma fogueira extinta:
// lenha carbonizada + monte de cinza + anel queimado. O efeito é determinístico
// (RNG com seed fixo) e deriva de `spec` dentro do seu próprio shot, como os
// outros arquetipos compostos. A transição apagado → brasa → chamas → luz plena
// é de estado persistente (termina aceso) — sem apagar no final do vídeo.
function buildCampfire(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  const t = shotTimeSec;
  const sparkSec = typeof spec.sparkSec === 'number' ? spec.sparkSec : 5.75;
  const emberSec = typeof spec.emberSec === 'number' ? spec.emberSec : 6.10;
  const flameStart = typeof spec.flameStartSec === 'number' ? spec.flameStartSec : 6.30;
  const flameFull = typeof spec.flameFullSec === 'number' ? spec.flameFullSec : 8.90;
  const flameRamp = Math.max(0.6, flameFull - flameStart);

  // RNG determinístico (mesma sequência a cada frame)
  let seed = 4242 >>> 0;
  const rng = (): number => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };

  // Montes de cinza / chão queimado — visíveis em TODOS os estados
  const ashMat = new THREE.MeshStandardMaterial({ color: '#6e655c', roughness: 1.0 });
  const mound = new THREE.Mesh(new THREE.SphereGeometry(0.34, 18, 12), ashMat);
  mound.scale.set(1.35, 0.34, 1.2);
  mound.position.y = 0.045;
  mound.receiveShadow = true;
  g.add(mound);
  const scorch = new THREE.Mesh(
    new THREE.CircleGeometry(0.66, 28),
    new THREE.MeshStandardMaterial({ color: '#191512', roughness: 1.0, transparent: true, opacity: 0.9 })
  );
  scorch.rotation.x = -Math.PI / 2;
  scorch.position.y = 0.012;
  g.add(scorch);

  // Pedrinhas ao redor (campfire clássico)
  const rockMat = new THREE.MeshStandardMaterial({ color: '#5b564e', roughness: 0.95 });
  for (let i = 0; i < 9; i++) {
    const a = (i / 9) * Math.PI * 2 + 0.35 + (rng() - 0.5) * 0.25;
    const rr = 0.66 + rng() * 0.08;
    const rock = new THREE.Mesh(new THREE.SphereGeometry(0.075 + rng() * 0.045, 8, 6), rockMat);
    rock.position.set(Math.sin(a) * rr, 0.055, Math.cos(a) * rr);
    rock.scale.set(1.0 + rng() * 0.4, 0.72 + rng() * 0.28, 0.9 + rng() * 0.3);
    rock.rotation.y = rng() * Math.PI;
    rock.castShadow = true;
    g.add(rock);
  }

  // Brasas (emissive) — crescem a partir de emberSec
  const emberP = THREE.MathUtils.clamp((t - emberSec) / 1.0, 0, 1);
  const emberGlowIntensity = Math.min(1, emberP * 1.4 + (t >= flameStart ? 0.5 : 0));

  // Lenha carbonizada — 3 pedaços inclinados formando uma pirâmide solta
  const logDefs: Array<{ pos: [number, number, number]; rot: [number, number, number]; scale: number }> = [
    { pos: [0.0, 0.16, 0.0], rot: [0, 0.35, 0.06], scale: 1.0 },
    { pos: [0.02, 0.34, -0.02], rot: [0, -0.85, 0.02], scale: 0.94 },
    { pos: [-0.05, 0.19, 0.07], rot: [1.57, -0.15, 0], scale: 0.88 },
  ];
  for (const ld of logDefs) {
    const charMat = new THREE.MeshStandardMaterial({
      color: '#2a2019',
      roughness: 0.92,
      emissive: '#ff4d00',
      emissiveIntensity: 1.15 * emberGlowIntensity,
    });
    const log = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.095, 0.78, 12), charMat);
    log.position.set(ld.pos[0], ld.pos[1], ld.pos[2]);
    log.rotation.set(ld.rot[0], ld.rot[1], ld.rot[2]);
    log.scale.setScalar(ld.scale);
    log.castShadow = true;
    log.receiveShadow = true;
    g.add(log);
  }

  if (emberP > 0) {
    for (let i = 0; i < 9; i++) {
      const a = rng() * Math.PI * 2;
      const rr = rng() * 0.16;
      const em = new THREE.Mesh(
        new THREE.SphereGeometry(0.028 + rng() * 0.024, 8, 6),
        new THREE.MeshStandardMaterial({
          color: '#ff7a1a',
          emissive: '#ff4400',
          emissiveIntensity: (1.6 + rng() * 1.8) * emberP,
          roughness: 0.8,
        })
      );
      em.position.set(Math.sin(a) * rr, 0.10 + rng() * 0.16, Math.cos(a) * rr);
      g.add(em);
    }
  }

  // Fumaça riscando para cima — depois do ígio, antes de morrer
  if (t >= emberSec - 0.15 && t <= emberSec + 2.4) {
    const smokeP = THREE.MathUtils.clamp((t - (emberSec - 0.15)) / 2.55, 0, 1);
    for (let i = 0; i < 4; i++) {
      const seed = i * 3.7;
      const life = THREE.MathUtils.clamp(smokeP * 1.25 - i * 0.18, 0, 1);
      if (life <= 0) continue;
      const s = 0.16 + life * 0.42;
      const wisp = new THREE.Mesh(
        new THREE.SphereGeometry(s, 10, 8),
        new THREE.MeshBasicMaterial({ color: '#9a918c', transparent: true, opacity: 0.30 * (1 - life * 0.55), depthWrite: false })
      );
      wisp.position.set(
        Math.sin(seed + life * 2.3) * 0.10 + Math.sin(t * 0.8 + seed) * 0.05,
        0.34 + life * 1.55,
        Math.cos(seed + life * 1.7) * 0.08
      );
      wisp.scale.set(1, 1.45, 1);
      g.add(wisp);
    }
  }

  // Fagulhas — rajada logo após o clique do gesto, determinística
  if (t >= sparkSec && t <= sparkSec + 1.1) {
    const sparkT = t - sparkSec; // 0..1.1
    const p = THREE.MathUtils.clamp(sparkT / 1.1, 0, 1);
    const burst = Math.sin(Math.min(1, p * 1.15) * Math.PI);
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) * Math.PI * 2 + 0.2;
      const speed = 0.65 + rng() * 0.9;
      const spark = new THREE.Mesh(
        new THREE.BoxGeometry(0.032, 0.16 + rng() * 0.09, 0.032),
        new THREE.MeshBasicMaterial({ color: i % 3 === 0 ? '#ffffff' : '#ffd36b', transparent: true, opacity: 0.95 * burst, blending: THREE.AdditiveBlending, depthWrite: false })
      );
      const d = p * speed;
      spark.position.set(
        Math.sin(a) * d * 0.75,
        0.20 + Math.sin(p * 2.4) * 0.62 * burst + p * 0.45,
        Math.cos(a) * d * 0.75
      );
      spark.rotation.set(Math.sin(a) * 0.6 * p, a, Math.cos(a) * 0.6 * p);
      g.add(spark);
    }
    // brilho do estalo das fagulhas (luz pontual curta)
    const sparkLight = new THREE.PointLight('#ffcf7a', 0, 3.2);
    sparkLight.position.set(0, 0.5, 0);
    sparkLight.intensity = 3.0 * burst;
    g.add(sparkLight);
    // halo difuso por trás do estalo
    const halo = new THREE.Mesh(
      new THREE.SphereGeometry(0.26 + (1 - burst) * 0.26, 10, 8),
      new THREE.MeshBasicMaterial({ color: '#ffc36b', transparent: true, opacity: 0.26 * burst, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    halo.position.set(0, 0.40, 0);
    halo.scale.set(1, 1.35, 1);
    g.add(halo);
  }

  // Chamas — crescimento gradual a partir de flameStartSec e emissão contínua
  const flameP = THREE.MathUtils.clamp((t - flameStart) / flameRamp, 0, 1);
  if (flameP > 0) {
    const eased = flameP * flameP * (3 - 2 * flameP); // smoothstep
    const baseScale = 0.30 + 0.70 * eased;

    const flameGroup = new THREE.Group();
    const flicker1 = Math.sin(t * 11.3 + 0.4) * 0.5 + Math.sin(t * 23.7 + 1.7) * 0.5;
    const flicker2 = Math.sin(t * 9.1 + 2.4);
    const flicker3 = Math.sin(t * 13.7 + 4.1);

    const flameMats = [
      new THREE.MeshBasicMaterial({ color: '#ff7a1a', transparent: true, opacity: 0.85 * eased, blending: THREE.AdditiveBlending, depthWrite: false }),
      new THREE.MeshBasicMaterial({ color: '#ffc93c', transparent: true, opacity: 0.82 * eased, blending: THREE.AdditiveBlending, depthWrite: false }),
      new THREE.MeshBasicMaterial({ color: '#ffe9a8', transparent: true, opacity: 0.9 * eased, blending: THREE.AdditiveBlending, depthWrite: false }),
    ];
    const flameDefs = [
      { y: 0.42, r: 0.30 + 0.05 * eased, h: 1.00, mat: 0 },
      { y: 0.36, r: 0.20, h: 0.66, mat: 1 },
      { y: 0.30, r: 0.11, h: 0.42, mat: 2 },
    ];
    flameDefs.forEach((fd, i) => {
      const flame = new THREE.Mesh(new THREE.ConeGeometry(fd.r * baseScale, fd.h * baseScale * (1.0 + 0.10 * Math.sin(t * 9.5 + i * 2.1)), 12), flameMats[fd.mat]);
      flame.position.set(Math.sin(t * 5.2 + i * 1.9) * 0.035 * eased, fd.y * baseScale, Math.cos(t * 4.3 + i * 1.2) * 0.030 * eased);
      flame.scale.set(1.0 + 0.06 * Math.sin(t * 13.0 + i * 3.0), 1.0 + 0.12 * flicker1, 1.0 + 0.06 * Math.cos(t * 12.0 + i * 2.4));
      flameGroup.add(flame);
    });
    // chama leve lateral para realismo
    const side = new THREE.Mesh(new THREE.ConeGeometry(0.16 * baseScale, 0.62 * baseScale, 10), flameMats[0]);
    side.position.set(0.16 * baseScale, 0.26, 0.05);
    side.rotation.z = -0.22 + 0.10 * flicker2;
    flameGroup.add(side);
    const side2 = new THREE.Mesh(new THREE.ConeGeometry(0.14 * baseScale, 0.56 * baseScale, 10), flameMats[1]);
    side2.position.set(-0.15 * baseScale, 0.25, -0.06);
    side2.rotation.z = 0.20 + 0.09 * flicker3;
    flameGroup.add(side2);
    g.add(flameGroup);

    // Halo de luz quente no chão ao redor do fogo
    const groundGlow = new THREE.Mesh(
      new THREE.CircleGeometry(0.85 + eased * 0.80, 30),
      new THREE.MeshBasicMaterial({ color: '#ff9435', transparent: true, opacity: 0.10 + 0.26 * eased, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    groundGlow.rotation.x = -Math.PI / 2;
    groundGlow.position.y = 0.028;
    g.add(groundGlow);

    // Luz quente 3D — ilumina personagem + entorno (personagem está dentro do raio)
    const fireLight = new THREE.PointLight('#ff9526', 0, 7.0);
    fireLight.position.set(0, 0.62, 0);
    const lightFull = 7.0;
    fireLight.intensity = (lightFull * eased) * (0.90 + 0.10 * Math.sin(t * 11.9 + 1.1) + 0.05 * Math.sin(t * 31.3));
    g.add(fireLight);

    // Chama quente no anel/base das pedras (contra-luzes das cinzas)
    const emberGlow = new THREE.PointLight('#ff5a1a', 0, 1.8);
    emberGlow.position.set(0, 0.1, 0);
    emberGlow.intensity = 2.2 * eased;
    g.add(emberGlow);
  }

  // Em chamas apagadas, zero luz — retorno de segurança para frames anteriores ao ígio
  if (t < emberSec) {
    // Nenhuma luz nem chamas: o chão e a pedra são iluminados apenas pela atmosfera
  }
}


// =========================================================================
// v10.24 — EVENTO BATTERY: anvil_forge / heavy_gate / training_arrow / training_target / creature_beast
// Cada builder é determinístico por tempo local do shot (sem física real); a coerência
// visual das interações (pancadas, impacto, investida) é teatral: o espectador lê a
// causa→efeito pelas janelas de tempo, não por simulação física.
// =========================================================================

// --- Ferreiro: bigorna + metal incandescente com deformação progressiva ------------
function buildForge(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  const t = shotTimeSec;
  const strikes = Array.isArray(spec.forgeStrikeTimes) ? spec.forgeStrikeTimes.slice().sort((a, b) => a - b) : [1.0, 2.9, 4.8, 6.7, 8.6];
  const total = Math.max(1, spec.forgeTotalStrikes ?? strikes.length);

  // Deterministic RNG (same sequence every frame)
  let seed = 9182 >>> 0;
  const rng = (): number => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };

  // Número de pancadas impactos até t (determinístico, sem estado)
  let hammered = 0;
  for (const st of strikes) if (t >= st + 0.07) hammered += 1;
  const progress = Math.min(1, hammered / total);

  // Pulse de impacto: cresce de 1→0 ao longo de 0.22s após cada pancada
  let pulse = 0;
  for (const st of strikes) {
    const dt = t - (st + 0.07);
    if (dt >= 0 && dt < 0.22) pulse = Math.max(pulse, 1 - dt / 0.22);
  }

  // --- Bigorna clássica: base larga, cintura, face de martelo, corno -------------
  const steelMat = new THREE.MeshStandardMaterial({ color: '#384049', metalness: 0.78, roughness: 0.38 });
  const steelMat2 = new THREE.MeshStandardMaterial({ color: '#2d343c', metalness: 0.72, roughness: 0.42 });
  const anvilBase = new THREE.Mesh(new THREE.BoxGeometry(0.52, 0.16, 0.36), steelMat2);
  anvilBase.position.y = 0.08;
  anvilBase.castShadow = true; anvilBase.receiveShadow = true;
  const anvilWaist = new THREE.Mesh(new THREE.BoxGeometry(0.30, 0.34, 0.26), steelMat2);
  anvilWaist.position.y = 0.33;
  anvilWaist.castShadow = true;
  const anvilTop = new THREE.Mesh(new THREE.BoxGeometry(0.64, 0.15, 0.33), steelMat);
  anvilTop.position.y = 0.545;
  anvilTop.castShadow = true; anvilTop.receiveShadow = true;
  const horn = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.10, 0.34, 12), steelMat);
  horn.position.set(0.45, 0.545, 0); horn.rotation.z = -Math.PI / 2;
  horn.castShadow = true;
  // pé da bigorna (base/plinto)
  const plinth = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.09, 0.44), steelMat2);
  plinth.position.y = 0.045;
  plinth.castShadow = true; plinth.receiveShadow = true;
  g.add(plinth, anvilBase, anvilWaist, anvilTop, horn);

  // --- Metal incandescente sobre a face (deformação REAL por pancada) ----------
  // Laje irregular inicial → prato achatado, alongado e ondulado. A deformação é
  // PROGRESSIVA (progress ∈ [0..1], 1:1 com os golpes): achata, alargãora e
  // "embasa" (depressão central, queda nas bordas, ondulação) — nunca um bobão;
  // brilho emissivo acompanha o trabalho (mais quente a cada golpe).
  const metalMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color().setHSL(0.035, 0.90, 0.12 + 0.09 * progress),
    metalness: 0.25,
    roughness: 0.38,
    emissive: new THREE.Color().setHSL(0.030, 1.00, 0.32 + 0.24 * progress),
    emissiveIntensity: 0.30 + 2.20 * progress + 3.40 * pulse,
  });
  // geometria base: laje irregular com jitter determinístico (mesma semente a cada quadro)
  const halfW = 0.22;   // meia-largura inicial da laje (0.44)
  const halfD = 0.10;   // meia-profundidade inicial (0.20)
  const metalGeom = new THREE.BoxGeometry(0.44, 0.15, 0.20, 6, 2, 3);
  // hash determinístico por posição (vértices coincidentes ganham o mesmo jitter
  // → nenhuma fissura entre faces)
  const posHash = (x: number, y: number, z: number, k: number): number => {
    const s = Math.sin(x * 12.9898 + y * 78.233 + z * 37.719 + k * 543.238) * 43758.5453;
    return s - Math.floor(s);
  };
  const posAttr = metalGeom.attributes.position as THREE.BufferAttribute;
  // jitter inicial (a "peça irregular" da narrativa)
  for (let i = 0; i < posAttr.count; i++) {
    const bx = posAttr.getX(i);
    const by = posAttr.getY(i);
    const bz = posAttr.getZ(i);
    posAttr.setX(i, bx + (posHash(bx, by, bz, 1) - 0.5) * 0.055);
    posAttr.setY(i, by + (posHash(bx, by, bz, 2) - 0.5) * 0.040);
    posAttr.setZ(i, bz + (posHash(bx, by, bz, 3) - 0.5) * 0.055);
  }
  const flat = 1 - 0.58 * progress;              // achata (1 → 0.42)
  const elong = 1 + 0.82 * progress;             // alonga em x (+82%)
  const deepen = 1 + 0.34 * progress;            // espalha em z (+34%)
  for (let i = 0; i < posAttr.count; i++) {
    const bx = posAttr.getX(i);
    const by = posAttr.getY(i);
    const bz = posAttr.getZ(i);
    const nx = bx * elong;
    const nz = bz * deepen;
    const nxAbs = Math.min(1, Math.abs(bx) / halfW);
    // altura: achata progressivamente
    let ny = by * flat;
    // depressão central (estampa do martelo)
    ny -= 0.040 * progress * Math.max(0, 1 - nxAbs * 1.1);
    // queda nas extremidades (bordas externas caem levemente)
    ny -= 0.040 * progress * nxAbs * nxAbs;
    // ondulação sutil/estampada (determinística)
    ny += Math.sin(bx * 18.0 + 1.7) * 0.0075 * progress * Math.max(0, 1 - nxAbs);
    posAttr.setXYZ(i, nx, ny, nz);
  }
  // jitter das bordas para fora do corpo — as bordas oscilam com a pancada
  posAttr.needsUpdate = true;
  metalGeom.computeVertexNormals();

  const tiltDir = (hammered % 2 === 0 ? 1 : -1);
  const metal = new THREE.Mesh(metalGeom, metalMat);
  metal.castShadow = true; metal.receiveShadow = true;
  const halfH = 0.075 * flat;                     // meia-altura actual
  // wobble de posição/inclinação por pancada (determinístico)
  const wobble = tiltDir * 0.035 * Math.min(1, hammered / 2);
  metal.position.set(wobble, 0.615 + halfH, 0);
  metal.rotation.y = tiltDir * 0.06 * Math.min(1, hammered / 2);
  metal.rotation.z = tiltDir * 0.085 * Math.min(1, hammered / 3);
  metal.rotation.x = tiltDir * 0.03 * Math.min(1, hammered / 4);
  g.add(metal);

  // --- Fagulhas por pancada (determinísticas, na ferragem do contato) -------------
  for (let i = 0; i < strikes.length; i++) {
    const st = strikes[i];
    const dt = t - (st + 0.07);
    if (dt < 0 || dt > 0.42) continue;
    const p = Math.min(1, dt / 0.42);
    for (let k = 0; k < 13; k++) {
      const a = (k / 13) * Math.PI * 2 + 0.35 + i * 0.7;
      const seedK = (i * 997 + k * 61) >>> 0;
      const speed = 0.55 + (seedK % 100) / 170;
      const spark = new THREE.Mesh(
        new THREE.BoxGeometry(0.024, 0.10 + (seedK % 10) / 70, 0.024),
        new THREE.MeshBasicMaterial({
          color: k % 4 === 0 ? '#ffffff' : '#ffd36b',
          transparent: true,
          opacity: 0.95 * (1 - p),
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        })
      );
      const d = p * speed;
      spark.position.set(
        Math.sin(a) * d * 0.62 + (seedK % 7 - 3) * 0.012,
        0.70 + Math.sin(Math.min(1, p * 1.4) * Math.PI) * 0.34 * (1 - p * 0.55),
        Math.cos(a) * d * 0.62
      );
      spark.rotation.set(a * 0.4, 0, Math.sin(a) * 0.7);
      g.add(spark);
    }
    // brilho curto no estalo — discreto, cintado ao contato
    const flash = new THREE.Mesh(
      new THREE.SphereGeometry(0.09 + 0.04 * (1 - p), 10, 8),
      new THREE.MeshBasicMaterial({ color: '#ffcf7a', transparent: true, opacity: 0.14 * (1 - p), blending: THREE.AdditiveBlending, depthWrite: false })
    );
    flash.position.set(0, 0.70, 0);
    g.add(flash);
  }

  // --- Calor: brilho no chão + luz quente ----------------------------------------
  const glowOpacity = 0.08 + 0.24 * progress + 0.20 * pulse;
  const groundGlow = new THREE.Mesh(
    new THREE.CircleGeometry(0.50 + progress * 0.34, 28),
    new THREE.MeshBasicMaterial({ color: '#ff8f2e', transparent: true, opacity: glowOpacity, blending: THREE.AdditiveBlending, depthWrite: false })
  );
  groundGlow.rotation.x = -Math.PI / 2;
  groundGlow.position.y = 0.02;
  g.add(groundGlow);

  const forgeLight = new THREE.PointLight('#ff9526', 0, 5.5);
  forgeLight.position.set(0, 0.85, 0);
  forgeLight.intensity = (0.35 + 1.6 * progress) * (0.92 + 0.08 * Math.sin(t * 9.7 + 0.6)) + 2.4 * pulse;
  g.add(forgeLight);

  // v10.24: chamas/halo discreto ao redor da superior do metal — quente sem ofuscar
  if (hammered > 0) {
    const heat = 0.30 + 0.45 * progress + 0.55 * pulse;
    const haloDial = new THREE.Mesh(
      new THREE.CircleGeometry(0.34 + progress * 0.12, 24),
      new THREE.MeshBasicMaterial({ color: '#ff8c2a', transparent: true, opacity: heat * 0.18, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    haloDial.rotation.x = -Math.PI / 2;
    haloDial.position.set(0, 0.612, 0);
    g.add(haloDial);
  }
}

// --- Porta pesada medieval (castelo) -------------------------------------------
function buildHeavyGate(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  const t = shotTimeSec;
  const resistEnd = typeof spec.gateResistEndSec === 'number' ? spec.gateResistEndSec : 1.5;
  const slowEnd = typeof spec.gateSlowEndSec === 'number' ? spec.gateSlowEndSec : 3.1;
  const openEnd = typeof spec.gateOpenEndSec === 'number' ? spec.gateOpenEndSec : 7.0;
  const restAngle = typeof spec.gateRestAngle === 'number' ? spec.gateRestAngle : 2.05;

  const angleAt = (time: number): number => {
    if (time <= resistEnd) return 0;
    if (time <= slowEnd) {
      const u = (time - resistEnd) / (slowEnd - resistEnd);
      return 0.28 * u * u;                          // movimento lento, começa no raspa
    }
    if (time <= openEnd) {
      const u = (time - slowEnd) / (openEnd - slowEnd);
      return 0.28 + (restAngle - 0.28) * u * u;     // acelera progressivamente
    }
    const settle = Math.min(1, (time - openEnd) / 0.7);
    const wobble = Math.sin(Math.min(1, (time - openEnd) / 0.7) * Math.PI) * 0.05 * (1 - settle);
    return restAngle + wobble;                      // leve oscilação de "trinco", depois fixo
  };
  const angle = angleAt(t);

  // Portação: pilares + arco/chave -------------------------------------------
  const stoneMat = new THREE.MeshStandardMaterial({ color: '#4a5058', metalness: 0.25, roughness: 0.72 });
  const stoneDark = new THREE.MeshStandardMaterial({ color: '#3b4047', metalness: 0.2, roughness: 0.78 });
  const pillarL = new THREE.Mesh(new THREE.BoxGeometry(0.42, 2.62, 0.46), stoneMat);
  pillarL.position.set(-1.78, 1.31, 0);
  const pillarR = pillarL.clone(); pillarR.position.set(1.78, 1.31, 0);
  // ponta/cap para a pilha
  const capL = new THREE.Mesh(new THREE.BoxGeometry(0.58, 0.20, 0.56), stoneDark);
  capL.position.set(-1.78, 2.72, 0);
  const capR = capL.clone(); capR.position.set(1.78, 2.72, 0);
  const lintel = new THREE.Mesh(new THREE.BoxGeometry(3.98, 0.36, 0.44), stoneMat);
  lintel.position.set(0, 2.88, 0);
  pillarL.castShadow = true; pillarR.castShadow = true; capL.castShadow = true; capR.castShadow = true; lintel.castShadow = true;
  g.add(pillarL, pillarR, capL, capR, lintel);

  // Passagem escura atrás da porta (passage é fundo do evento) -----------------
  const passage = new THREE.Mesh(
    new THREE.PlaneGeometry(3.5, 3.1),
    new THREE.MeshBasicMaterial({ color: '#0b0d12', side: THREE.DoubleSide })
  );
  passage.position.set(0, 1.42, -1.1);
  g.add(passage);
  // sombra de chão na passagem
  const passageFloor = new THREE.Mesh(
    new THREE.PlaneGeometry(3.5, 2.6),
    new THREE.MeshStandardMaterial({ color: '#15181f', roughness: 0.95 })
  );
  passageFloor.rotation.x = -Math.PI / 2;
  passageFloor.position.set(0, 0.0, -1.35);
  g.add(passageFloor);
  // luz quente dentro da passagem (acende quando a porta abre — design de "presença")
  const gateOpenP = THREE.MathUtils.clamp(angle / Math.max(0.6, restAngle), 0, 1);
  if (angle > 0.02) {
    const innerLight = new THREE.PointLight('#ffd9a0', 0, 3.6);
    innerLight.position.set(0, 1.05, -0.95);
    innerLight.intensity = 2.6 * gateOpenP * gateOpenP;
    g.add(innerLight);
    // luz quente refletida pelo chão da passagem (material padrão)
    const innerGlowPlane = new THREE.Mesh(
      new THREE.PlaneGeometry(2.9, 2.35),
      new THREE.MeshStandardMaterial({ color: '#1d1611', roughness: 0.97, emissive: '#b57a3a', emissiveIntensity: 0.26 * gateOpenP })
    );
    innerGlowPlane.position.set(0, 1.15, -1.02);
    g.add(innerGlowPlane);
  }

  // Porta de uma folha com dobradiço na esquerda -------------------------------
  const hingeX = -1.55, hingeZ = 0.18;
  const doorGroup = new THREE.Group();
  doorGroup.position.set(hingeX, 0, hingeZ);
  doorGroup.rotation.y = angle; // gira para trás (a passagem)

  // madeira
  const woodMat = new THREE.MeshStandardMaterial({ color: '#6b4530', roughness: 0.72 });
  const woodMat2 = new THREE.MeshStandardMaterial({ color: '#5a3c28', roughness: 0.76 });
  // 7 tábuas verticais
  for (let i = 0; i < 7; i++) {
    const plank = new THREE.Mesh(new THREE.BoxGeometry(0.36, 2.42, 0.17), i % 2 === 0 ? woodMat : woodMat2);
    plank.position.set(0.21 + i * 0.36 + 0.18, 1.32, 0);
    plank.castShadow = true; plank.receiveShadow = true;
    doorGroup.add(plank);
  }
  // maçanetas/ferragens: tiras metálicas horizontais
  const ironMat = new THREE.MeshStandardMaterial({ color: '#33383f', metalness: 0.75, roughness: 0.36 });
  const ironBandY = [0.42, 1.32, 2.24];
  for (const by of ironBandY) {
    const band = new THREE.Mesh(new THREE.BoxGeometry(2.72, 0.17, 0.205), ironMat);
    band.position.set(1.45, by, 0.0);
    band.castShadow = true;
    doorGroup.add(band);
    for (let r = 0; r < 5; r++) {
      const rivet = new THREE.Mesh(new THREE.SphereGeometry(0.045, 8, 6), ironMat);
      rivet.position.set(0.30 + r * 0.62, by, 0.115);
      doorGroup.add(rivet);
    }
  }
  // travamento central (fechamento infernal)
  const bar = new THREE.Mesh(new THREE.BoxGeometry(0.14, 1.55, 0.22), ironMat);
  bar.position.set(1.28, 1.32, 0.02);
  bar.castShadow = true;
  doorGroup.add(bar);
  // dobradiças
  for (const by of [0.45, 1.32, 2.19]) {
    const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.052, 0.34, 10), ironMat);
    barrel.rotation.z = 0; // vertical
    barrel.position.set(-0.02, by, 0);
    doorGroup.add(barrel);
  }
  g.add(doorGroup);
}

// --- Alvo de treino (disco com anéis) ----------------------------------------------
function buildTrainingTarget(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  const t = shotTimeSec;
  const hitSec = typeof spec.targetHitSec === 'number' ? spec.targetHitSec : 5.6;

  // madeira / pedestal
  const woodMat = new THREE.MeshStandardMaterial({ color: '#6b4f35', roughness: 0.8 });
  const post = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.115, 1.0, 10), woodMat);
  post.position.set(0, 0.5, 0);
  post.castShadow = true;
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.34, 0.14, 12), woodMat);
  base.position.set(0, 0.07, 0);
  base.castShadow = true;
  g.add(post, base);

  // disco alvo: anéis concêntricos (linho/vermelho/azul)
  const targetGroup = new THREE.Group();
  targetGroup.position.set(0, 1.18, 0);
  const discR = 0.46;
  const rings: Array<[number, string]> = [
    [0.46, '#f3f0e6'], // pano claro
    [0.34, '#dc2626'], // vermelho
    [0.21, '#f3f0e6'],
    [0.10, '#1e293b'], // alvo escuro
  ];
  rings.forEach(([r, col], i) => {
    const disc = new THREE.Mesh(
      new THREE.CylinderGeometry(r, r, 0.045, 32),
      new THREE.MeshStandardMaterial({ color: col, roughness: 0.55 })
    );
    disc.rotation.x = Math.PI / 2;
    disc.position.set(0, 0, 0.025 + i * 0.006);
    disc.castShadow = true;
    targetGroup.add(disc);
  });
  // estrutura do corredor (de suporte)
  const strut = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.30, 0.06), woodMat);
  strut.position.set(0, -0.32, 0);
  targetGroup.add(strut);
  g.add(targetGroup);

  // reação ao impacto: ressalto + oscilação decaindo
  const dt = t - hitSec;
  let sway = 0;
  if (dt >= 0 && dt < 2.2) {
    const osc = Math.cos(dt * 16) * Math.exp(-dt * 3.0);
    sway = Math.min(0.5, 0.55 * osc);
  }
  targetGroup.rotation.z = sway;           // cai para trás (longe do arco)
  targetGroup.rotation.x = 0.04 * Math.sin(dt * 9.0) * Math.exp(-dt * 2.4);

  // clara violenta no impacto (halo curto)
  if (dt >= 0 && dt < 0.34) {
    const p = dt / 0.34;
    const flash = new THREE.Mesh(
      new THREE.SphereGeometry(0.16 + p * 0.5, 12, 8),
      new THREE.MeshBasicMaterial({ color: '#ffe9a8', transparent: true, opacity: 0.42 * (1 - p), blending: THREE.AdditiveBlending, depthWrite: false })
    );
    flash.position.set(0, 1.18, 0.05);
    g.add(flash);
    const burst = new THREE.Mesh(
      new THREE.CircleGeometry(0.34 + 0.22 * p, 20),
      new THREE.MeshBasicMaterial({ color: '#fff6dd', transparent: true, opacity: 0.55 * (1 - p), blending: THREE.AdditiveBlending, depthWrite: false })
    );
    burst.position.set(0, 1.18, 0.10);
    burst.rotation.y = Math.PI / 2; // raso no plano transversal
    g.add(burst);
  }
}

// --- Projétil de treino (flecha) ---------------------------------------------
function buildTrainingArrow(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  const t = shotTimeSec;
  const startSec = typeof spec.arrowStartSec === 'number' ? spec.arrowStartSec : 5.0;
  const flight = typeof spec.arrowFlightSec === 'number' ? spec.arrowFlightSec : 0.7;
  const delta = spec.arrowDelta ?? [2.3, -0.13, -0.35];
  const endSec = startSec + flight;

  if (t < startSec) {
    g.visible = false;
    return;
  }

  // trajetória reta (origem → alvo) com ligeira queda — a orientação acompanha o caminho lançado
  const deltaVec = new THREE.Vector3(delta[0], delta[1], delta[2]);
  const totalLen = Math.hypot(delta[0], delta[1], delta[2]);
  const launchDir = deltaVec.clone().normalize();
  const ARC_SAG = 0.05;  // apenas textura visual, sem esticar a direção de voo
  const arcPoint = (p: number): THREE.Vector3 => {
    const x = delta[0] * p;
    const y = delta[1] * p - ARC_SAG * Math.sin(Math.max(0, Math.min(1, p)) * Math.PI);
    const z = delta[2] * p;
    return new THREE.Vector3(x, y, z);
  };

  const arrowGroup = new THREE.Group();

  // eixo apontando +x; ponta (ferrão) em +x, emplumado em -x
  const shaftMat = new THREE.MeshStandardMaterial({ color: '#c19a5b', roughness: 0.42, metalness: 0.08 });
  const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.034, 0.042, 0.86, 14), shaftMat);
  shaft.rotation.z = -Math.PI / 2; // eixo → +x
  shaft.castShadow = true;
  // ponta de metal (ferrão)
  const tipMat = new THREE.MeshStandardMaterial({ color: '#e2d9c4', metalness: 0.85, roughness: 0.22 });
  const tip = new THREE.Mesh(new THREE.ConeGeometry(0.066, 0.22, 14), tipMat);
  tip.rotation.z = -Math.PI / 2; tip.position.x = 0.50;
  tip.castShadow = true;
  // emplumado (fletching) — 2 lâminas cruzadas + 1 alongada
  const featherMat = new THREE.MeshStandardMaterial({ color: '#fff3d6', roughness: 0.5, side: THREE.DoubleSide });
  const featherGeo = new THREE.PlaneGeometry(0.22, 0.115);
  const feather1 = new THREE.Mesh(featherGeo, featherMat);
  feather1.position.set(-0.33, 0, 0); feather1.rotation.z = 0.42;
  const feather2 = new THREE.Mesh(featherGeo, featherMat);
  feather2.position.set(-0.33, 0, 0); feather2.rotation.x = Math.PI / 2; feather2.rotation.y = 0.42;
  const feather3 = new THREE.Mesh(featherGeo, featherMat);
  feather3.position.set(-0.33, 0, 0); feather3.rotation.z = -0.42;
  // âncora escura — a "cola" da flecha
  const nockMat = new THREE.MeshStandardMaterial({ color: '#2a1704', roughness: 0.7 });
  const nock = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.034, 0.09, 10), nockMat);
  nock.rotation.z = -Math.PI / 2; nock.position.x = -0.47;
  arrowGroup.add(shaft, tip, feather1, feather2, feather3, nock);

  const prog = THREE.MathUtils.clamp((t - startSec) / flight, 0, 1);
  const landed = t >= endSec; // impacto
  const landP = landed ? Math.min(1, (t - endSec) / 1.1) : 0;

  // trajeto visível (origem → alvo) — pontos pontilhados para dar leitura de voo
  if (!landed) {
    const dotGeo = new THREE.SphereGeometry(0.038, 7, 7);
    const arcPath = new THREE.Group();
    for (let i = 1; i <= 30; i++) {
      const p = i / 31;
      const d = Math.abs(p - prog);
      const op = d < 0.22 ? 0.82 - d * 0.9 : 0.30;
      const dotMat = new THREE.MeshBasicMaterial({ color: '#ffc255', transparent: true, opacity: op, blending: THREE.AdditiveBlending, depthWrite: false });
      const dot = new THREE.Mesh(dotGeo, dotMat);
      dot.position.copy(arcPoint(p));
      arcPath.add(dot);
    }
    g.add(arcPath);
  }

  if (!landed) {
    // voo: flecha acompanha o arco; orientação pela direção do voo lançado
    const pos = arcPoint(prog);
    arrowGroup.position.copy(pos);
    arrowGroup.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), launchDir);
  } else {
    // EMBUTIDA: ponto final da trajetória; cauda cai pela gravidade (leve inclinação)
    const pos = arcPoint(1);
    arrowGroup.position.copy(pos);
    arrowGroup.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), launchDir);
    arrowGroup.rotateX(0.10 * landP);
  }
  g.add(arrowGroup);
}

// --- Criatura (investidor) ----------------------------------------------------// --- Criatura (investidor) ----------------------------------------------------// --- Criatura (investidor) ----------------------------------------------------
// --- Criatura (investidor) ----------------------------------------------------// --- Criatura (investidor) ----------------------------------------------------// --- Criatura (investidor) ----------------------------------------------------
function buildCreatureBeast(g: THREE.Group, spec: ScenePropSpec, shotTimeSec: number): void {
  const t = shotTimeSec;
  const approachEnd = typeof spec.approachEndSec === 'number' ? spec.approachEndSec : 4.2;
  const startOffset = typeof spec.approachStartOffset === 'number' ? spec.approachStartOffset : 2.9;
  const prepSec = typeof spec.prepSec === 'number' ? spec.prepSec : 6.15;
  const lungeSec = typeof spec.lungeSec === 'number' ? spec.lungeSec : 6.9;
  const lungeExt = typeof spec.lungeExt === 'number' ? spec.lungeExt : 0.30;

  const bodyG = new THREE.Group();
  // materiais — pele escura e opaca, olhar nítido
  const furMat = new THREE.MeshStandardMaterial({ color: '#452719', roughness: 0.72 });
  const furDark = new THREE.MeshStandardMaterial({ color: '#1f1107', roughness: 0.86 });
  const bellyMat = new THREE.MeshStandardMaterial({ color: '#57412c', roughness: 0.80 });
  const hornMat = new THREE.MeshStandardMaterial({ color: '#e8e0cc', roughness: 0.32 });

  // aproximação (da posição inicial para a âncora) — etapa de caminhada
  const approachP = THREE.MathUtils.clamp(t / approachEnd, 0, 1);
  const approachEase = approachP * approachP * (3 - 2 * approachP); // smoothstep
  const startDist = startOffset * (1 - approachEase);

  // janelas de pose — walk → prepare → lunge → HOLD (contato) → recover → rest
  const prepDur = Math.max(0.05, lungeSec - prepSec);
  const LUNGE_DUR = 0.24;
  const HOLD_DUR = 0.30;
  const RECOVER_DUR = 0.72;
  const lungeEnd = lungeSec + LUNGE_DUR;
  const holdEnd = lungeEnd + HOLD_DUR;
  const recoverEnd = holdEnd + RECOVER_DUR;
  const isPreparing = t >= prepSec && t < lungeSec;
  const isLunging = t >= lungeSec && t < lungeEnd;
  const isHolding = t >= lungeEnd && t < holdEnd;
  const isRecovering = t >= holdEnd && t < recoverEnd;

  // ============ CORPO ============
  // corpo — longo e baixo, com dorso muscular (silhueta perigosa)
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.60, 22, 16), furMat);
  body.scale.set(1.58, 0.80, 0.60);
  body.castShadow = true;
  bodyG.add(body);

  // musculoso do pescoço/ombro
  const hump = new THREE.Mesh(new THREE.SphereGeometry(0.34, 14, 10), furMat);
  hump.scale.set(1.30, 0.94, 0.95);
  hump.position.set(0.36, 0.36, 0);
  hump.castShadow = true;
  bodyG.add(hump);

  // abdômen/placa inferior (topo levemente claríssimo)
  const belly = new THREE.Mesh(new THREE.SphereGeometry(0.50, 18, 12), bellyMat);
  belly.scale.set(1.36, 0.50, 0.60);
  belly.position.set(-0.02, -0.29, 0);
  bodyG.add(belly);

  // dorso — espinhos alongados, mais altos perto do pescoço (silhueta ameaçadora)
  for (let i = 0; i < 6; i++) {
    const h = 0.50 - i * 0.052;
    const spike = new THREE.Mesh(new THREE.ConeGeometry(0.105 - i * 0.011, h, 8), furDark);
    spike.position.set(0.42 - i * 0.27, 0.55, 0);
    spike.rotation.z = 0.34;
    spike.castShadow = true;
    bodyG.add(spike);
  }

  // pernas (4) — coxa e bota, compridas
  const legR = 0.105;
  const legLen = 0.62;
  const legPositions: Array<[number, number]> = [[0.52, 0.38], [0.52, -0.38], [-0.44, 0.38], [-0.44, -0.38]];
  const legs: THREE.Mesh[] = [];
  for (let i = 0; i < 4; i++) {
    const [lx, lz] = legPositions[i];
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(legR, legR * 0.80, legLen, 12), furDark);
    leg.position.set(lx, -0.33, lz);
    leg.castShadow = true;
    // unhas — cones afiados na extremidade inferior de cada perna
    const claw = new THREE.Mesh(new THREE.ConeGeometry(0.058, 0.22, 8), hornMat);
    claw.position.set(0, -legLen / 2 - 0.07, 0);
    claw.rotation.x = Math.PI; // cone aponta para baixo
    leg.add(claw);
    legs.push(leg);
    bodyG.add(leg);
  }

  // pescoço — grosso, longo e deliberadamente inclinado (leitura da cabeça)
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.20, 0.31, 0.68, 14), furMat);
  neck.position.set(0.70, 0.42, 0);
  neck.rotation.z = -0.60;
  neck.castShadow = true;
  bodyG.add(neck);

  // cabeça — skullalongado, focinho esguio, 3 dentes de crista, 2 chifres grandes,
  // dentes de mandíbula, olhos brilhantes
  const head = new THREE.Group();
  head.position.set(1.02, 0.58, 0);

  const skull = new THREE.Mesh(new THREE.SphereGeometry(0.28, 18, 14), furMat);
  skull.scale.set(1.28, 1.02, 0.96);
  skull.castShadow = true;
  head.add(skull);

  // crista frontal — 3 dentes perfilados na coroa
  for (let i = 0; i < 3; i++) {
    const crest = new THREE.Mesh(new THREE.ConeGeometry(0.072 - i * 0.012, 0.40 - i * 0.07, 8), furDark);
    crest.position.set(0.16 - i * 0.20, 0.27 - i * 0.012, 0);
    crest.rotation.z = 0.44 + i * 0.10;
    crest.castShadow = true;
    head.add(crest);
  }

  // chifres — dois grandes, curvos para trás
  for (const side of [-1, 1]) {
    const horn = new THREE.Mesh(new THREE.ConeGeometry(0.075, 0.48, 10), hornMat);
    horn.position.set(-0.12, 0.29, 0.18 * side);
    horn.rotation.x = side * 0.55;
    horn.rotation.z = 0.72;
    horn.castShadow = true;
    head.add(horn);
  }

  // focinho alongado
  const muzzle = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.22, 0.27), furDark);
  muzzle.position.set(0.40, -0.08, 0);
  muzzle.castShadow = true;
  head.add(muzzle);

  // mandíbula — placa inferior estendida
  const jaw = new THREE.Mesh(new THREE.BoxGeometry(0.40, 0.12, 0.24), bellyMat);
  jaw.position.set(0.38, -0.27, 0);
  jaw.rotation.z = 0.06;
  jaw.castShadow = true;
  head.add(jaw);

  // olhos — brilho ameaçador (visíveis dos dois lados do crânio)
  const eyeMat = new THREE.MeshStandardMaterial({ color: '#180a06', emissive: '#ff5a1f', emissiveIntensity: 3.4, roughness: 0.35 });
  const eyeGeo = new THREE.SphereGeometry(0.095, 14, 10);
  const eyeL = new THREE.Mesh(eyeGeo, eyeMat); eyeL.position.set(0.17, 0.18, 0.22);
  const eyeR = new THREE.Mesh(eyeGeo, eyeMat); eyeR.position.set(0.17, 0.18, -0.22);
  head.add(eyeL, eyeR);

  // presas — 2 grandes, afiadas e anguladas
  const toothMat = new THREE.MeshStandardMaterial({ color: '#f0ead8', roughness: 0.30 });
  for (const side of [-1, 1]) {
    const tusk = new THREE.Mesh(new THREE.ConeGeometry(0.062, 0.30, 8), toothMat);
    tusk.position.set(0.54, -0.20, 0.14 * side);
    tusk.rotation.z = -Math.PI / 2 - 0.30;
    tusk.castShadow = true;
    head.add(tusk);
    // dente inferior de mandíbula
    const fang = new THREE.Mesh(new THREE.ConeGeometry(0.040, 0.13, 6), toothMat);
    fang.position.set(0.50, -0.35, 0.10 * side);
    fang.castShadow = true;
    head.add(fang);
  }

  bodyG.add(head);

  // cauda — escavada atrás do corpo, ponta visível na silhueta
  const tail = new THREE.Mesh(new THREE.ConeGeometry(0.135, 0.78, 8), furMat);
  tail.position.set(-1.02, 0.46, 0);
  tail.rotation.z = 1.58;
  tail.rotation.y = 1.25;
  tail.castShadow = true;
  bodyG.add(tail);
  // ponta da cauda — linha escura de afiamento
  const tailTip = new THREE.Mesh(new THREE.ConeGeometry(0.052, 0.30, 8), furDark);
  tailTip.position.set(0, 0.50, 0);
  tail.add(tailTip);
  tailTip.rotation.x = 0;
  tailTip.rotation.z = 0;

  // ---- Postura e animação ------------------------------------------------------
  const walkPhase = t * 7.4;
  const breathe = Math.sin(t * 2.6) * 0.035;
  let crouch = 0;
  let lunge = 0;
  let bodyPitch = 0;
  let tailCurl = 0;

  if (t < prepSec) {
    // caminhando (etapa de aproximação): pernas trotando, corpo balança
    for (let i = 0; i < 4; i++) {
      legs[i].rotation.x = Math.sin(walkPhase + (i % 2 === 0 ? 0 : Math.PI) + (i < 2 ? 0.4 : 0)) * 0.55;
      legs[i].position.y = -0.33 + Math.max(0, Math.sin(walkPhase + (i % 2 === 0 ? 0 : Math.PI))) * 0.09;
      legs[i].scale.y = 1;
    }
    bodyPitch = Math.sin(walkPhase) * 0.05;
    bodyG.position.y = 0.62 + Math.abs(Math.sin(walkPhase)) * 0.06;
    head.position.y = 0.58;
    head.rotation.z = 0;
    head.position.x = 1.02;
    tail.rotation.z = 1.58 + Math.sin(t * 5.0) * 0.12;
  } else if (isPreparing) {
    // preparação: corpo abaixa, cabeça desce, cauda se enrosca, patas ficam travadas
    const u = THREE.MathUtils.clamp((t - prepSec) / prepDur, 0, 1);
    crouch = u;
    bodyG.position.y = 0.62 - 0.31 * crouch;
    bodyPitch = 0.30 * crouch;
    head.position.y = 0.58 - 0.26 * crouch;
    head.position.x = 1.02 + 0.22 * crouch;
    head.rotation.z = -0.50 * crouch;
    tail.rotation.z = 1.58 + 0.62 * crouch;
    tailCurl = 0.62 * crouch;
    for (let i = 0; i < 4; i++) { legs[i].rotation.x = 0; legs[i].position.y = -0.33 + 0.07 * crouch; legs[i].scale.y = 1 - 0.14 * crouch; }
  } else if (isLunging) {
    // investida (0.24s): corpo avança, cabeça estende até o tronco do viajante
    const u = THREE.MathUtils.clamp((t - lungeSec) / LUNGE_DUR, 0, 1);
    lunge = u;
    crouch = 1 - u * 0.30;
    bodyG.position.y = 0.62 - 0.31 * crouch + lunge * 0.07;
    bodyPitch = 0.40;
    head.position.y = 0.58 - 0.36 * u;
    head.position.x = 1.02 + 0.24 * u;
    head.rotation.z = -0.66 * u;
    tail.rotation.z = 1.58 - 0.62 * u;
    tailCurl = -0.62 * u;
    legs[0].rotation.x = -0.78 * u; legs[0].position.y = -0.33 + 0.08 * u;
    legs[1].rotation.x = -0.62 * u; legs[1].position.y = -0.33 + 0.06 * u;
    legs[2].rotation.x = 0.40 * u;
    legs[3].rotation.x = 0.40 * u;
  } else if (isHolding) {
    // contato: cabeça/muzal apoia-se no tronco do viajante — extensão plena e travada
    lunge = 1;
    crouch = 0.70;
    bodyG.position.y = 0.62 - 0.31 * crouch + 0.07;
    bodyPitch = 0.40;
    head.position.y = 0.58 - 0.36;
    head.position.x = 1.02 + 0.24;
    head.rotation.z = -0.66;
    tail.rotation.z = 1.58 - 0.62;
    tailCurl = -0.62;
    legs[0].rotation.x = -0.78; legs[0].position.y = -0.33 + 0.08;
    legs[1].rotation.x = -0.62; legs[1].position.y = -0.33 + 0.06;
    legs[2].rotation.x = 0.40;
    legs[3].rotation.x = 0.40;
  } else if (isRecovering) {
    // recuperação: corpo e cabeça voltam à postura de descanso (contato solto)
    const u = THREE.MathUtils.clamp((t - holdEnd) / RECOVER_DUR, 0, 1);
    const e = 1 - (1 - u) * (1 - u);
    bodyG.position.y = 0.62 - 0.15 * (1 - e) + breathe;
    bodyPitch = 0.40 - 0.38 * e;
    head.position.y = 0.58 - 0.36 * (1 - e);
    head.position.x = 1.02 + 0.24 * (1 - e);
    head.rotation.z = -0.66 * (1 - e);
    tail.rotation.z = (1.58 - 0.62) + 0.62 * e;
    tailCurl = -0.62 * (1 - e);
    for (let i = 0; i < 4; i++) { legs[i].rotation.x = 0; legs[i].position.y = -0.33; legs[i].scale.y = 1.0; }
  } else {
    // repouso próximo ao herói (final)
    bodyG.position.y = 0.62 + breathe;
    bodyPitch = 0.02 + Math.sin(t * 1.9) * 0.012;
    head.position.y = 0.58;
    head.position.x = 1.02;
    head.rotation.z = 0;
    tail.rotation.z = 1.58 + Math.sin(t * 4.4) * 0.10;
    for (let i = 0; i < 4; i++) { legs[i].rotation.x = 0; legs[i].position.y = -0.33; legs[i].scale.y = 1.0; }
  }

  // posição do corpo: avança (-x) durante a aproximação; na investida ganha o impulso
  // e SEGURA o contato (hold) antes de recuar suavemente na recuperação
  let xOffset = -startDist;
  if (isLunging) xOffset = -startDist + lungeExt * lunge;
  if (isHolding) xOffset = -startDist + lungeExt;
  if (isRecovering) xOffset = -startDist + lungeExt * (1 - THREE.MathUtils.clamp((t - holdEnd) / RECOVER_DUR, 0, 1));
  if (t >= recoverEnd) xOffset = 0;

  bodyG.position.set(xOffset, bodyG.position.y, 0);
  bodyG.rotation.z = bodyPitch;
  bodyG.rotation.x = 0.0;

  // sombra de contato (achatada sob a criatura)
  const shadow = new THREE.Mesh(
    new THREE.CircleGeometry(0.85, 20),
    new THREE.MeshBasicMaterial({ color: '#000000', transparent: true, opacity: 0.24, depthWrite: false })
  );
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.set(xOffset, 0.02, 0);
  shadow.scale.set(1.70, 1.05, 1);
  g.add(shadow);
  g.add(bodyG);
}

export function buildSceneProp(
  spec: ScenePropSpec,
  shotTimeSec: number,
  fps: number,
  skipPlacement = false
): THREE.Group {
  const g = new THREE.Group();
  const trig = spec.triggerSec ?? 0;
  const dt = shotTimeSec - trig;
  const goldMat = new THREE.MeshStandardMaterial({ color: '#facc15', roughness: 0.18, metalness: 0.88 });
  const cheeseMat = new THREE.MeshStandardMaterial({ color: spec.color || '#f59e0b', roughness: 0.45 });
  const woodMat = new THREE.MeshStandardMaterial({ color: '#8b5a2b', roughness: 0.58 });
  // v10.17.1: `sc` declarado ANTES do switch — cases (custom_3d) precisam escrever nele.
  // Estava depois: atribuição no case dava TDZ ReferenceError ('Cannot access sc before
  // initialization') e derrubava o render no frame 1 (run 48123242980)!
  let sc = spec.scale ?? 1;

  switch (spec.type) {
    case 'cheese_wheel': {
      const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.55, 0.34, 28), cheeseMat);
      wheel.rotation.x = Math.PI / 2;
      wheel.position.y = 0.55;
      wheel.castShadow = true;
      const rim = new THREE.Mesh(new THREE.CylinderGeometry(0.46, 0.46, 0.35, 24), new THREE.MeshStandardMaterial({ color: '#fde047', roughness: 0.6 }));
      rim.rotation.x = Math.PI / 2;
      rim.position.y = 0.55;
      g.add(wheel, rim);
      if (spec.animate === 'roll_x') {
        wheel.rotation.y = shotTimeSec * 4.5;
      }
      break;
    }
    case 'mallet': {
      // v10.24: orientar a GEOMETRIA do martelo ao longo do eixo −y do grupo —
      // o martelo estende a partir da mão (grip) ao longo do antebraço —
      // attachPropToHand zera rotation.y do prop, então só a geometria pode alinhar.
      const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.04, 0.55, 12), woodMat);
      handle.position.y = -0.28;                       // cabo para baixo a partir da mão
      const head = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.32, 16), new THREE.MeshStandardMaterial({ color: '#475569', metalness: 0.6, roughness: 0.35 }));
      head.rotation.z = Math.PI / 2;                   // cabeça ao lado do cabo (eixo → x)
      head.position.y = -0.55;                          // cabeça na ponta do cabo
      g.add(handle, head);
      if (spec.animate === 'hammer_hit') {
        g.rotation.x = Math.max(0, Math.sin(shotTimeSec * 9.5)) * 0.75;
      }
      break;
    }
    case 'bow': {
      // Arqueiro: arco curvo em madeira com corda fina (geometria estendendo-se a
      // partir da mão do arquivo, local +z — a flecha viaja ao longo do aro).
      const bowMat = new THREE.MeshStandardMaterial({ color: '#6f4a2c', roughness: 0.62 });
      const stringMat = new THREE.MeshStandardMaterial({ color: '#e8e0d0', roughness: 0.55 });
      const arcCurve = new THREE.QuadraticBezierCurve3(
        new THREE.Vector3(0, 0.42, 0.05),
        new THREE.Vector3(0, 0, 0.30),
        new THREE.Vector3(0, -0.42, 0.05)
      );
      const stave = new THREE.Mesh(new THREE.TubeGeometry(arcCurve, 16, 0.026, 8, false), bowMat);
      stave.castShadow = true;
      // corda vertical entre os extremos do arco
      const stringMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.007, 0.007, 0.80, 6), stringMat);
      stringMesh.position.set(0, 0, 0.05);
      // descanso/dente para a flecha (junção pequeno na ponta superior)
      const sight = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.05, 0.10), bowMat);
      sight.position.set(0, 0.14, 0.10);
      g.add(stave, stringMesh, sight);
      break;
    }
    case 'vault_door': {
      const frame = new THREE.Mesh(new THREE.BoxGeometry(2.6, 3.2, 0.35), new THREE.MeshStandardMaterial({ color: '#334155', metalness: 0.6, roughness: 0.35 }));
      frame.position.set(0, 1.6, 0);
      g.add(frame);

      const pivot = new THREE.Group();
      pivot.position.set(-1.1, 1.55, 0.15);
      const door = new THREE.Mesh(new THREE.BoxGeometry(2.15, 2.85, 0.25), new THREE.MeshStandardMaterial({ color: '#64748b', metalness: 0.75, roughness: 0.28 }));
      door.position.set(1.075, 0, 0);
      door.castShadow = true;
      pivot.add(door);

      const wheel = new THREE.Mesh(new THREE.TorusGeometry(0.32, 0.05, 10, 24), goldMat);
      wheel.position.set(1.5, 0, 0.18);
      pivot.add(wheel);

      if (spec.animate === 'door_open') {
        const openP = THREE.MathUtils.clamp((shotTimeSec - trig) / 1.1, 0, 1);
        wheel.rotation.z = openP * Math.PI * 1.5;
        pivot.rotation.y = -openP * 1.35;
      }
      g.add(pivot);
      break;
    }
    case 'coin_stack': {
      for (let i = 0; i < 6; i++) {
        const coin = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.075, 22), goldMat);
        coin.position.y = 0.04 + i * 0.08;
        coin.castShadow = true;
        g.add(coin);
      }
      break;
    }
    case 'cash_bundle': {
      const billTex = getBillTexture();
      const greenSide = new THREE.MeshStandardMaterial({ color: '#15803d', roughness: 0.45 });
      const greenTop = new THREE.MeshStandardMaterial({ map: billTex, roughness: 0.45 });
      const billMats = [greenSide, greenSide, greenTop, greenSide, greenSide, greenSide];
      const strap = new THREE.MeshStandardMaterial({ color: '#fef08a', roughness: 0.35 });
      for (let i = 0; i < 3; i++) {
        const bill = new THREE.Mesh(new RoundedBoxGeometry(0.55, 0.12, 0.28, 3, 0.025), billMats);
        bill.position.y = 0.06 + i * 0.13;
        bill.rotation.y = (i % 2 === 0 ? 1 : -1) * 0.08;
        bill.castShadow = true;
        const band = new THREE.Mesh(new RoundedBoxGeometry(0.14, 0.128, 0.29, 2, 0.015), strap);
        band.position.copy(bill.position);
        band.rotation.copy(bill.rotation);
        g.add(bill, band);
      }
      break;
    }
    case 'gold_bar': {
      const bar = new THREE.Mesh(new RoundedBoxGeometry(0.55, 0.22, 0.28, 3, 0.035), goldMat);
      bar.position.y = 0.11;
      bar.castShadow = true;
      g.add(bar);
      break;
    }
    case 'briefcase': {
      const body = new THREE.Mesh(new RoundedBoxGeometry(0.68, 0.48, 0.2, 3, 0.035), new THREE.MeshStandardMaterial({ color: '#3b2416', roughness: 0.42 }));
      body.position.y = 0.24;
      body.castShadow = true;
      const handle = new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.022, 10, 18, Math.PI), goldMat);
      handle.position.set(0, 0.49, 0);
      g.add(body, handle);
      break;
    }
    case 'bread_loaf': {
      const loaf = new THREE.Mesh(new THREE.CapsuleGeometry(0.24, 0.38, 10, 16), new THREE.MeshStandardMaterial({ color: '#d97706', roughness: 0.7 }));
      loaf.rotation.z = Math.PI / 2;
      loaf.position.y = 0.24;
      loaf.castShadow = true;
      g.add(loaf);
      break;
    }
    case 'trophy': {
      const base = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.14, 0.32), new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.4 }));
      base.position.y = 0.07;
      const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.09, 0.24, 14), goldMat);
      stem.position.y = 0.24;
      const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.1, 0.32, 18), goldMat);
      cup.position.y = 0.5;
      g.add(base, stem, cup);
      break;
    }
    // v10.12: ANIMAIS desenháveis — histórias com protagonista animal (ex.: Stubbs,
    // o gato prefeito de Talkeetna) NÃO podem ter o personagem trocado por objeto
    case 'cat_3d': {
      const furMat = new THREE.MeshStandardMaterial({ color: spec.color || '#e8973f', roughness: 0.6 });
      const body = new THREE.Mesh(new THREE.CapsuleGeometry(0.16, 0.3, 6, 14), furMat);
      body.rotation.z = Math.PI / 2;
      body.position.y = 0.26;
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.155, 18, 14), furMat);
      head.position.set(0.26, 0.5, 0);
      const earGeo = new THREE.ConeGeometry(0.06, 0.12, 10);
      const earL = new THREE.Mesh(earGeo, furMat);
      earL.position.set(0.28, 0.63, -0.09);
      const earR = new THREE.Mesh(earGeo, furMat);
      earR.position.set(0.28, 0.63, 0.09);
      const eyeMat = new THREE.MeshStandardMaterial({ color: '#111827', roughness: 0.3 });
      const eyeGeo = new THREE.SphereGeometry(0.022, 8, 8);
      const eyeL = new THREE.Mesh(eyeGeo, eyeMat);
      eyeL.position.set(0.4, 0.53, -0.06);
      const eyeR = new THREE.Mesh(eyeGeo, eyeMat);
      eyeR.position.set(0.4, 0.53, 0.06);
      const tail = new THREE.Mesh(new THREE.CapsuleGeometry(0.035, 0.3, 6, 10), furMat);
      tail.position.set(-0.3, 0.34, 0);
      tail.rotation.z = 0.8;
      g.add(body, head, earL, earR, eyeL, eyeR, tail);
      break;
    }
    case 'dog_3d': {
      const furMat = new THREE.MeshStandardMaterial({ color: spec.color || '#a4713f', roughness: 0.65 });
      const body = new THREE.Mesh(new THREE.CapsuleGeometry(0.19, 0.34, 6, 14), furMat);
      body.rotation.z = Math.PI / 2;
      body.position.y = 0.3;
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.17, 18, 14), furMat);
      head.position.set(0.3, 0.52, 0);
      const snout = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.09, 0.16), furMat);
      snout.position.set(0.45, 0.48, 0);
      const earGeo = new THREE.BoxGeometry(0.05, 0.16, 0.1);
      const earL = new THREE.Mesh(earGeo, furMat);
      earL.position.set(0.28, 0.63, -0.12);
      earL.rotation.x = 0.3;
      const earR = new THREE.Mesh(earGeo, furMat);
      earR.position.set(0.28, 0.63, 0.12);
      earR.rotation.x = -0.3;
      const eyeMat = new THREE.MeshStandardMaterial({ color: '#111827', roughness: 0.3 });
      const eyeGeo = new THREE.SphereGeometry(0.024, 8, 8);
      const eyeL = new THREE.Mesh(eyeGeo, eyeMat);
      eyeL.position.set(0.42, 0.55, -0.07);
      const eyeR = new THREE.Mesh(eyeGeo, eyeMat);
      eyeR.position.set(0.42, 0.55, 0.07);
      const tail = new THREE.Mesh(new THREE.CapsuleGeometry(0.04, 0.18, 6, 10), furMat);
      tail.position.set(-0.36, 0.44, 0);
      tail.rotation.z = 0.6;
      g.add(body, head, snout, earL, earR, eyeL, eyeR, tail);
      break;
    }
    // v10.15: OBJETO ÚNICO paramétrico — forma × acabamento × etiqueta gravada.
    // Dá identidade visual própria a cada história (urna do Haji Ali, obelisco,
    // placa com nome) sem virar 'mais do mesmo' do catálogo genérico.
    case 'custom_3d': {
      // v10.22 item 1: ARQUÉTIPOS COMPOSTOS (liquid_wave/giant_barrel/collapsible_
      // building/quadruped_animal/wheeled_carriage) — bem proporcionados e animados,
      // parametrizados por cor/escala; ANTES das primitivas soltas do LLM.
      if (spec.shape && ARCHETYPE_SHAPES.has(spec.shape)) {
        if (spec.shape === 'liquid_wave') buildLiquidWave(g, spec, shotTimeSec);
        else if (spec.shape === 'giant_barrel') buildGiantBarrel(g, spec, shotTimeSec);
        else if (spec.shape === 'collapsible_building') buildCollapsibleBuilding(g, spec, shotTimeSec);
        else if (spec.shape === 'quadruped_animal') buildQuadrupedAnimal(g, spec);
        else if (spec.shape === 'wood_bridge') buildWoodBridge(g, spec, shotTimeSec);
        else if (spec.shape === 'medieval_tower') buildMedievalTower(g, spec, shotTimeSec);
        else if (spec.shape === 'campfire') buildCampfire(g, spec, shotTimeSec);
        else if (spec.shape === 'anvil_forge') buildForge(g, spec, shotTimeSec);
        else if (spec.shape === 'heavy_gate') buildHeavyGate(g, spec, shotTimeSec);
        else if (spec.shape === 'training_arrow') buildTrainingArrow(g, spec, shotTimeSec);
        else if (spec.shape === 'training_target') buildTrainingTarget(g, spec, shotTimeSec);
        else if (spec.shape === 'creature_beast') buildCreatureBeast(g, spec, shotTimeSec);
        else buildWheeledCarriage(g, spec, shotTimeSec);
        if (spec.label) {
          const lblTex = makeLabelTexture(spec.label);
          const sign = new THREE.Mesh(
            new THREE.PlaneGeometry(0.5, 0.13),
            new THREE.MeshBasicMaterial({ map: lblTex, transparent: false })
          );
          sign.position.set(0, 0.12, 0.34);
          g.add(sign);
        }
        sc = Math.min(1.8, Math.max(0.6, spec.scale ?? 1));
        break;
      }
      // v10.23 item 2: SILHUETAS COMPOSTAS reconhecíveis (navio/tesoura/canhão) —
      // antes shapes desconhecidos viravam pilar/placa cinza com etiqueta
      const silKey = String(spec.shape || '').toLowerCase();
      if (SILHOUETTE_BUILDERS[silKey]) {
        SILHOUETTE_BUILDERS[silKey](g, spec);
        if (spec.label) {
          const lblTex = makeLabelTexture(spec.label);
          const sign = new THREE.Mesh(
            new THREE.PlaneGeometry(0.5, 0.13),
            new THREE.MeshBasicMaterial({ map: lblTex, transparent: false })
          );
          sign.position.set(0, 0.12, 0.34);
          g.add(sign);
        }
        sc = Math.min(1.8, Math.max(0.6, spec.scale ?? 1));
        break;
      }
      // v10.19 item 2: composição por PRIMITIVAS (`parts`) — o objeto real da
      // história vira geometry leve articulada; placa opcional com etiqueta.
      if (spec.parts && spec.parts.length > 0) {
        buildCustomPartsMeshes(g, spec.parts.slice(0, 12));
        if (spec.label) {
          const lblTex = makeLabelTexture(spec.label);
          const sign = new THREE.Mesh(
            new THREE.PlaneGeometry(0.5, 0.13),
            new THREE.MeshBasicMaterial({ map: lblTex, transparent: false })
          );
          sign.position.set(0, 0.12, 0.34);
          g.add(sign);
        }
        sc = Math.min(1.8, Math.max(0.6, spec.scale ?? 1));
        break;
      }
      const finishes: Record<string, THREE.MeshStandardMaterialParameters> = {
        gold: { color: '#facc15', roughness: 0.18, metalness: 0.88 },
        silver: { color: '#cbd5e1', roughness: 0.22, metalness: 0.85 },
        marble: { color: '#e5e7eb', roughness: 0.35, metalness: 0.05 },
        bronze: { color: '#b45309', roughness: 0.5, metalness: 0.6 },
        neon: { color: '#22d3ee', roughness: 0.3, emissive: '#22d3ee', emissiveIntensity: 0.75 },
      };
      const fMat = new THREE.MeshStandardMaterial(finishes[spec.finish || 'marble'] || finishes.marble);
      const darkMat = new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.5 });
      const shape = spec.shape || 'monument';
      const plinth = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.16, 0.7), darkMat);
      plinth.position.y = 0.08;
      g.add(plinth);
      if (shape === 'obelisk' || shape === 'monument') {
        const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.16, 1.5, 4), fMat);
        shaft.position.y = 0.95;
        shaft.rotation.y = Math.PI / 4;
        const tip = new THREE.Mesh(new THREE.ConeGeometry(0.13, 0.22, 4), fMat);
        tip.position.y = 1.8;
        tip.rotation.y = Math.PI / 4;
        g.add(shaft, tip);
      } else if (shape === 'column') {
        const col = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.17, 1.5, 18), fMat);
        col.position.y = 0.9;
        const cap = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.1, 0.42), fMat);
        cap.position.y = 1.7;
        g.add(col, cap);
      } else if (shape === 'statue') {
        const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.2, 0.5, 6, 14), fMat);
        torso.position.y = 0.75;
        const head = new THREE.Mesh(new THREE.SphereGeometry(0.16, 16, 12), fMat);
        head.position.y = 1.25;
        const armL = new THREE.Mesh(new THREE.CapsuleGeometry(0.05, 0.4, 4, 8), fMat);
        armL.position.set(-0.24, 0.85, 0);
        armL.rotation.z = 0.5;
        const armR = new THREE.Mesh(new THREE.CapsuleGeometry(0.05, 0.4, 4, 8), fMat);
        armR.position.set(0.24, 0.85, 0);
        armR.rotation.z = -0.5;
        g.add(torso, head, armL, armR);
      } else if (shape === 'urn') {
        const bodyU = new THREE.Mesh(new THREE.SphereGeometry(0.32, 20, 16), fMat);
        bodyU.position.y = 0.62;
        bodyU.scale.y = 1.15;
        const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.18, 0.2, 16), fMat);
        neck.position.y = 1.02;
        const lid = new THREE.Mesh(new THREE.SphereGeometry(0.13, 14, 10), fMat);
        lid.position.y = 1.18;
        const handleGeo = new THREE.TorusGeometry(0.1, 0.02, 8, 14, Math.PI);
        const hL = new THREE.Mesh(handleGeo, fMat);
        hL.position.set(-0.3, 0.72, 0);
        hL.rotation.z = Math.PI / 2;
        const hR = new THREE.Mesh(handleGeo, fMat);
        hR.position.set(0.3, 0.72, 0);
        hR.rotation.z = Math.PI / 2;
        g.add(bodyU, neck, lid, hL, hR);
      } else if (shape === 'tower') {
        const b1 = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.6, 0.44), fMat);
        b1.position.y = 0.45;
        const b2 = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.6, 0.34), fMat);
        b2.position.y = 1.05;
        const b3 = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.5, 0.24), fMat);
        b3.position.y = 1.6;
        const spire = new THREE.Mesh(new THREE.ConeGeometry(0.17, 0.4, 10), fMat);
        spire.position.y = 2.05;
        g.add(b1, b2, b3, spire);
      } else if (shape === 'arch') {
        const colGeo = new THREE.CylinderGeometry(0.12, 0.14, 1.3, 14);
        const cL = new THREE.Mesh(colGeo, fMat);
        cL.position.set(-0.34, 0.8, 0);
        const cR = new THREE.Mesh(colGeo, fMat);
        cR.position.set(0.34, 0.8, 0);
        const arc = new THREE.Mesh(new THREE.TorusGeometry(0.34, 0.09, 10, 20, Math.PI), fMat);
        arc.position.y = 1.45;
        g.add(cL, cR, arc);
      } else {
        // 'plaque' e qualquer valor desconhecido
        const slab = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.6, 0.08), fMat);
        slab.position.y = 0.85;
        slab.rotation.x = -0.12;
        g.add(slab);
      }
      if (spec.label) {
        const lblTex = makeLabelTexture(spec.label);
        const sign = new THREE.Mesh(
          new THREE.PlaneGeometry(0.56, 0.14),
          new THREE.MeshBasicMaterial({ map: lblTex, transparent: false })
        );
        sign.position.set(0, 0.3, 0.36);
        g.add(sign);
      }
      // v10.16: escala do custom_3d via `sc` (antes era setada aqui e SOBRESCRITA
      // pelo g.scale.setScalar(sc) do fim da função — bug latente da v10.15)
      sc = Math.min(1.8, Math.max(0.6, spec.scale ?? 1));
      break;
    }
    case 'hourglass': {
      const glassMat = new THREE.MeshStandardMaterial({ color: '#bae6fd', roughness: 0.15, transparent: true, opacity: 0.75 });
      const topC = new THREE.Mesh(new THREE.ConeGeometry(0.24, 0.34, 16), glassMat);
      topC.rotation.x = Math.PI;
      topC.position.y = 0.52;
      const botC = new THREE.Mesh(new THREE.ConeGeometry(0.24, 0.34, 16), glassMat);
      botC.position.y = 0.18;
      g.add(topC, botC);
      break;
    }
    case 'globe': {
      const stand = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.24, 0.12, 18), woodMat);
      stand.position.y = 0.06;
      const arc = new THREE.Mesh(new THREE.TorusGeometry(0.41, 0.024, 10, 24, Math.PI), goldMat);
      arc.rotation.z = -Math.PI / 2;
      arc.position.y = 0.52;
      const sphere = new THREE.Mesh(
        new THREE.SphereGeometry(0.36, 26, 22),
        new THREE.MeshStandardMaterial({ map: getGlobeTexture(), roughness: 0.32 })
      );
      sphere.position.y = 0.52;
      sphere.rotation.z = 0.22;
      sphere.rotation.y = shotTimeSec * 0.8;
      sphere.castShadow = true;
      g.add(stand, arc, sphere);
      break;
    }
    case 'contract_paper': {
      const sideMat = new THREE.MeshStandardMaterial({ color: '#e2e8f0', roughness: 0.8 });
      const topMat = new THREE.MeshStandardMaterial({ map: getContractTexture(), roughness: 0.72 });
      const paper = new THREE.Mesh(
        new THREE.BoxGeometry(0.55, 0.03, 0.72),
        [sideMat, sideMat, topMat, sideMat, sideMat, sideMat]
      );
      paper.position.y = 0.02;
      paper.castShadow = true;
      g.add(paper);
      break;
    }
    case 'stamp_seal': {
      const knob = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.11, 0.28, 16), new THREE.MeshStandardMaterial({ color: '#dc2626', roughness: 0.45 }));
      knob.position.y = 0.2;
      const pad = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.08, 0.24), new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.6 }));
      pad.position.y = 0.04;
      g.add(knob, pad);
      break;
    }
    case 'soda_can': {
      const canMat = new THREE.MeshStandardMaterial({ color: spec.color || '#1d4ed8', metalness: 0.45, roughness: 0.28 });
      const silver = new THREE.MeshStandardMaterial({ color: '#e2e8f0', metalness: 0.8, roughness: 0.2 });
      const stripe = new THREE.MeshStandardMaterial({ color: '#ef4444', roughness: 0.35 });
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.42, 22), canMat);
      body.position.y = 0.23;
      body.castShadow = true;
      const band = new THREE.Mesh(new THREE.CylinderGeometry(0.164, 0.164, 0.12, 22), stripe);
      band.position.y = 0.25;
      const topRim = new THREE.Mesh(new THREE.CylinderGeometry(0.145, 0.16, 0.04, 22), silver);
      topRim.position.y = 0.45;
      const botRim = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.14, 0.03, 22), silver);
      botRim.position.y = 0.015;
      g.add(body, band, topRim, botRim);
      break;
    }
    case 'submarine': {
      const hullMat = new THREE.MeshStandardMaterial({ color: spec.color || '#334155', metalness: 0.45, roughness: 0.4 });
      const accent = new THREE.MeshStandardMaterial({ color: '#facc15', roughness: 0.4 });
      const hull = new THREE.Mesh(new THREE.CapsuleGeometry(0.24, 0.78, 12, 20), hullMat);
      hull.rotation.z = Math.PI / 2;
      hull.position.y = 0.28;
      hull.castShadow = true;
      const tower = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.24, 0.16), hullMat);
      tower.position.set(0.05, 0.54, 0);
      const periscope = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.22, 10), accent);
      periscope.position.set(0.08, 0.72, 0);
      const prop = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.24, 0.05), accent);
      prop.position.set(-0.66, 0.28, 0);
      prop.rotation.x = shotTimeSec * 8;
      g.add(hull, tower, periscope, prop);
      break;
    }
    case 'ship': {
      const navyMat = new THREE.MeshStandardMaterial({ color: '#475569', metalness: 0.35, roughness: 0.5 });
      const deckMat = new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.6 });
      const hull = new THREE.Mesh(new THREE.BoxGeometry(1.3, 0.28, 0.42), navyMat);
      hull.position.y = 0.16;
      hull.castShadow = true;
      const deck = new THREE.Mesh(new THREE.BoxGeometry(1.05, 0.06, 0.36), deckMat);
      deck.position.y = 0.32;
      const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.35, 0.34, 0.26), navyMat);
      bridge.position.set(-0.15, 0.5, 0);
      const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.03, 0.35, 10), goldMat);
      mast.position.set(-0.15, 0.82, 0);
      const cannon = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.03, 0.28, 10), deckMat);
      cannon.rotation.z = -1.25;
      cannon.position.set(0.38, 0.4, 0);
      g.add(hull, deck, bridge, mast, cannon);
      break;
    }
    case 'treasure_chest': {
      const box = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.36, 0.44), woodMat);
      box.position.y = 0.18;
      box.castShadow = true;
      const lid = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.68, 16, 1, false, 0, Math.PI), woodMat);
      lid.rotation.z = Math.PI / 2;
      lid.position.y = 0.36;
      const lock = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.12, 0.06), goldMat);
      lock.position.set(0, 0.32, 0.23);
      g.add(box, lid, lock);
      break;
    }
    case 'document_scroll': {
      const paper = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.55, 16), new THREE.MeshStandardMaterial({ color: '#fef3c7', roughness: 0.75 }));
      paper.rotation.z = Math.PI / 2;
      paper.position.y = 0.09;
      paper.castShadow = true;
      const ribbon = new THREE.Mesh(new THREE.CylinderGeometry(0.076, 0.076, 0.08, 16), new THREE.MeshStandardMaterial({ color: '#dc2626', roughness: 0.5 }));
      ribbon.rotation.z = Math.PI / 2;
      ribbon.position.y = 0.09;
      g.add(paper, ribbon);
      break;
    }
    case 'car_3d': {
      const bodyMat = new THREE.MeshStandardMaterial({ color: spec.color || '#ef4444', roughness: 0.3, metalness: 0.25 });
      const wheelMat = new THREE.MeshStandardMaterial({ color: '#0f172a', roughness: 0.8 });
      const body = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.26, 0.48), bodyMat);
      body.position.y = 0.24;
      body.castShadow = true;
      const cabin = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.22, 0.42), new THREE.MeshStandardMaterial({ color: '#bae6fd', roughness: 0.2 }));
      cabin.position.set(-0.05, 0.46, 0);
      g.add(body, cabin);
      for (const wx of [-0.3, 0.3]) {
        for (const wz of [-0.24, 0.24]) {
          const w = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.07, 14), wheelMat);
          w.rotation.x = Math.PI / 2;
          w.position.set(wx, 0.11, wz);
          g.add(w);
        }
      }
      break;
    }
    case 'rocket': {
      const white = new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.3 });
      const red = new THREE.MeshStandardMaterial({ color: '#dc2626', roughness: 0.38 });
      const dark = new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.45 });
      const cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.34, 1.65, 20), white);
      cyl.position.y = 1.05;
      cyl.castShadow = true;
      const stripe = new THREE.Mesh(new THREE.CylinderGeometry(0.295, 0.295, 0.22, 20), red);
      stripe.position.y = 1.55;
      const windowGlass = new THREE.Mesh(new THREE.SphereGeometry(0.11, 14, 14), new THREE.MeshBasicMaterial({ color: '#38bdf8' }));
      windowGlass.position.set(0, 1.25, 0.26);
      const nose = new THREE.Mesh(new THREE.ConeGeometry(0.28, 0.58, 20), red);
      nose.position.y = 2.16;
      const nozzle = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.24, 0.22, 16), dark);
      nozzle.position.y = 0.14;
      for (const ang of [0, Math.PI * 0.66, Math.PI * 1.33]) {
        const fin = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.5, 0.34), red);
        fin.position.set(Math.sin(ang) * 0.34, 0.36, Math.cos(ang) * 0.34);
        fin.rotation.y = ang;
        g.add(fin);
      }
      // Chama animada de lançamento!
      const flScale = 0.8 + Math.abs(Math.sin(shotTimeSec * 14)) * 0.5;
      const flame = new THREE.Mesh(new THREE.ConeGeometry(0.22, 0.65 * flScale, 12), new THREE.MeshBasicMaterial({ color: '#f97316' }));
      flame.rotation.x = Math.PI;
      flame.position.y = -0.18;
      g.add(cyl, stripe, windowGlass, nose, nozzle, flame);
      break;
    }
    case 'computer_3d': {
      const stand = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.08, 0.15, 10), new THREE.MeshStandardMaterial({ color: '#334155' }));
      stand.position.y = 0.08;
      const screen = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.56, 0.07), new THREE.MeshStandardMaterial({ color: '#0f172a' }));
      screen.position.y = 0.42;
      const glow = new THREE.Mesh(new THREE.BoxGeometry(0.76, 0.46, 0.08), new THREE.MeshBasicMaterial({ color: '#38bdf8' }));
      glow.position.y = 0.42;
      g.add(stand, screen, glow);
      break;
    }
    case 'red_button': {
      const base = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.12, 0.45), new THREE.MeshStandardMaterial({ color: '#334155' }));
      base.position.y = 0.06;
      const btn = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.16, 0.12, 18), new THREE.MeshStandardMaterial({ color: '#dc2626', roughness: 0.25 }));
      btn.position.y = 0.16;
      g.add(base, btn);
      break;
    }
    case 'bottle_3d': {
      const glass = new THREE.MeshStandardMaterial({
        color: spec.color || '#15803d',
        roughness: 0.08,
        metalness: 0.05,
      });
      const body = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.13, 0.42, 20), glass);
      body.position.y = 0.21;
      body.castShadow = true;
      const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.08, 0.2, 16), glass);
      neck.position.y = 0.50;
      const cap = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.052, 0.06, 14), goldMat);
      cap.position.y = 0.62;
      const label = new THREE.Mesh(new THREE.CylinderGeometry(0.125, 0.125, 0.18, 20), new THREE.MeshStandardMaterial({ color: '#fef3c7', roughness: 0.55 }));
      label.position.y = 0.23;
      g.add(body, neck, cap, label);
      break;
    }
    case 'flag_3d': {
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.03, 1.35, 10), goldMat);
      pole.position.y = 0.675;
      pole.castShadow = true;
      const cloth = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.38, 0.03), new THREE.MeshStandardMaterial({ color: spec.color || '#dc2626', roughness: 0.65 }));
      cloth.position.set(0.32, 1.12, 0);
      const stripe = new THREE.Mesh(new THREE.BoxGeometry(0.63, 0.09, 0.035), new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.65 }));
      stripe.position.set(0.32, 1.12, 0);
      g.add(pole, cloth, stripe);
      break;
    }
    case 'flower_3d': {
      // Tulipa / flor 3D vibrante (caule verde + folhas + cálice colorido!)
      const stemMat = new THREE.MeshStandardMaterial({ color: '#16a34a', roughness: 0.6 });
      const petalMat = new THREE.MeshStandardMaterial({ color: spec.color || '#ef4444', roughness: 0.4 });
      const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.04, 0.62, 12), stemMat);
      stem.position.y = 0.31;
      stem.castShadow = true;
      for (const side of [-1, 1]) {
        const leaf = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.07, 0.12), stemMat);
        leaf.position.set(side * 0.12, 0.24, 0);
        leaf.rotation.z = side * 0.45;
        g.add(leaf);
      }
      const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.11, 0.28, 16), petalMat);
      cup.position.y = 0.68;
      cup.castShadow = true;
      const tip = new THREE.Mesh(new THREE.SphereGeometry(0.13, 14, 12), new THREE.MeshStandardMaterial({ color: '#facc15', roughness: 0.35 }));
      tip.position.y = 0.78;
      g.add(stem, cup, tip);
      break;
    }
    case 'bulb_3d': {
      // Bulbo / cebola 3D murcha ou raiz rara
      const skinMat = new THREE.MeshStandardMaterial({ color: spec.color || '#d97706', roughness: 0.85 });
      const body = new THREE.Mesh(new THREE.SphereGeometry(0.2, 16, 14), skinMat);
      body.scale.set(1.0, 0.85, 1.0);
      body.position.y = 0.18;
      body.castShadow = true;
      const sprout = new THREE.Mesh(new THREE.ConeGeometry(0.06, 0.22, 10), new THREE.MeshStandardMaterial({ color: '#65a30d', roughness: 0.75 }));
      sprout.position.y = 0.42;
      g.add(body, sprout);
      break;
    }
    case 'mansion_3d': {
      // Mansão clássica em miniatura / palco (fachada branca, telhado vermelho, porta dourada, janelas!)
      const wall = new THREE.Mesh(new RoundedBoxGeometry(1.75, 1.05, 1.15, 3, 0.05), new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.62 }));
      wall.position.y = 0.525;
      wall.castShadow = true;
      const roof = new THREE.Mesh(new THREE.ConeGeometry(1.38, 0.62, 4), new THREE.MeshStandardMaterial({ color: '#b91c1c', roughness: 0.5 }));
      roof.rotation.y = Math.PI / 4;
      roof.position.y = 1.36;
      roof.castShadow = true;
      const door = new THREE.Mesh(new RoundedBoxGeometry(0.32, 0.52, 0.06, 2, 0.02), goldMat);
      door.position.set(0, 0.26, 0.58);
      for (const wx of [-0.52, 0.52]) {
        for (const wy of [0.35, 0.78]) {
          const win = new THREE.Mesh(new RoundedBoxGeometry(0.24, 0.22, 0.06, 2, 0.02), new THREE.MeshStandardMaterial({ color: '#38bdf8', roughness: 0.08,
 }));
          win.position.set(wx, wy, 0.58);
          g.add(win);
        }
      }
      g.add(wall, roof, door);
      break;
    }
    case 'chart_up':
    case 'chart_down': {
      const isUp = spec.type === 'chart_up';
      const board = new THREE.Mesh(new RoundedBoxGeometry(1.15, 0.85, 0.08, 3, 0.03), new THREE.MeshStandardMaterial({ color: '#0f172a', roughness: 0.35 }));
      board.position.y = 0.55;
      board.castShadow = true;
      const col = isUp ? '#22c55e' : '#ef4444';
      const arrowMat = new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.35, roughness: 0.3 });
      const shaft = new THREE.Mesh(new RoundedBoxGeometry(0.7, 0.11, 0.1, 2, 0.02), arrowMat);
      shaft.position.set(-0.04, 0.54, 0.02);
      shaft.rotation.z = isUp ? 0.52 : -0.52;
      const head = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.24, 14), arrowMat);
      head.position.set(0.26, isUp ? 0.72 : 0.36, 0.02);
      head.rotation.z = isUp ? -1.05 : -2.1;
      g.add(board, shaft, head);
      break;
    }
    case 'pastry_cake': {
      const sponge = new THREE.MeshStandardMaterial({ color: '#f472b6', roughness: 0.55 });
      const cream = new THREE.MeshStandardMaterial({ color: '#fffbeb', roughness: 0.35 });
      const base = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.28, 0.18, 20), sponge);
      base.position.y = 0.1;
      const top = new THREE.Mesh(new THREE.CylinderGeometry(0.27, 0.27, 0.06, 20), cream);
      top.position.y = 0.21;
      const berry = new THREE.Mesh(new THREE.SphereGeometry(0.06, 12, 12), new THREE.MeshStandardMaterial({ color: '#dc2626', roughness: 0.3 }));
      berry.position.y = 0.28;
      g.add(base, top, berry);
      break;
    }
    case 'newspaper': {
      const page = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.52, 0.03), new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.85 }));
      page.position.y = 0.26;
      const headline = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.1, 0.036), new THREE.MeshBasicMaterial({ color: '#111827' }));
      headline.position.set(0, 0.41, 0);
      g.add(page, headline);
      break;
    }
    case 'sword_shield': {
      const blade = new THREE.Mesh(new THREE.BoxGeometry(0.07, 0.65, 0.03), new THREE.MeshStandardMaterial({ color: '#cbd5e1', metalness: 0.75, roughness: 0.25 }));
      blade.position.set(0, 0.42, 0);
      const guard = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.05, 0.06), goldMat);
      guard.position.set(0, 0.12, 0);
      g.add(blade, guard);
      break;
    }
    case 'cannon_3d': {
      const iron = new THREE.MeshStandardMaterial({ color: '#1e293b', metalness: 0.7, roughness: 0.35 });
      const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.21, 0.95, 16), iron);
      barrel.rotation.z = Math.PI / 2 - 0.18;
      barrel.position.set(0.1, 0.44, 0);
      barrel.castShadow = true;
      for (const wz of [-0.24, 0.24]) {
        const wh = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.07, 16), woodMat);
        wh.rotation.x = Math.PI / 2;
        wh.position.set(-0.08, 0.22, wz);
        g.add(wh);
      }
      // Clarão do tiro pulsante
      const flashScale = Math.max(0.01, Math.sin(shotTimeSec * 9.0));
      const flash = new THREE.Mesh(new THREE.SphereGeometry(0.18 * flashScale, 10, 10), new THREE.MeshBasicMaterial({ color: '#fb923c' }));
      flash.position.set(0.62, 0.54, 0);
      g.add(barrel, flash);
      break;
    }
    case 'explosion_smoke': {
      const smokeMat = new THREE.MeshStandardMaterial({ color: '#94a3b8', roughness: 0.9 });
      const fireMat = new THREE.MeshBasicMaterial({ color: '#f97316' });
      const pulse = 0.88 + Math.sin(shotTimeSec * 8) * 0.18;
      for (const [px, py, pz, r, isFire] of [
        [0, 0.45, 0, 0.38, true],
        [-0.32, 0.65, 0.1, 0.32, false],
        [0.32, 0.62, -0.08, 0.34, false],
        [0.05, 0.88, 0.05, 0.29, false],
      ] as [number, number, number, number, boolean][]) {
        const puff = new THREE.Mesh(new THREE.SphereGeometry(r * pulse, 12, 10), isFire ? fireMat : smokeMat);
        puff.position.set(px, py, pz);
        g.add(puff);
      }
      break;
    }
    case 'warship_fleet': {
      const hullMat = new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.6 });
      const sailMat = new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.85 });
      for (const [sx, sz, scShip] of [[-0.95, -1.6, 0.9], [0.0, -2.4, 1.05], [1.05, -1.8, 0.85]]) {
        const ship = new THREE.Group();
        const hull = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.28, 0.36), hullMat);
        hull.position.y = 0.14;
        const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.72, 8), woodMat);
        mast.position.y = 0.56;
        const sail = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.42, 0.34), sailMat);
        sail.position.set(0.03, 0.58, 0);
        ship.add(hull, mast, sail);
        ship.position.set(sx, Math.sin(shotTimeSec * 3.5 + sx) * 0.06, sz);
        ship.scale.setScalar(scShip);
        g.add(ship);
      }
      break;
    }
    case 'crate_stack': {
      const darkCrate = new THREE.MeshStandardMaterial({ color: '#6b4226', roughness: 0.65 });
      for (const [cx, cy, cz, sx, sy, sz] of [
        [-0.24, 0.3, 0, 0.56, 0.6, 0.56],
        [0.34, 0.3, 0.05, 0.54, 0.6, 0.54],
        [-0.22, 0.9, 0.02, 0.54, 0.6, 0.54],
        [0.32, 0.88, -0.02, 0.52, 0.56, 0.52],
        [0.04, 1.48, 0, 0.58, 0.6, 0.58],
        [0.06, 2.06, 0.02, 0.5, 0.54, 0.5],
      ] as [number, number, number, number, number, number][]) {
        const box = new THREE.Mesh(new RoundedBoxGeometry(sx, sy, sz, 3, 0.035), (cy > 1.2 ? darkCrate : woodMat));
        box.position.set(cx, cy, cz);
        box.castShadow = true;
        g.add(box);
      }
      break;
    }
    case 'cheese_pile': {
      const rimMat = new THREE.MeshStandardMaterial({ color: '#fde047', roughness: 0.55 });
      for (const [wx, wy, wz, r] of [
        [-0.36, 0.34, 0, 0.36],
        [0.36, 0.34, 0.04, 0.36],
        [0.0, 0.34, -0.32, 0.36],
        [-0.18, 0.96, -0.1, 0.34],
        [0.24, 0.96, -0.08, 0.34],
        [0.02, 1.56, -0.08, 0.32],
      ] as [number, number, number, number][]) {
        const w = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.24, 20), cheeseMat);
        w.rotation.x = Math.PI / 2;
        w.position.set(wx, wy, wz);
        w.castShadow = true;
        const rim = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.82, r * 0.82, 0.25, 18), rimMat);
        rim.rotation.x = Math.PI / 2;
        rim.position.copy(w.position);
        g.add(w, rim);
      }
      break;
    }
    case 'butter_block': {
      const butterMat = new THREE.MeshStandardMaterial({ color: '#fef08a', roughness: 0.35 });
      const wrapMat = new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.6 });
      const block = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.28, 0.36), butterMat);
      block.position.y = 0.14;
      block.castShadow = true;
      const band = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.29, 0.37), wrapMat);
      band.position.y = 0.14;
      g.add(block, band);
      break;
    }
    case 'earth_layers': {
      // Corte geológico 3D mostrando grama/superfície em cima e rocha subterrânea embaixo
      const rockL = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.72, 0.45), new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.9 }));
      rockL.position.y = 0.36;
      const dirtL = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.32, 0.45), new THREE.MeshStandardMaterial({ color: '#78350f', roughness: 0.85 }));
      dirtL.position.y = 0.88;
      const grassL = new THREE.Mesh(new THREE.BoxGeometry(1.18, 0.16, 0.48), new THREE.MeshStandardMaterial({ color: '#22c55e', roughness: 0.7 }));
      grassL.position.y = 1.12;
      const arrowDown = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.32, 10), new THREE.MeshBasicMaterial({ color: '#facc15' }));
      arrowDown.rotation.x = Math.PI;
      arrowDown.position.set(0, 0.42, 0.28);
      g.add(rockL, dirtL, grassL, arrowDown);
      break;
    }
    case 'mine_cart': {
      const iron = new THREE.MeshStandardMaterial({ color: '#334155', metalness: 0.6, roughness: 0.4 });
      const tub = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.48, 0.62), iron);
      tub.position.y = 0.42;
      tub.castShadow = true;
      for (const [wx, wz] of [[-0.32, -0.34], [0.32, -0.34], [-0.32, 0.34], [0.32, 0.34]]) {
        const wh = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.06, 12), goldMat);
        wh.rotation.x = Math.PI / 2;
        wh.position.set(wx, 0.14, wz);
        g.add(wh);
      }
      const cargo = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.28, 0.2, 16), cheeseMat);
      cargo.position.y = 0.72;
      g.add(tub, cargo);
      break;
    }
    default: {
      const box = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.56, 0.62), woodMat);
      box.position.y = 0.28;
      box.castShadow = true;
      g.add(box);
      break;
    }
  }

  if (skipPlacement) {
    if (spec.scale && spec.scale !== 1) {
      g.scale.setScalar(spec.scale);
    }
    return g;
  }

  g.position.set(...spec.position);
  if (spec.animate === 'hand_off' && spec.endPosition) {
    const p = THREE.MathUtils.clamp(dt / 0.85, 0, 1);
    const e = 1 - Math.pow(1 - p, 2);
    g.position.set(
      THREE.MathUtils.lerp(spec.position[0], spec.endPosition[0], e),
      THREE.MathUtils.lerp(spec.position[1], spec.endPosition[1], e) + Math.sin(e * Math.PI) * 0.28,
      THREE.MathUtils.lerp(spec.position[2], spec.endPosition[2], e)
    );
  }
  g.rotation.y = spec.rotationY ?? 0;
  // v10.16 item 2: POP-IN elástico UNIVERSAL sincronizado ao triggerSec — 0 -> 1.15 -> 1.0
  // em 0.35s para TODO prop (antes só o bounce_in animava; os outros apareciam já prontos)
  const POP_DUR = 0.35;
  if (dt >= 0 && dt < POP_DUR) {
    const x = Math.max(0, dt) / POP_DUR;
    sc *= x < 0.5 ? (x / 0.5) * 1.15 : 1.15 - 0.15 * ((x - 0.5) / 0.5);
  }
  if (spec.animate === 'spin') {
    g.rotation.y += shotTimeSec * 1.4;
  } else if (spec.animate === 'float') {
    g.position.y += Math.sin(shotTimeSec * 3) * 0.08;
  } else if (spec.animate === 'launch_fly') {
    g.position.y += Math.min(2.6, Math.max(0, dt) * 1.45);
    g.rotation.z = Math.sin(shotTimeSec * 4) * 0.12;
  }
  g.scale.setScalar(sc);
  return g;
}

export function buildInfoProp3D(
  info: InfoPropSpec,
  shotTimeSec: number,
  fps: number
): THREE.Group {
  const g = new THREE.Group();
  const dt = shotTimeSec - info.triggerSec;
  if (dt < -0.05) {
    g.visible = false;
    return g;
  }

  const popProg = THREE.MathUtils.clamp(dt / (6 / fps), 0, 1);
  const s = easeOutBack(popProg);
  const accent = info.accentColor || '#dc2626';
  const isCal = info.style === 'calendar_3d';
  const safeTitle = String(info.title ?? '').trim() || '!';
  const tex = makeTextCanvasTexture(
    safeTitle,
    info.subtitle || '',
    info.style === 'counter_3d' ? '#0f172a' : '#fffbeb',
    accent,
    info.style === 'counter_3d' ? '#facc15' : '#111827',
    isCal
  );

  const boardMat = [
    new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.5 }),
    new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.5 }),
    new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.5 }),
    new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.5 }),
    new THREE.MeshStandardMaterial({ map: tex, roughness: 0.35 }),
    new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.5 }),
  ];

  const board = new THREE.Mesh(new THREE.BoxGeometry(1.55, 1.08, 0.12), boardMat);
  board.castShadow = true;
  g.add(board);

  g.position.set(...info.position);
  g.position.y += Math.sin(shotTimeSec * 2.5) * 0.03;
  g.rotation.y = info.rotationY ?? 0;
  if (info.style === 'stamp_banner') {
    // v10.23 (5): banner ACHATADO e MENOR na faixa inferior — topo projetado <=584px
    // (antes 616-700px = colidia com as legendas em bottom 615px); não cobre rosto/tronco
    g.scale.set(Math.max(0.001, s * 0.72), Math.max(0.001, s * 0.42), Math.max(0.001, s * 0.72));
  } else {
    g.scale.setScalar(Math.max(0.001, s * 0.85));
  }
  return g;
}
