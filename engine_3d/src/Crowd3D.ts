import * as THREE from 'three';
import { CrowdSpec } from './types';

// v10.17 item 3: MULTIDÕES LEVES — N bonequinhos em poucos draw calls (InstancedMesh),
// seguro para o --gl=swiftshader do GitHub Actions.
// v10.19 item 3: FIM DOS "PINOS DE BOLICHE NEON" — paletas TEMÁTICAS coerentes com a
// história (soldados verde-oliva/cáqui, emus/animais marrom/cinza, civis neutros) e
// CABEÇA COM CABELO E OLHOS simplificados, para parecerem personagens do mesmo
// universo visual dos protagonistas. Ainda ultraleve: 4 draw calls por multidão.

interface CrowdTheme {
  shirts: string[];
  hair: string[];
  animal: boolean;
}

const THEMES: Record<string, CrowdTheme> = {
  // civis: tons neutros de roupa (nada de rosa neon/verde-limão)
  civilians: {
    shirts: ['#5b6472', '#7a6a5b', '#4f5d6e', '#6e5a6b', '#7d7466', '#56655a'],
    hair: ['#27272a', '#3b2416', '#4a3728', '#111827', '#6b4423'],
    animal: false,
  },
  // militares: verde-oliva / cáqui
  military: {
    shirts: ['#6b705c', '#77705a', '#5d6647', '#8a8171', '#4f5a44'],
    hair: ['#27272a', '#1f2937', '#3f3f46'],
    animal: false,
  },
  // estudantes: azuis sóbrios (uniforme)
  students: {
    shirts: ['#3b5b8f', '#52708f', '#6b7fa3', '#4a6b7f', '#7f6b5b'],
    hair: ['#27272a', '#3b2416', '#4a3728', '#111827'],
    animal: false,
  },
  // trabalhadores: jeans/cinza/terra
  workers: {
    shirts: ['#4a5568', '#5a6a7a', '#6b5d4f', '#556066', '#6e6259'],
    hair: ['#27272a', '#3b2416', '#111827'],
    animal: false,
  },
  // animais (emus, aves, bichos): pelagem marrom/cinza + bico — sem roupa
  animals: {
    shirts: ['#8a6d4b', '#7a6650', '#6e6259', '#96805f', '#5c5148'],
    hair: ['#5c5148'],
    animal: true,
  },
};

const SKINS = ['#f2c19a', '#d9a066', '#8d5a2b', '#f5d0b0'];
const EYE_COLOR = '#1f2937';
const BEAK_COLOR = '#e8973f';

function hash(i: number): number {
  const x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}

export function buildCrowd3D(
  crowd: CrowdSpec,
  shotTimeSec: number,
  fps: number
): THREE.Group {
  const g = new THREE.Group();
  const trig = crowd.triggerSec ?? 0;
  const dt = shotTimeSec - trig;
  if (dt < -0.02) return g;

  const theme = THEMES[crowd.theme || 'civilians'] || THEMES.civilians;
  const n = Math.max(4, Math.min(120, Math.round(crowd.count || 12)));
  // v10.22 (3): ALTURA DOS PROTAGONISTAS (~1.75m) — corpo cápsula 1.4m (0..1.4) +
  // cabeça r 0.185 no topo (centro 1.58): multidão deixa de parecer anão
  const bodyGeo = new THREE.CapsuleGeometry(0.21, 0.98, 4, 10);
  const headGeo = new THREE.SphereGeometry(theme.animal ? 0.155 : 0.185, 10, 8);
  const hairGeo = new THREE.SphereGeometry(0.188, 8, 6, 0, Math.PI * 2, 0, Math.PI * 0.52);
  const eyeGeo = new THREE.SphereGeometry(0.03, 6, 5);
  const beakGeo = new THREE.ConeGeometry(0.052, 0.16, 6);

  const bodies = new THREE.InstancedMesh(bodyGeo, new THREE.MeshStandardMaterial({ roughness: 0.55 }), n);
  const heads = new THREE.InstancedMesh(headGeo, new THREE.MeshStandardMaterial({ roughness: 0.6 }), n);
  const caps = new THREE.InstancedMesh(
    theme.animal ? beakGeo : hairGeo,
    new THREE.MeshStandardMaterial({
      color: '#ffffff',
      roughness: 0.7,
    }),
    theme.animal ? n : n
  );
  const eyes = new THREE.InstancedMesh(
    eyeGeo,
    new THREE.MeshStandardMaterial({ color: EYE_COLOR, roughness: 0.4 }),
    theme.animal ? 0 : n * 2
  );
  if (theme.animal) caps.material = new THREE.MeshStandardMaterial({ color: BEAK_COLOR, roughness: 0.5 });

  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const pos = new THREE.Vector3();
  const scl = new THREE.Vector3();
  const color = new THREE.Color();
  const up = new THREE.Vector3(0, 1, 0);
  const off = new THREE.Vector3();

  // pop-in elástico idêntico aos props: 0 -> 1.15 -> 1.0 em 0.35s
  let pop = 1;
  if (dt >= 0 && dt < 0.35) {
    const x = dt / 0.35;
    pop = x < 0.5 ? (x / 0.5) * 1.15 : 1.15 - 0.15 * ((x - 0.5) / 0.5);
  }

  const onProp = crowd.formation === 'on_prop';
  const baseY = onProp ? 0.5 : 0;
  let eyeIdx = 0;
  for (let i = 0; i < n; i++) {
    let x = 0;
    let z = 0;
    const r1 = hash(i);
    const r2 = hash(i + 99);
    if (crowd.formation === 'line') {
      x = (i % 8 - 3.5) * 0.55 + (r1 - 0.5) * 0.08;
      z = -0.15 - Math.floor(i / 8) * 0.75 + (r2 - 0.5) * 0.08;
    } else if (crowd.formation === 'circle') {
      const ang = (i / n) * Math.PI * 2;
      const rad = 1.8 + (r1 - 0.5) * 0.2;
      x = Math.cos(ang) * rad;
      z = Math.sin(ang) * rad;
    } else if (onProp) {
      x = (i % 6 - 2.5) * 0.3 + (r1 - 0.5) * 0.06;
      z = -Math.floor(i / 6) * 0.34 + (r2 - 0.5) * 0.06;
    } else {
      // v10.22 (3): PROFUNDIDADE REAL — espalhados do z=-3.5 até z=-10 em faixas
      // (x alarga com a distância, dispersão orgânica de fração áurea)
      const depth = (i * 0.618034) % 1;
      const ang = i * 2.399963;
      x = Math.sin(ang) * (1.7 + 4.6 * depth) + (r1 - 0.5) * 0.5;
      z = -0.1 - 6.5 * depth + (r2 - 0.5) * 0.5;
    }
    const s = 1.0 + hash(i + 7) * 0.14;
    const bob = Math.sin(shotTimeSec * 4 + i * 1.37) * 0.04;
    const cheer = i % 3 === 0 ? Math.max(0, Math.sin(shotTimeSec * 3 + i * 2.1)) * 0.16 : 0;
    const y = baseY + bob + cheer;
    q.setFromAxisAngle(up, hash(i + 13) * Math.PI * 2);
    pos.set(x, y + 0.7 * s, z);
    scl.set(s, s, s);
    m.compose(pos, q, scl);
    bodies.setMatrixAt(i, m);
    color.set(theme.shirts[i % theme.shirts.length]);
    bodies.setColorAt(i, color);
    const headY = y + (theme.animal ? 1.5 : 1.58) * s;
    pos.set(x, headY, z);
    m.compose(pos, q, scl);
    heads.setMatrixAt(i, m);
    color.set(theme.animal ? theme.shirts[i % theme.shirts.length] : SKINS[i % SKINS.length]);
    heads.setColorAt(i, color);
    if (theme.animal) {
      // bico no eixo frontal da cabeça
      off.set(0, -0.006, 0.175).applyQuaternion(q).multiplyScalar(s);
      pos.set(x + off.x, headY + off.y, z + off.z);
      m.compose(pos, q, scl);
      caps.setMatrixAt(i, m);
    } else {
      // cabelo (casca superior) + 2 olhos
      off.set(0, 0.038, -0.017).applyQuaternion(q).multiplyScalar(s);
      pos.set(x + off.x, headY + off.y, z + off.z);
      m.compose(pos, q, scl);
      caps.setMatrixAt(i, m);
      color.set(theme.hair[i % theme.hair.length]);
      caps.setColorAt(i, color);
      for (const ex of [-1, 1]) {
        off.set(0.066 * ex, 0.034, 0.156).applyQuaternion(q).multiplyScalar(s);
        pos.set(x + off.x, headY + off.y, z + off.z);
        m.compose(pos, q, scl);
        eyes.setMatrixAt(eyeIdx++, m);
      }
    }
  }
  if (bodies.instanceColor) bodies.instanceColor.needsUpdate = true;
  if (heads.instanceColor) heads.instanceColor.needsUpdate = true;
  if (caps.instanceColor) caps.instanceColor.needsUpdate = true;
  if (eyes.instanceColor) eyes.instanceColor.needsUpdate = true;
  g.add(bodies, heads, caps);
  if (theme.animal === false) g.add(eyes);

  const p0 = crowd.position || [0, 0, -1.9];
  // ancorado em prop flutuante (convés do navio): acompanha o mesmo balanço 'float'
  g.position.set(p0[0], p0[1] + (onProp ? Math.sin(shotTimeSec * 3) * 0.08 : 0), p0[2]);
  g.scale.setScalar(Math.max(0.001, pop));
  return g;
}
