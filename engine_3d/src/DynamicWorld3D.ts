import * as THREE from 'three';
import { ScatterItem, WorldGroundPattern, WorldSpec } from './types';

// v10.19 — MUNDO 100% DINÂMICO: substitui os 16 cenários fixos de Environments3D.
// Cada shot recebe um `worldSpec` (atmosfera + chão procedural via CanvasTexture +
// cenografia de perímetro via InstancedMesh, 1 draw call por tipo) gerado pelo
// pipeline a partir do DOMÍNIO da história (ferrovia, fazenda, mar, cidade...).
// Tudo procedural e ultraleve — seguro para o --gl=swiftshader no GitHub Actions.

const FREE_RADIUS = 4.0; // zona livre central (raio 4m): personagens e objetos-herói

// RNG determinístico (mesma semente => mesmo mundo a cada frame/build)
function makeRng(seed: number): () => number {
  let s = seed >>> 0 || 1;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

interface Ctx2D {
  fillStyle: string;
  strokeStyle: string;
  lineWidth: number;
  globalAlpha: number;
  fillRect(x: number, y: number, w: number, h: number): void;
  strokeRect(x: number, y: number, w: number, h: number): void;
  beginPath(): void;
  moveTo(x: number, y: number): void;
  lineTo(x: number, y: number): void;
  arc(x: number, y: number, r: number, a0: number, a1: number): void;
  fill(): void;
  stroke(): void;
  save(): void;
  restore(): void;
  translate(x: number, y: number): void;
  rotate(a: number): void;
  createLinearGradient(x0: number, y0: number, x1: number, y1: number): { addColorStop(t: number, c: string): void };
  ellipse(x: number, y: number, rx: number, ry: number, rot: number, a0: number, a1: number): void;
}

function makeCanvas(size: number): { canvas: HTMLCanvasElement; ctx: Ctx2D } {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d') as unknown as Ctx2D;
  return { canvas, ctx };
}

// ---------- Texturas procedurais de CHÃO (padrões do WorldGround) ----------

function makeGroundTexture(pattern: WorldGroundPattern, primary: string, secondary: string): THREE.CanvasTexture {
  const isRail = pattern === 'rail_tracks';
  const size = isRail ? 1024 : 512;
  const { canvas, ctx } = makeCanvas(size);
  const rng = makeRng(pattern.length * 7919 + primary.length * 131 + size);

  ctx.globalAlpha = 1;
  ctx.fillStyle = primary;
  ctx.fillRect(0, 0, size, size);

  if (pattern === 'rail_tracks') {
    // Largura total = 48m de mundo. Trilhos correm pelo CENTRO no eixo Z (y do canvas).
    const cx = size / 2;
    // lastro de brita (faixa central mais clara)
    ctx.fillStyle = secondary;
    ctx.globalAlpha = 0.5;
    ctx.fillRect(cx - size * 0.09, 0, size * 0.18, size);
    ctx.globalAlpha = 1;
    // dormentes (travessas) a cada ~1.4m
    ctx.fillStyle = '#5b4636';
    for (let y = 8; y < size; y += 30) {
      ctx.fillRect(cx - size * 0.075, y, size * 0.15, 10);
    }
    // dois trilhos metálicos (2×1.435m ≈ 60px de meio-gauge em 1024px/48m)
    ctx.fillStyle = '#8a919c';
    const gauge = 64;
    ctx.fillRect(cx - gauge - 3, 0, 7, size);
    ctx.fillRect(cx + gauge - 3, 0, 7, size);
    // grama/terra nas laterais
    ctx.fillStyle = secondary;
    ctx.globalAlpha = 0.85;
    ctx.fillRect(0, 0, size * 0.2, size);
    ctx.fillRect(size * 0.8, 0, size * 0.2, size);
    ctx.globalAlpha = 1;
    // ruído de brita
    ctx.fillStyle = '#3f3a34';
    for (let i = 0; i < 900; i++) {
      ctx.globalAlpha = 0.18 + rng() * 0.2;
      ctx.fillRect(rng() * size, rng() * size, 3 + rng() * 4, 3 + rng() * 4);
    }
    ctx.globalAlpha = 1;
  } else if (pattern === 'crop_rows') {
    // sulcos de plantação correndo para o horizonte (linhas verticais no canvas)
    ctx.fillStyle = secondary;
    for (let x = 6; x < size; x += 34) {
      ctx.globalAlpha = 0.5 + rng() * 0.3;
      ctx.fillRect(x, 0, 12, size);
    }
    ctx.globalAlpha = 0.3;
    ctx.fillStyle = '#2c5e28';
    for (let i = 0; i < 260; i++) {
      ctx.fillRect(rng() * size, rng() * size, 4 + rng() * 6, 2 + rng() * 3);
    }
    ctx.globalAlpha = 1;
  } else if (pattern === 'water_waves') {
    ctx.lineWidth = 5;
    for (let y = 0; y < size; y += 40) {
      ctx.globalAlpha = 0.35;
      ctx.strokeStyle = secondary;
      ctx.beginPath();
      for (let x = 0; x <= size; x += 16) {
        const yy = y + Math.sin((x / size) * Math.PI * 4 + y * 0.05) * 9;
        if (x === 0) ctx.moveTo(x, yy);
        else ctx.lineTo(x, yy);
      }
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  } else if (pattern === 'sand_dunes') {
    for (let i = 0; i < 26; i++) {
      ctx.globalAlpha = 0.16 + rng() * 0.14;
      ctx.fillStyle = secondary;
      ctx.beginPath();
      ctx.ellipse(rng() * size, rng() * size, 60 + rng() * 110, 22 + rng() * 34, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  } else if (pattern === 'asphalt_road') {
    // ruído de asfalto + faixa central tracejada (estrada correndo no eixo Z)
    ctx.fillStyle = secondary;
    for (let i = 0; i < 700; i++) {
      ctx.globalAlpha = 0.12 + rng() * 0.15;
      ctx.fillRect(rng() * size, rng() * size, 3 + rng() * 5, 3 + rng() * 5);
    }
    ctx.globalAlpha = 0.85;
    ctx.fillStyle = '#e5e7eb';
    const cx = size / 2;
    for (let y = 0; y < size; y += 90) {
      ctx.fillRect(cx - 4, y, 9, 46);
    }
    ctx.globalAlpha = 1;
  } else if (pattern === 'wood_planks') {
    const plank = size / 8;
    for (let i = 0; i < 8; i++) {
      ctx.globalAlpha = 0.55 + rng() * 0.2;
      ctx.fillStyle = i % 2 === 0 ? primary : secondary;
      ctx.fillRect(i * plank, 0, plank, size);
      ctx.globalAlpha = 0.85;
      ctx.fillStyle = 'rgba(0,0,0,0.35)';
      ctx.fillRect(i * plank, 0, 3, size);
    }
    ctx.globalAlpha = 0.22;
    ctx.fillStyle = 'rgba(0,0,0,0.4)';
    for (let i = 0; i < 160; i++) {
      ctx.fillRect(rng() * size, rng() * size, 2, 14 + rng() * 30);
    }
    ctx.globalAlpha = 1;
  } else if (pattern === 'stone_floor') {
    const tile = size / 4;
    for (let ty = 0; ty < 4; ty++) {
      for (let tx = 0; tx < 4; tx++) {
        ctx.globalAlpha = 0.85 + rng() * 0.15;
        ctx.fillStyle = (tx + ty) % 2 === 0 ? primary : secondary;
        ctx.fillRect(tx * tile + 3, ty * tile + 3, tile - 6, tile - 6);
      }
    }
    ctx.globalAlpha = 1;
  } else {
    // 'plain': manchas suaves + ruído (grama, terra, concreto)
    for (let i = 0; i < 40; i++) {
      ctx.globalAlpha = 0.14 + rng() * 0.12;
      ctx.fillStyle = secondary;
      ctx.beginPath();
      ctx.ellipse(rng() * size, rng() * size, 40 + rng() * 90, 26 + rng() * 50, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 0.2;
    ctx.fillStyle = '#00000022';
    for (let i = 0; i < 320; i++) {
      ctx.fillRect(rng() * size, rng() * size, 3, 3);
    }
    ctx.globalAlpha = 1;
  }

  const tex = new THREE.CanvasTexture(canvas);
  if (!isRail) {
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(7, 7);
  }
  tex.anisotropy = 2;
  return tex;
}

// Esfera de céu com gradiente vertical (BackSide) — mesmo truque do Environments3D
function makeSkyTexture(top: string, bottom: string): THREE.CanvasTexture {
  const { canvas, ctx } = makeCanvas(256);
  const grad = ctx.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, top);
  grad.addColorStop(1, bottom);
  ctx.fillStyle = grad as unknown as string;
  ctx.fillRect(0, 0, 256, 256);
  return new THREE.CanvasTexture(canvas);
}

// ---------- Geometria de cada item de perímetro (origem NO CHÃO) ----------

function makeScatterGeometry(shapeType: string): { geo: THREE.BufferGeometry; extra?: THREE.BufferGeometry; extraY?: number } {
  switch (shapeType) {
    case 'wheat_stalk': {
      const geo = new THREE.ConeGeometry(0.075, 0.62, 5);
      geo.translate(0, 0.31, 0);
      return { geo };
    }
    case 'pine_tree': {
      const geo = new THREE.ConeGeometry(0.55, 1.5, 7);
      geo.translate(0, 0.95, 0);
      const trunk = new THREE.CylinderGeometry(0.09, 0.12, 0.4, 6);
      trunk.translate(0, 0.2, 0);
      return { geo, extra: trunk };
    }
    case 'deciduous_tree': {
      const geo = new THREE.SphereGeometry(0.62, 8, 6);
      geo.scale(1, 1.15, 1);
      geo.translate(0, 1.25, 0);
      const trunk = new THREE.CylinderGeometry(0.1, 0.14, 0.85, 6);
      trunk.translate(0, 0.42, 0);
      return { geo, extra: trunk };
    }
    case 'rock_formation': {
      const geo = new THREE.DodecahedronGeometry(0.55, 0);
      geo.scale(1.2, 0.75, 1);
      geo.translate(0, 0.3, 0);
      return { geo };
    }
    case 'mountain_peak': {
      const geo = new THREE.ConeGeometry(2.6, 3.4, 6);
      geo.translate(0, 1.7, 0);
      return { geo };
    }
    case 'wooden_fence': {
      const geo = new THREE.BoxGeometry(0.1, 0.85, 1.25);
      geo.translate(0, 0.42, 0);
      return { geo };
    }
    case 'building_block': {
      const geo = new THREE.BoxGeometry(1.25, 1.5, 1.1);
      geo.translate(0, 0.75, 0);
      const roof = new THREE.ConeGeometry(0.95, 0.5, 4);
      roof.translate(0, 1.75, 0);
      roof.rotateY(Math.PI / 4);
      return { geo, extra: roof };
    }
    case 'ocean_wave': {
      const geo = new THREE.TorusGeometry(0.55, 0.17, 6, 12);
      geo.rotateX(Math.PI / 2);
      geo.scale(1.35, 1, 0.85);
      geo.translate(0, 0.1, 0);
      return { geo };
    }
    case 'street_lamp': {
      const geo = new THREE.CylinderGeometry(0.04, 0.06, 2.75, 6);
      geo.translate(0, 1.37, 0);
      const head = new THREE.SphereGeometry(0.12, 8, 6);
      head.translate(0, 2.82, 0);
      return { geo, extra: head };
    }
    case 'cloud_puff': {
      // v10.23 (3): nuvem FOFA CENTRADA na origem — a ALTURA vem do loop de scatter
      // (y 7.0-9.2, no céu). Antes caía no `default` = cubo 0.4m na cintura dos bonecos!
      const geo = new THREE.SphereGeometry(0.85, 10, 8);
      geo.scale(1.55, 0.8, 1.0);
      const extra = new THREE.SphereGeometry(0.6, 10, 8);
      extra.scale(1.3, 0.85, 1.0);
      extra.translate(0.85, 0.18, 0.1);
      return { geo, extra };
    }
    default: {
      const geo = new THREE.BoxGeometry(0.4, 0.4, 0.4);
      geo.translate(0, 0.2, 0);
      return { geo };
    }
  }
}

// ---------- Posições de distribuição (SEMPRE fora da zona livre r=4) ----------

function scatterPositions(item: ScatterItem, i: number, rng: () => number): [number, number, number] {
  const h1 = rng();
  const h2 = rng();
  if (item.distribution === 'horizon_ring') {
    const r = 6.8 + h1 * 3.6; // 6.8..10.4
    const phi = (i * 2.399963 + 2.35 + (h2 - 0.5) * 0.5) % (Math.PI * 2);
    return [Math.cos(phi) * r, 0, -Math.abs(Math.sin(phi)) * r - 0.6];
  }
  if (item.distribution === 'both_sides') {
    const side = i % 2 === 0 ? -1 : 1;
    return [side * (4.7 + h1 * 2.8), 0, -0.4 - h2 * 7.4];
  }
  // 'grid_rows': fileiras atrás da ação (orchard/plantação)
  const cols = 6;
  const x = ((i % cols) - 2.5) * 1.95 + (h1 - 0.5) * 0.9;
  const z = -5.3 - Math.floor(i / cols) * 1.75 + (h2 - 0.5) * 0.6;
  return [x, 0, z];
}

// ---------- Construtor do mundo ----------

export interface BuiltWorld {
  group: THREE.Group;
  bgColor: string;
  fogColor: string;
  fogDensity: number;
}

export function buildDynamicWorld3D(world: WorldSpec): BuiltWorld {
  const group = new THREE.Group();
  const atm = world.atmosphere || {
    skyColor: '#87CEEB',
    fogColor: '#dbeafe',
    fogDensity: 0.018,
    ambientColor: '#fffaf0',
    directionalColor: '#fff5e6',
    isIndoor: false,
  };

  // Céu (apenas externo) + astro (sol/lua)
  if (!atm.isIndoor) {
    const sky = new THREE.Mesh(
      new THREE.SphereGeometry(30, 20, 14),
      new THREE.MeshBasicMaterial({ map: makeSkyTexture(atm.skyColor, atm.fogColor), side: THREE.BackSide, fog: false })
    );
    group.add(sky);
    const orb = new THREE.Mesh(
      new THREE.SphereGeometry(1.05, 16, 14),
      new THREE.MeshBasicMaterial({ color: atm.skyColor.toLowerCase() < '#3a3a5a' ? '#f8fafc' : '#fef08a', fog: false })
    );
    orb.position.set(4.8, 9.6, -17);
    group.add(orb);
  }

  // Chão procedural
  const g = world.ground || { surfaceType: 'plain', primaryColor: '#5a7a4a', secondaryColor: '#3f6335', pattern: 'plain' as WorldGroundPattern };
  const groundTex = makeGroundTexture(g.pattern, g.primaryColor, g.secondaryColor);
  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(26, 48),
    new THREE.MeshStandardMaterial({ map: groundTex, roughness: 0.94, metalness: 0.02 })
  );
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  group.add(ground);
  // v10.23 (1): REGRA MARÍTIMA — boneco NUNCA em pé sobre a água. Com chão
  // 'water', o plano desce para y=-0.22 e um CONVÉS de madeira (topo em y=0,
  // onde ficam os pés) aparece sob os personagens, com amurada de metal; dois
  // navios silhueta ao fundo (z < -6) completam o mar aberto.
  if (g.surfaceType === 'water') {
    ground.position.y = -0.22;
    const deckWood = new THREE.MeshStandardMaterial({ color: '#8a6a48', roughness: 0.75 });
    const deckDark = new THREE.MeshStandardMaterial({ color: '#5b3d23', roughness: 0.8 });
    const railMetal = new THREE.MeshStandardMaterial({ color: '#2f333b', roughness: 0.45, metalness: 0.55 });
    const deck = new THREE.Mesh(new THREE.BoxGeometry(5.2, 0.3, 10.5), deckWood);
    deck.position.set(0, -0.15, -3.35); // topo em y=0; cobre z +1.9 .. -8.6 (multidão em fileira cabe)
    deck.receiveShadow = true;
    group.add(deck);
    for (const [rx, rz, rw, rd] of [[-2.55, -3.35, 0.1, 10.5], [2.55, -3.35, 0.1, 10.5], [0, -8.55, 5.2, 0.1]] as Array<[number, number, number, number]>) {
      const rail = new THREE.Mesh(new THREE.BoxGeometry(rw, 0.07, rd), railMetal);
      rail.position.set(rx, 0.82, rz);
      group.add(rail);
    }
    for (let pi = 0; pi < 12; pi++) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.85, 6), deckDark);
      post.position.set(pi % 2 === 0 ? -2.55 : 2.55, 0.42, -0.4 - Math.floor(pi / 2) * 1.45);
      group.add(post);
    }
    for (const [sx, sz, ss, sry] of [[-7.6, -11.2, 2.0, 0.4], [7.4, -12.8, 2.4, -0.3]] as Array<[number, number, number, number]>) {
      const ship = new THREE.Group();
      const hull = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.55, 0.8), deckDark);
      hull.position.y = 0.28;
      const cab = new THREE.Mesh(new THREE.BoxGeometry(0.8, 0.5, 0.6), new THREE.MeshStandardMaterial({ color: '#e2e8f0', roughness: 0.6 }));
      cab.position.set(-0.3, 0.75, 0);
      const fun = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.2, 0.55, 8), new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.6 }));
      fun.position.set(0.35, 1.05, 0);
      const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.05, 1.5, 6), deckDark);
      mast.position.set(0.75, 1.15, 0);
      ship.add(hull, cab, fun, mast);
      ship.position.set(sx, 0, sz);
      ship.rotation.y = sry;
      ship.scale.setScalar(ss);
      group.add(ship);
    }
  }

  // Cenografia de perímetro — 1 InstancedMesh por tipo (+ extra para torre/tronco)
  for (const item of world.perimeterScatter || []) {
    const n = Math.max(1, Math.min(84, Math.round(item.count || 6)));
    const { geo, extra } = makeScatterGeometry(item.shapeType);
    const colorA = new THREE.Color(item.color || '#6b7280');
    const colorB = new THREE.Color(item.secondaryColor || item.color || '#4b5563');
    const mat = new THREE.MeshStandardMaterial({ roughness: 0.85, metalness: 0.02 });
    const inst = new THREE.InstancedMesh(geo, mat, n);
    inst.castShadow = item.shapeType !== 'wheat_stalk' && item.shapeType !== 'ocean_wave';
    inst.receiveShadow = false;

    const extras = extra
      ? new THREE.InstancedMesh(extra, new THREE.MeshStandardMaterial({ color: item.shapeType === 'street_lamp' ? '#fde68a' : '#5b4636', roughness: 0.8, emissive: item.shapeType === 'street_lamp' ? '#b4884a' : '#000000', emissiveIntensity: item.shapeType === 'street_lamp' ? 0.85 : 0 }), n)
      : null;

    const rng = makeRng(item.shapeType.length * 104729 + n);
    const m = new THREE.Matrix4();
    const q = new THREE.Quaternion();
    const pos = new THREE.Vector3();
    const scl = new THREE.Vector3();
    const up = new THREE.Vector3(0, 1, 0);
    const col = new THREE.Color();
    for (let i = 0; i < n; i++) {
      const [x, , z] = scatterPositions(item, i, rng);
      const s = (item.minScale || 0.8) + (item.maxScale || 1.2 - (item.minScale || 0.8)) * rng();
      const sc = Math.max(0.35, Math.min(4.5, s));
      q.setFromAxisAngle(up, rng() * Math.PI * 2);
      // v10.23 (3): cloud_puff nasce NO CÉU (y >= 7) — nunca na altura da cintura
      pos.set(x, item.shapeType === 'cloud_puff' ? 7.0 + rng() * 2.2 : 0, z);
      scl.set(sc, sc, sc);
      m.compose(pos, q, scl);
      inst.setMatrixAt(i, m);
      col.copy(rng() > 0.5 ? colorA : colorB);
      inst.setColorAt(i, col);
      if (extras) {
        extras.setMatrixAt(i, m);
        if (item.shapeType !== 'street_lamp') {
          col.copy(rng() > 0.5 ? colorB : colorA);
        }
        extras.setColorAt(i, col);
      }
    }
    if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
    if (extras && extras.instanceColor) extras.instanceColor.needsUpdate = true;
    group.add(inst);
    if (extras) group.add(extras);
  }

  return {
    group,
    bgColor: atm.isIndoor ? atm.fogColor : atm.skyColor,
    fogColor: atm.fogColor,
    fogDensity: atm.fogDensity,
  };
}

// ---------- v10.21 (2): NORMALIZAÇÃO — NUNCA céu preto / chão branco ----------
// worldSpec incompleto herda o do shot anterior (continuidade de cenário) ou cai
// no cenário diurno padrão (céu #87CEEB + chão texturizado).
const DAY_ATMOSPHERE: WorldSpec['atmosphere'] = {
  skyColor: '#87CEEB',
  fogColor: '#dbeafe',
  fogDensity: 0.016,
  ambientColor: '#fffaf0',
  directionalColor: '#fff2d0',
  isIndoor: false,
};
const DAY_GROUND: WorldSpec['ground'] = {
  surfaceType: 'grass',
  primaryColor: '#5a7a4a',
  secondaryColor: '#4a6b3d',
  pattern: 'plain',
};
const BLACK_SKIES = new Set(['#000000', '#000', '#0b0b14', '#1a1a2e', '#111111', '#0a0a12']);
const WHITE_GROUNDS = new Set(['#ffffff', '#fff', '#f8fafc', '#f5f5f5', '#e5e7eb', '#eef2ff']);

export function normalizeWorldSpec(world: WorldSpec | undefined, prev?: WorldSpec): WorldSpec {
  const empty = !world || (!world.atmosphere && !world.ground);
  if (empty) {
    if (prev) return prev;
    return {
      atmosphere: { ...DAY_ATMOSPHERE },
      ground: { ...DAY_GROUND, pattern: 'stone_floor', primaryColor: '#a8998a', secondaryColor: '#8a7d6d', surfaceType: 'cobblestone' },
      perimeterScatter: [],
    };
  }
  const atmosphere = { ...(prev?.atmosphere || DAY_ATMOSPHERE), ...(world!.atmosphere || {}) };
  const ground = { ...(prev?.ground || DAY_GROUND), ...(world!.ground || {}) };
  const perimeter =
    world!.perimeterScatter && world!.perimeterScatter.length > 0 ? world!.perimeterScatter : prev?.perimeterScatter || [];
  if (BLACK_SKIES.has((atmosphere.skyColor || '').toLowerCase())) atmosphere.skyColor = '#87CEEB';
  if (BLACK_SKIES.has((atmosphere.fogColor || '').toLowerCase())) atmosphere.fogColor = '#dbeafe';
  if (!atmosphere.fogDensity || atmosphere.fogDensity <= 0) atmosphere.fogDensity = 0.016;
  if (WHITE_GROUNDS.has((ground.primaryColor || '').toLowerCase())) {
    ground.primaryColor = '#a8998a';
    ground.secondaryColor = '#8a7d6d';
    ground.surfaceType = 'cobblestone';
    if (ground.pattern === 'plain') ground.pattern = 'stone_floor';
  }
  return { atmosphere, ground, perimeterScatter: perimeter };
}

// ---------- Fallback: planos antigos (sem worldSpec) continuam renderizando ----------

const LEGACY_WORLDS: Record<string, Partial<WorldSpec>> = {
  street_plaza: { ground: { surfaceType: 'asphalt', primaryColor: '#5b6472', secondaryColor: '#495260', pattern: 'asphalt_road' }, perimeterScatter: [{ shapeType: 'building_block', color: '#c9a87c', secondaryColor: '#a8825c', count: 10, minScale: 1.1, maxScale: 1.9, distribution: 'both_sides' }, { shapeType: 'street_lamp', color: '#4b5563', secondaryColor: '#374151', count: 6, minScale: 0.9, maxScale: 1.15, distribution: 'both_sides' }] },
  market_square: { ground: { surfaceType: 'stone', primaryColor: '#9ca3af', secondaryColor: '#8a9099', pattern: 'stone_floor' }, perimeterScatter: [{ shapeType: 'building_block', color: '#d3b58f', secondaryColor: '#b08e68', count: 9, minScale: 1.0, maxScale: 1.7, distribution: 'horizon_ring' }, { shapeType: 'wooden_fence', color: '#8a6a48', secondaryColor: '#6d5138', count: 6, minScale: 0.9, maxScale: 1.2, distribution: 'both_sides' }] },
  mansion_exterior: { ground: { surfaceType: 'grass', primaryColor: '#4a8a3f', secondaryColor: '#39702f', pattern: 'plain' }, perimeterScatter: [{ shapeType: 'deciduous_tree', color: '#3f8f3f', secondaryColor: '#356b2f', count: 10, minScale: 0.9, maxScale: 1.7, distribution: 'horizon_ring' }, { shapeType: 'wooden_fence', color: '#8a6a48', secondaryColor: '#6d5138', count: 8, minScale: 1.0, maxScale: 1.3, distribution: 'both_sides' }] },
  ocean_harbor: { ground: { surfaceType: 'water', primaryColor: '#1d5e8f', secondaryColor: '#2f7fb5', pattern: 'water_waves' }, perimeterScatter: [{ shapeType: 'ocean_wave', color: '#e0f2fe', secondaryColor: '#93c5fd', count: 12, minScale: 0.8, maxScale: 1.6, distribution: 'horizon_ring' }, { shapeType: 'mountain_peak', color: '#475569', secondaryColor: '#384c5e', count: 3, minScale: 1.2, maxScale: 2.0, distribution: 'horizon_ring' }] },
  battlefield: { ground: { surfaceType: 'dirt', primaryColor: '#7a6a55', secondaryColor: '#655944', pattern: 'plain' }, perimeterScatter: [{ shapeType: 'rock_formation', color: '#6b7280', secondaryColor: '#575f6b', count: 8, minScale: 0.7, maxScale: 1.5, distribution: 'horizon_ring' }, { shapeType: 'wooden_fence', color: '#6d5138', secondaryColor: '#57402b', count: 6, minScale: 0.9, maxScale: 1.2, distribution: 'both_sides' }] },
  city_rooftop: { ground: { surfaceType: 'concrete', primaryColor: '#6b7280', secondaryColor: '#575f6b', pattern: 'stone_floor' }, atmosphere: { skyColor: '#38618c', fogColor: '#7aa3c4', fogDensity: 0.02, ambientColor: '#e2ecff', directionalColor: '#ffe9c4', isIndoor: false }, perimeterScatter: [{ shapeType: 'building_block', color: '#8d99a8', secondaryColor: '#6e7b8a', count: 12, minScale: 1.4, maxScale: 2.6, distribution: 'horizon_ring' }] },
  space_launch: { ground: { surfaceType: 'launchpad', primaryColor: '#4b5563', secondaryColor: '#3c4653', pattern: 'plain' }, atmosphere: { skyColor: '#0b1230', fogColor: '#1e293b', fogDensity: 0.02, ambientColor: '#cbd5e1', directionalColor: '#dbeafe', isIndoor: false }, perimeterScatter: [{ shapeType: 'rock_formation', color: '#5b6472', secondaryColor: '#495260', count: 6, minScale: 0.8, maxScale: 1.4, distribution: 'horizon_ring' }] },
  underground_mine: { ground: { surfaceType: 'rock', primaryColor: '#57534e', secondaryColor: '#44403c', pattern: 'stone_floor' }, atmosphere: { skyColor: '#1c1917', fogColor: '#292524', fogDensity: 0.03, ambientColor: '#d6d3d1', directionalColor: '#fbbf24', isIndoor: true }, perimeterScatter: [{ shapeType: 'rock_formation', color: '#57534e', secondaryColor: '#3f3c38', count: 10, minScale: 0.8, maxScale: 1.6, distribution: 'both_sides' }] },
  vault_room: { ground: { surfaceType: 'cobblestone', primaryColor: '#a8998a', secondaryColor: '#8a7d6d', pattern: 'stone_floor' }, atmosphere: { skyColor: '#e8e2d6', fogColor: '#e8e2d6', fogDensity: 0.02, ambientColor: '#f5efe4', directionalColor: '#ffe9c4', isIndoor: true }, perimeterScatter: [] },
  bank_counter: { ground: { surfaceType: 'cobblestone', primaryColor: '#a8998a', secondaryColor: '#8a7d6d', pattern: 'stone_floor' }, atmosphere: { skyColor: '#e8e2d6', fogColor: '#e8e2d6', fogDensity: 0.02, ambientColor: '#f5efe4', directionalColor: '#ffe9c4', isIndoor: true }, perimeterScatter: [] },
  office_desk: { ground: { surfaceType: 'wood', primaryColor: '#a16b3b', secondaryColor: '#8a5a30', pattern: 'wood_planks' }, atmosphere: { skyColor: '#d7dbe2', fogColor: '#d7dbe2', fogDensity: 0.02, ambientColor: '#eef2ff', directionalColor: '#fff5e6', isIndoor: true }, perimeterScatter: [] },
  government_hall: { ground: { surfaceType: 'cobblestone', primaryColor: '#a8998a', secondaryColor: '#8a7d6d', pattern: 'stone_floor' }, atmosphere: { skyColor: '#e8e2d6', fogColor: '#e8e2d6', fogDensity: 0.02, ambientColor: '#eef2ff', directionalColor: '#ffe9c4', isIndoor: true }, perimeterScatter: [] },
  palace_throne: { ground: { surfaceType: 'cobblestone', primaryColor: '#a8998a', secondaryColor: '#8a7d6d', pattern: 'stone_floor' }, atmosphere: { skyColor: '#e8e2d6', fogColor: '#e8e2d6', fogDensity: 0.02, ambientColor: '#ffe4e6', directionalColor: '#fde68a', isIndoor: true }, perimeterScatter: [] },
  bakery_shop: { ground: { surfaceType: 'wood', primaryColor: '#b07a45', secondaryColor: '#96653a', pattern: 'wood_planks' }, atmosphere: { skyColor: '#eddcc3', fogColor: '#eddcc3', fogDensity: 0.02, ambientColor: '#fff7ed', directionalColor: '#ffd8a8', isIndoor: true }, perimeterScatter: [] },
  factory_floor: { ground: { surfaceType: 'concrete', primaryColor: '#8a8f98', secondaryColor: '#767b84', pattern: 'stone_floor' }, atmosphere: { skyColor: '#d7dbe2', fogColor: '#d7dbe2', fogDensity: 0.022, ambientColor: '#e5e7eb', directionalColor: '#ffe9c4', isIndoor: true }, perimeterScatter: [] },
  stage_spotlight: { ground: { surfaceType: 'stage', primaryColor: '#4a3a56', secondaryColor: '#3a2d44', pattern: 'wood_planks' }, atmosphere: { skyColor: '#171320', fogColor: '#241d30', fogDensity: 0.03, ambientColor: '#f3e8ff', directionalColor: '#fde68a', isIndoor: true }, perimeterScatter: [] },
};

export function mapEnvironmentToWorld(env: string, mood?: string): WorldSpec {
  const base = LEGACY_WORLDS[env] || LEGACY_WORLDS.street_plaza;
  const isDark = (mood || '').includes('night') || (mood || '').includes('dark');
  const atm = {
    skyColor: '#87CEEB',
    fogColor: '#dbeafe',
    fogDensity: 0.018,
    ambientColor: '#fffaf0',
    directionalColor: '#fff5e6',
    isIndoor: false,
    ...(base.atmosphere || {}),
  };
  if (isDark) {
    atm.skyColor = '#0f172a';
    atm.fogColor = '#1e3a8a';
    atm.directionalColor = '#93c5fd';
  }
  return {
    atmosphere: atm,
    ground: base.ground || { surfaceType: 'plain', primaryColor: '#5a7a4a', secondaryColor: '#3f6335', pattern: 'plain' },
    perimeterScatter: base.perimeterScatter || [],
  };
}
