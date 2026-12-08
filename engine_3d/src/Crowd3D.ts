import * as THREE from 'three';
import { CrowdSpec } from './types';

// v10.17 item 3: MULTIDÕES LEVES — N bonequinhos em 2 draw calls (bodies + heads
// como InstancedMesh), seguro para o --gl=swiftshader do GitHub Actions.
// Variação procedural por instância: cor de roupa, tom de pele, altura e fase de
// animação desfasada (balanço contínuo + pulos de comemoração em 1 de cada 3).
const SHIRTS = ['#16a34a', '#2563eb', '#dc2626', '#ca8a04', '#7c3aed', '#0891b2', '#db2777', '#ea580c'];
const SKINS = ['#f2c19a', '#d9a066', '#8d5a2b', '#f5d0b0'];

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

  const n = Math.max(4, Math.min(120, Math.round(crowd.count || 12)));
  const bodyGeo = new THREE.CapsuleGeometry(0.16, 0.34, 4, 10);
  const headGeo = new THREE.SphereGeometry(0.145, 10, 8);
  const bodies = new THREE.InstancedMesh(bodyGeo, new THREE.MeshStandardMaterial({ roughness: 0.55 }), n);
  const heads = new THREE.InstancedMesh(headGeo, new THREE.MeshStandardMaterial({ roughness: 0.6 }), n);

  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const pos = new THREE.Vector3();
  const scl = new THREE.Vector3();
  const color = new THREE.Color();
  const up = new THREE.Vector3(0, 1, 0);

  // pop-in elástico idêntico aos props: 0 -> 1.15 -> 1.0 em 0.35s
  let pop = 1;
  if (dt >= 0 && dt < 0.35) {
    const x = dt / 0.35;
    pop = x < 0.5 ? (x / 0.5) * 1.15 : 1.15 - 0.15 * ((x - 0.5) / 0.5);
  }

  const onProp = crowd.formation === 'on_prop';
  const baseY = onProp ? 0.5 : 0;
  for (let i = 0; i < n; i++) {
    let x = 0;
    let z = 0;
    const r1 = hash(i);
    const r2 = hash(i + 99);
    if (crowd.formation === 'line') {
      x = (i % 8 - 3.5) * 0.44 + (r1 - 0.5) * 0.08;
      z = -Math.floor(i / 8) * 0.52 + (r2 - 0.5) * 0.08;
    } else if (crowd.formation === 'circle') {
      const ang = (i / n) * Math.PI * 2;
      const rad = 1.55 + (r1 - 0.5) * 0.2;
      x = Math.cos(ang) * rad;
      z = Math.sin(ang) * rad;
    } else if (onProp) {
      x = (i % 6 - 2.5) * 0.3 + (r1 - 0.5) * 0.06;
      z = -Math.floor(i / 6) * 0.34 + (r2 - 0.5) * 0.06;
    } else {
      // 'crowd': dispersão orgânica em espiral de ângulo áureo
      const ang = i * 2.399963;
      const rad = 1.7 * Math.sqrt((i + 0.5) / n);
      x = Math.cos(ang) * rad + (r1 - 0.5) * 0.18;
      z = Math.sin(ang) * rad + (r2 - 0.5) * 0.18;
    }
    const s = 0.82 + hash(i + 7) * 0.3;
    const bob = Math.sin(shotTimeSec * 4 + i * 1.37) * 0.04;
    const cheer = i % 3 === 0 ? Math.max(0, Math.sin(shotTimeSec * 3 + i * 2.1)) * 0.16 : 0;
    const y = baseY + bob + cheer;
    q.setFromAxisAngle(up, hash(i + 13) * Math.PI * 2);
    pos.set(x, y + 0.4 * s, z);
    scl.set(s, s, s);
    m.compose(pos, q, scl);
    bodies.setMatrixAt(i, m);
    color.set(SHIRTS[i % SHIRTS.length]);
    bodies.setColorAt(i, color);
    pos.set(x, y + 0.78 * s, z);
    m.compose(pos, q, scl);
    heads.setMatrixAt(i, m);
    color.set(SKINS[i % SKINS.length]);
    heads.setColorAt(i, color);
  }
  if (bodies.instanceColor) bodies.instanceColor.needsUpdate = true;
  if (heads.instanceColor) heads.instanceColor.needsUpdate = true;
  g.add(bodies, heads);

  const p0 = crowd.position || [0, 0, -1.9];
  // ancorado em prop flutuante (convés do navio): acompanha o mesmo balanço 'float'
  g.position.set(p0[0], p0[1] + (onProp ? Math.sin(shotTimeSec * 3) * 0.08 : 0), p0[2]);
  g.scale.setScalar(Math.max(0.001, pop));
  return g;
}
