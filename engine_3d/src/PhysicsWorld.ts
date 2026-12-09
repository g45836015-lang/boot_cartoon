import * as CANNON from 'cannon-es';
import * as THREE from 'three';
import { buildSceneProp, ARCHETYPE_SHAPES } from './Props3D';
import { CharacterPoseInShot, EnvironmentType, ScenePropSpec, ShotSpec } from './types';

export interface StaticColliderBox {
  center: [number, number, number];
  halfExtents: [number, number, number];
}

export interface PropFrameTransform {
  visible: boolean;
  position: [number, number, number];
  quaternion: [number, number, number, number];
}

export interface PropPhysicsMeta {
  isDynamic: boolean;
  centerOffset: [number, number, number];
  halfExtents: [number, number, number];
  frames: PropFrameTransform[];
}

export interface ShotPhysicsBake {
  fps: number;
  totalFrames: number;
  props: PropPhysicsMeta[];
}

export function getEnvironmentColliders(envType: EnvironmentType): StaticColliderBox[] {
  const boxes: StaticColliderBox[] = [];

  // Paredes laterais para manter personagens e objetos dentro do palco visível
  if (envType === 'vault_room') {
    boxes.push({ center: [-2.3, 2.4, -5.0], halfExtents: [0.65, 2.4, 4.2] });
    boxes.push({ center: [2.3, 2.4, -5.0], halfExtents: [0.65, 2.4, 4.2] });
  } else if (envType === 'underground_mine') {
    boxes.push({ center: [-2.75, 2.5, -4.0], halfExtents: [0.5, 2.5, 5.0] });
    boxes.push({ center: [2.75, 2.5, -4.0], halfExtents: [0.5, 2.5, 5.0] });
  } else if (envType === 'bank_counter' || envType === 'bakery_shop') {
    // Balcão central: topo exato em y = 1.13
    boxes.push({ center: [0, 0.565, -0.35], halfExtents: [2.3, 0.565, 0.68] });
    boxes.push({ center: [0, 3.0, -4.5], halfExtents: [12, 3.0, 0.3] });
  } else if (envType === 'office_desk') {
    // Escrivaninha: topo exato em y = 0.98
    boxes.push({ center: [0, 0.49, -0.4], halfExtents: [1.7, 0.49, 0.65] });
    boxes.push({ center: [0, 3.0, -4.2], halfExtents: [11, 3.0, 0.3] });
  } else if (envType === 'government_hall' || envType === 'palace_throne') {
    boxes.push({ center: [0, 3.0, -4.6], halfExtents: [12, 3.0, 0.35] });
  }

  return boxes;
}

export function resolveCharacterPositions(
  characters: CharacterPoseInShot[],
  envType: EnvironmentType,
  shotProg: number
): Array<{ x: number; y: number; z: number; rotY: number }> {
  const out = characters.map((cp) => {
    let x = cp.position[0];
    let y = cp.position[1];
    let z = cp.position[2];
    if (cp.walkEndPosition) {
      x = THREE.MathUtils.lerp(cp.position[0], cp.walkEndPosition[0], shotProg);
      y = THREE.MathUtils.lerp(cp.position[1], cp.walkEndPosition[1], shotProg);
      z = THREE.MathUtils.lerp(cp.position[2], cp.walkEndPosition[2], shotProg);
    }
    return { x, y: Math.max(0, y), z, rotY: cp.rotationY ?? 0 };
  });

  const charRadius = 0.68;
  const minPairDist = charRadius * 2; // 1.36m garante zero colisão entre cabeças/braços

  const staticBoxes = getEnvironmentColliders(envType);

  for (let iter = 0; iter < 6; iter++) {
    // 1) Separação par-a-par entre personagens
    for (let i = 0; i < out.length; i++) {
      for (let j = i + 1; j < out.length; j++) {
        let dx = out[j].x - out[i].x;
        let dz = out[j].z - out[i].z;
        let dist = Math.hypot(dx, dz);
        if (dist < 1e-4) {
          dx = 1;
          dz = 0;
          dist = 1;
        }
        if (dist < minPairDist) {
          const push = (minPairDist - dist) * 0.5 + 0.01;
          const nx = dx / dist;
          const nz = dz / dist;
          out[i].x -= nx * push;
          out[i].z -= nz * push * 0.45;
          out[j].x += nx * push;
          out[j].z += nz * push * 0.45;
        }
      }
    }

    // 2) Impede personagens de entrarem dentro de móveis/paredes estáticos (no plano XZ)
    for (const p of out) {
      for (const box of staticBoxes) {
        if (box.halfExtents[1] * 2 < 0.4) continue;
        const minX = box.center[0] - box.halfExtents[0] - 0.36;
        const maxX = box.center[0] + box.halfExtents[0] + 0.36;
        const minZ = box.center[2] - box.halfExtents[2] - 0.36;
        const maxZ = box.center[2] + box.halfExtents[2] + 0.36;
        if (p.x > minX && p.x < maxX && p.z > minZ && p.z < maxZ) {
          const dLeft = Math.abs(p.x - minX);
          const dRight = Math.abs(maxX - p.x);
          const dBack = Math.abs(p.z - minZ);
          const dFront = Math.abs(maxZ - p.z);
          const m = Math.min(dLeft, dRight, dBack, dFront);
          if (m === dFront) p.z = maxZ;
          else if (m === dBack) p.z = minZ;
          else if (m === dLeft) p.x = minX;
          else p.x = maxX;
        }
      }
      p.x = THREE.MathUtils.clamp(p.x, -2.15, 2.15);
      p.z = THREE.MathUtils.clamp(p.z, -2.6, 1.35);
    }
  }

  return out;
}

function isSpecialNonPhysicsProp(prop: ScenePropSpec): boolean {
  // v10.22 fix: ARQUÉTIPOS COMPOSTOS têm coreografia DETERMINÍSTICA própria
  // (onda avança, prédio desaba, rodas giram — via shotTimeSec) e NÃO podem
  // receber corpo dinâmico do cannon-es: o prédio cairia em cima do PRÓPRIO
  // collider estático e a onda quicaria no chão em vez de avançar. Os dois
  // físicos (collapsible_building/giant_barrel) ganham APENAS colliders
  // estáticos (loop abaixo) para props dinâmicos batarem neles.
  if (prop.type === 'custom_3d' && ARCHETYPE_SHAPES.has(prop.shape || '')) {
    return true;
  }
  if (
    prop.type === 'vault_door' ||
    prop.type === 'warship_fleet' ||
    prop.type === 'ship'
  ) {
    return true;
  }
  if (
    prop.animate === 'hand_off' ||
    prop.animate === 'float' ||
    prop.animate === 'launch_fly' ||
    prop.animate === 'door_open'
  ) {
    return true;
  }
  return false;
}

function getTargetSurfaceY(envType: EnvironmentType, x: number, z: number, reqY: number): number {
  if (reqY > 0.5) return reqY;
  if ((envType === 'bank_counter' || envType === 'bakery_shop') && Math.abs(x) < 2.25 && z > -1.05 && z < 0.35) {
    return 1.13;
  }
  if (envType === 'office_desk' && Math.abs(x) < 1.68 && z > -1.05 && z < 0.25) {
    return 0.98;
  }
  return Math.max(0, reqY);
}

function shouldKeepUpright(type: string): boolean {
  return (
    type === 'chart_up' ||
    type === 'chart_down' ||
    type === 'flower_3d' ||
    type === 'bulb_3d' ||
    type === 'earth_layers' ||
    type === 'crate_stack' ||
    type === 'cheese_pile' ||
    type === 'mine_cart' ||
    type === 'computer_3d' ||
    type === 'red_button' ||
    type === 'bottle_3d' ||
    type === 'pastry_cake' ||
    type === 'mansion_3d' ||
    type === 'globe' ||
    type === 'trophy' ||
    type === 'flag_3d' ||
    type === 'cannon_3d' ||
    type === 'rocket'
  );
}

export function simulateShotPhysics(shot: ShotSpec, fps: number): ShotPhysicsBake {
  const shotDur = Math.max(0.2, shot.endSec - shot.startSec);
  const totalFrames = Math.max(2, Math.ceil(shotDur * fps) + 2);

  const world = new CANNON.World({
    gravity: new CANNON.Vec3(0, -16.5, 0),
    allowSleep: false,
  });
  world.broadphase = new CANNON.SAPBroadphase(world);

  const defaultMat = new CANNON.Material('cartoon');
  const contactMat = new CANNON.ContactMaterial(defaultMat, defaultMat, {
    friction: 0.56,
    restitution: 0.36,
  });
  world.addContactMaterial(contactMat);
  world.defaultContactMaterial = contactMat;

  // Chão infinito y = 0
  const groundBody = new CANNON.Body({ mass: 0, material: defaultMat });
  groundBody.addShape(new CANNON.Plane());
  groundBody.quaternion.setFromEuler(-Math.PI / 2, 0, 0);
  world.addBody(groundBody);

  // Colisores estáticos de móveis/paredes do cenário
  for (const box of getEnvironmentColliders(shot.environment)) {
    const b = new CANNON.Body({
      mass: 0,
      material: defaultMat,
      position: new CANNON.Vec3(box.center[0], box.center[1], box.center[2]),
    });
    b.addShape(new CANNON.Box(new CANNON.Vec3(box.halfExtents[0], box.halfExtents[1], box.halfExtents[2])));
    world.addBody(b);
  }

  // v10.22 item 1: arquétipos COMPOSTOS registrados no mundo cannon-es —
  // collapsible_building (blocos derrubáveis) e giant_barrel viram colisores
  // estáticos: props dinâmicos (destroços, marteladas, onda) batem neles de verdade
  for (const pr of shot.props || []) {
    if (!pr || pr.type !== 'custom_3d' || !pr.shape) continue;
    if (pr.shape !== 'collapsible_building' && pr.shape !== 'giant_barrel') continue;
    const p0 = pr.position || [0, 0, 0];
    const scl = Math.max(0.6, Math.min(1.8, pr.scale ?? 1));
    const half = pr.shape === 'giant_barrel' ? [0.75, 1.3, 0.75] : [0.85, 1.0, 0.72];
    const bb = new CANNON.Body({
      mass: 0,
      material: defaultMat,
      position: new CANNON.Vec3(p0[0], (half[1] * scl), p0[2]),
    });
    bb.addShape(new CANNON.Box(new CANNON.Vec3(half[0] * scl, half[1] * scl, half[2] * scl)));
    world.addBody(bb);
  }

  // Corpos cinemáticos para os personagens (evita qualquer prop entrar dentro de personagem!)
  const charBodies: CANNON.Body[] = [];
  const initCharPos = resolveCharacterPositions(shot.characters, shot.environment, 0);
  for (const cp of initCharPos) {
    const cb = new CANNON.Body({
      type: CANNON.Body.KINEMATIC,
      mass: 0,
      material: defaultMat,
      position: new CANNON.Vec3(cp.x, cp.y + 0.95, cp.z),
    });
    cb.addShape(new CANNON.Cylinder(0.46, 0.46, 1.9, 10));
    world.addBody(cb);
    charBodies.push(cb);
  }

  // Medição real da Box3 de cada prop da tomada
  const propMetas: PropPhysicsMeta[] = [];
  const propBodies: Array<{
    idx: number;
    body: CANNON.Body | null;
    triggerSec: number;
    spawned: boolean;
    dropPos: [number, number, number];
    spinVelY: number;
    meta: PropPhysicsMeta;
  }> = [];

  const placedXZ: Array<{ x: number; z: number; r: number }> = [];

  shot.props.forEach((prop, idx) => {
    const special = isSpecialNonPhysicsProp(prop);
    const sample = buildSceneProp(prop, 0, fps, true);
    sample.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(sample);
    const size = new THREE.Vector3();
    const center = new THREE.Vector3();
    box.getSize(size);
    box.getCenter(center);

    const hx = Math.max(0.12, size.x * 0.5);
    const hy = Math.max(0.1, size.y * 0.5);
    const hz = Math.max(0.12, size.z * 0.5);

    const meta: PropPhysicsMeta = {
      isDynamic: !special,
      centerOffset: [center.x, center.y, center.z],
      halfExtents: [hx, hy, hz],
      frames: [],
    };
    propMetas.push(meta);

    if (special) {
      propBodies.push({
        idx,
        body: null,
        triggerSec: 0,
        spawned: true,
        dropPos: prop.position,
        spinVelY: 0,
        meta,
      });
      return;
    }

    // Evita spawn exatamente em cima de outro prop ou dentro de personagem no plano XZ
    let px = prop.position[0];
    let pz = prop.position[2];
    const pr = Math.max(hx, hz) + 0.08;
    for (const cp of initCharPos) {
      const dx = px - cp.x;
      const dz = pz - cp.z;
      const d = Math.hypot(dx, dz);
      const minD = 0.52 + pr;
      if (d < minD) {
        if (d < 1e-3) {
          px = cp.x + (cp.x <= 0 ? minD : -minD);
        } else {
          px = cp.x + (dx / d) * minD;
          pz = cp.z + (dz / d) * minD;
        }
      }
    }
    for (const prev of placedXZ) {
      const dx = px - prev.x;
      const dz = pz - prev.z;
      const d = Math.hypot(dx, dz);
      const minD = prev.r + pr;
      if (d < minD) {
        if (d < 1e-3) {
          px += minD;
        } else {
          px = prev.x + (dx / d) * minD;
          pz = prev.z + (dz / d) * minD;
        }
      }
    }
    px = THREE.MathUtils.clamp(px, -1.9, 1.9);
    pz = THREE.MathUtils.clamp(pz, -2.5, 0.85);
    placedXZ.push({ x: px, z: pz, r: pr });

    const surfY = getTargetSurfaceY(shot.environment, px, pz, prop.position[1]);
    // Props com bounce_in (ou entrada padrão) caem do alto e quicam; props grandes pesados caem de altura menor
    const isHeavy = prop.type === 'crate_stack' || prop.type === 'cheese_pile' || prop.type === 'earth_layers' || prop.type === 'mine_cart' || prop.type === 'mansion_3d';
    const dropHeight = prop.animate === 'none' ? 0.05 : isHeavy ? 0.48 : 0.92;
    const centerY = surfY + (center.y - box.min.y) + dropHeight;

    const mass = isHeavy ? 5.0 : 1.6;
    const body = new CANNON.Body({
      mass,
      material: defaultMat,
      linearDamping: 0.2,
      angularDamping: 0.48,
      position: new CANNON.Vec3(px, centerY, pz),
    });
    body.addShape(new CANNON.Box(new CANNON.Vec3(hx, hy, hz)));
    // Pequena inclinação inicial determinística para pouso orgânico
    const seedTilt = prop.animate === 'none' || shouldKeepUpright(prop.type) ? 0 : ((idx % 2 === 0 ? 1 : -1) * 0.08);
    body.quaternion.setFromEuler(seedTilt * 0.6, prop.rotationY ?? 0, seedTilt);

    if (shouldKeepUpright(prop.type)) {
      body.angularFactor.set(0.08, 1.0, 0.08);
    } else {
      body.angularFactor.set(0.42, 1.0, 0.42);
    }

    const trigOff = Math.max(0, (prop.triggerSec ?? shot.startSec) - shot.startSec);
    const spinVelY = prop.animate === 'spin' ? 1.8 : 0;

    propBodies.push({
      idx,
      body,
      triggerSec: trigOff,
      spawned: false,
      dropPos: [px, centerY, pz],
      spinVelY,
      meta,
    });
  });

  // Simula quadro a quadro (determinístico!)
  const dt = 1 / fps;
  for (let f = 0; f < totalFrames; f++) {
    const t = f * dt;
    const prog = THREE.MathUtils.clamp(t / shotDur, 0, 1);

    // Atualiza posições cinemáticas dos personagens
    const curChars = resolveCharacterPositions(shot.characters, shot.environment, prog);
    for (let i = 0; i < charBodies.length && i < curChars.length; i++) {
      charBodies[i].position.set(curChars[i].x, curChars[i].y + 0.95, curChars[i].z);
    }

    // Spawna cada prop no seu triggerSec
    for (const pb of propBodies) {
      if (pb.body && !pb.spawned && t >= pb.triggerSec - 1e-4) {
        pb.body.position.set(pb.dropPos[0], pb.dropPos[1], pb.dropPos[2]);
        pb.body.velocity.set(0, -1.75, 0);
        if (pb.spinVelY !== 0) {
          pb.body.angularVelocity.set(0, pb.spinVelY, 0);
        } else {
          // Micro torque natural ao soltar o objeto
          const sgn = pb.idx % 2 === 0 ? 1 : -1;
          pb.body.angularVelocity.set(sgn * 0.35, sgn * 0.45, -sgn * 0.28);
        }
        world.addBody(pb.body);
        pb.spawned = true;
      }
    }

    // Passo físico com 2 sub-steps para colisão ultra-limpa sem penetração
    world.step(dt / 2, dt / 2, 2);
    world.step(dt / 2, dt / 2, 2);

    // Registra frame exato de cada prop
    for (const pb of propBodies) {
      if (!pb.body) {
        pb.meta.frames.push({
          visible: true,
          position: [pb.dropPos[0], pb.dropPos[1], pb.dropPos[2]],
          quaternion: [0, 0, 0, 1],
        });
        continue;
      }
      if (!pb.spawned) {
        pb.meta.frames.push({
          visible: false,
          position: pb.dropPos,
          quaternion: [0, 0, 0, 1],
        });
        continue;
      }
      if (pb.spinVelY !== 0) {
        pb.body.angularVelocity.y = pb.spinVelY;
      }
      pb.meta.frames.push({
        visible: true,
        position: [pb.body.position.x, pb.body.position.y, pb.body.position.z],
        quaternion: [pb.body.quaternion.x, pb.body.quaternion.y, pb.body.quaternion.z, pb.body.quaternion.w],
      });
    }
  }

  return {
    fps,
    totalFrames,
    props: propMetas,
  };
}
