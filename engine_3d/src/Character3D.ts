import * as THREE from 'three';
import { getFaceTexture } from './FaceAtlas';
import {
  CharacterSpec,
  ExpressionName,
  FaceExtra,
  GestureName,
  OutfitStyle,
} from './types';

export interface Eye3DRig {
  group: THREE.Group;
  pupilGroup: THREE.Group;
  upperLid: THREE.Mesh;
}

export interface RiggedCharacter {
  root: THREE.Group;
  headMesh: THREE.Mesh;
  headGroup: THREE.Group;
  torsoGroup: THREE.Group;
  leftArm: THREE.Group;
  rightArm: THREE.Group;
  leftElbow: THREE.Group;
  rightElbow: THREE.Group;
  leftHandAnchor: THREE.Group;
  rightHandAnchor: THREE.Group;
  twoHandAnchor: THREE.Group;
  leftLeg: THREE.Group;
  rightLeg: THREE.Group;
  leftKnee: THREE.Group;
  rightKnee: THREE.Group;
  leftEye: Eye3DRig;
  rightEye: Eye3DRig;
  leftBrow: THREE.Mesh;
  rightBrow: THREE.Mesh;
  skinColor: string;
}

let cachedContactShadowTex: THREE.CanvasTexture | null = null;
function getContactShadowTexture(): THREE.CanvasTexture {
  if (cachedContactShadowTex) return cachedContactShadowTex;
  const c = document.createElement('canvas');
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext('2d')!;
  const grad = ctx.createRadialGradient(64, 64, 6, 64, 64, 60);
  grad.addColorStop(0, 'rgba(15, 23, 42, 0.45)');
  grad.addColorStop(0.55, 'rgba(15, 23, 42, 0.22)');
  grad.addColorStop(1, 'rgba(15, 23, 42, 0.0)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  cachedContactShadowTex = tex;
  return tex;
}

let cachedFabricBump: THREE.CanvasTexture | null = null;
function getFabricBumpTexture(): THREE.CanvasTexture {
  if (cachedFabricBump) return cachedFabricBump;
  const c = document.createElement('canvas');
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#808080';
  ctx.fillRect(0, 0, 128, 128);
  for (let y = 0; y < 128; y += 4) {
    ctx.fillStyle = y % 8 === 0 ? 'rgba(255,255,255,0.12)' : 'rgba(0,0,0,0.12)';
    ctx.fillRect(0, y, 128, 2);
  }
  for (let x = 0; x < 128; x += 4) {
    ctx.fillStyle = x % 8 === 0 ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.08)';
    ctx.fillRect(x, 0, 2, 128);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 4);
  cachedFabricBump = tex;
  return tex;
}

function normalizeOutfitStyle(raw: string | undefined, acc: Set<string>): OutfitStyle {
  if (raw === 'suit_formal' || raw === 'suit' || acc.has('suit_tie')) return 'suit';
  if (raw === 'overalls' || raw === 'guard' || raw === 'prisoner' || raw === 'king') return raw;
  if (acc.has('crown')) return 'king';
  return 'casual';
}

const outfitTextureCache = new Map<string, THREE.CanvasTexture>();
function makeWrappedOutfitTexture(shirtColor: string, style: OutfitStyle): THREE.CanvasTexture {
  const key = `v9_${shirtColor}_${style}`;
  const hit = outfitTextureCache.get(key);
  if (hit) return hit;

  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const ctx = c.getContext('2d')!;

  ctx.fillStyle = shirtColor;
  ctx.fillRect(0, 0, 512, 512);

  const vGrad = ctx.createLinearGradient(0, 0, 0, 512);
  vGrad.addColorStop(0, 'rgba(255,255,255,0.1)');
  vGrad.addColorStop(0.55, 'rgba(0,0,0,0)');
  vGrad.addColorStop(1, 'rgba(0,0,0,0.18)');
  ctx.fillStyle = vGrad;
  ctx.fillRect(0, 0, 512, 512);

  if (style === 'suit') {
    ctx.fillStyle = '#f8fafc';
    ctx.beginPath();
    ctx.moveTo(205, 45);
    ctx.lineTo(307, 45);
    ctx.lineTo(256, 220);
    ctx.closePath();
    ctx.fill();

    // Lapelas
    ctx.fillStyle = 'rgba(0,0,0,0.22)';
    ctx.beginPath();
    ctx.moveTo(190, 45);
    ctx.lineTo(212, 45);
    ctx.lineTo(256, 236);
    ctx.lineTo(232, 236);
    ctx.closePath();
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(322, 45);
    ctx.lineTo(300, 45);
    ctx.lineTo(256, 236);
    ctx.lineTo(280, 236);
    ctx.closePath();
    ctx.fill();

    // Gravata vermelha elegante
    ctx.fillStyle = '#dc2626';
    ctx.beginPath();
    ctx.moveTo(244, 65);
    ctx.lineTo(268, 65);
    ctx.lineTo(274, 248);
    ctx.lineTo(256, 278);
    ctx.lineTo(238, 248);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = '#7f1d1d';
    ctx.lineWidth = 3;
    ctx.stroke();

    ctx.fillStyle = '#0f172a';
    for (const by of [305, 360]) {
      ctx.beginPath();
      ctx.arc(256, by, 8, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = '#facc15';
    ctx.fillRect(160, 175, 42, 16);
  } else if (style === 'overalls') {
    ctx.fillStyle = '#2563eb';
    ctx.fillRect(0, 220, 512, 292);
    ctx.fillRect(185, 90, 142, 160);
    ctx.fillRect(185, 0, 28, 120);
    ctx.fillRect(299, 0, 28, 120);
    ctx.fillStyle = '#facc15';
    ctx.beginPath();
    ctx.arc(199, 118, 10, 0, Math.PI * 2);
    ctx.arc(313, 118, 10, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = '#1e3a8a';
    ctx.lineWidth = 4;
    ctx.strokeRect(216, 150, 80, 58);
  } else if (style === 'guard') {
    ctx.fillStyle = '#1e3a8a';
    ctx.fillRect(0, 0, 512, 512);
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(246, 50, 20, 390);
    ctx.strokeStyle = '#93c5fd';
    ctx.lineWidth = 3.5;
    ctx.strokeRect(162, 150, 64, 58);
    ctx.strokeRect(286, 150, 64, 58);
    ctx.fillStyle = '#facc15';
    ctx.beginPath();
    ctx.arc(194, 122, 18, 0, Math.PI * 2);
    ctx.fill();
  } else if (style === 'prisoner') {
    ctx.fillStyle = '#ea580c';
    ctx.fillRect(0, 0, 512, 512);
    ctx.strokeStyle = '#7c2d12';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(256, 40);
    ctx.lineTo(256, 420);
    ctx.stroke();
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(282, 130, 74, 34);
    ctx.fillStyle = '#111827';
    ctx.font = 'bold 20px monospace';
    ctx.fillText('2401', 294, 154);
  } else if (style === 'king') {
    ctx.fillStyle = '#facc15';
    ctx.fillRect(242, 0, 28, 512);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 440, 512, 72);
  } else {
    // Camisa casual estilizada com carcela, botões, bolsinho e zíper/cordão de moletom
    ctx.fillStyle = 'rgba(255,255,255,0.22)';
    ctx.fillRect(249, 55, 14, 340);
    ctx.fillStyle = '#f8fafc';
    for (const by of [118, 195, 275]) {
      ctx.beginPath();
      ctx.arc(256, by, 7, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.strokeStyle = 'rgba(0,0,0,0.18)';
    ctx.lineWidth = 3.5;
    ctx.strokeRect(165, 145, 58, 56);
  }

  ctx.fillStyle = '#1e293b';
  ctx.fillRect(0, 392, 512, 34);
  ctx.fillStyle = '#fbbf24';
  ctx.beginPath();
  ctx.roundRect(236, 390, 40, 38, 6);
  ctx.fill();

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  outfitTextureCache.set(key, tex);
  return tex;
}

function createEye3D(
  x: number,
  y: number,
  z: number,
  irisColor: string,
  skinMat: THREE.Material
): Eye3DRig {
  const group = new THREE.Group();
  group.position.set(x, y, z);
  group.rotation.y = x < 0 ? -0.22 : 0.22;

  const scleraMat = new THREE.MeshStandardMaterial({
    color: '#ffffff',
    roughness: 0.08,
    metalness: 0.0,
  });
  const sclera = new THREE.Mesh(new THREE.SphereGeometry(0.108, 22, 18), scleraMat);
  sclera.scale.set(0.92, 1.08, 0.72);
  group.add(sclera);

  const pupilGroup = new THREE.Group();
  pupilGroup.position.set(0, 0, 0.068);

  const irisMat = new THREE.MeshStandardMaterial({
    color: irisColor,
    roughness: 0.2,
    metalness: 0.05,
  });
  const iris = new THREE.Mesh(new THREE.SphereGeometry(0.056, 18, 16), irisMat);
  iris.scale.set(1.0, 1.08, 0.35);
  pupilGroup.add(iris);

  const pupilMat = new THREE.MeshBasicMaterial({ color: '#0b1120' });
  const pupil = new THREE.Mesh(new THREE.SphereGeometry(0.036, 16, 14), pupilMat);
  pupil.position.z = 0.008;
  pupil.scale.set(1.0, 1.08, 0.35);
  pupilGroup.add(pupil);

  const catchMat = new THREE.MeshBasicMaterial({ color: '#ffffff' });
  const c1 = new THREE.Mesh(new THREE.SphereGeometry(0.015, 10, 10), catchMat);
  c1.position.set(-0.019, 0.021, 0.018);
  const c2 = new THREE.Mesh(new THREE.SphereGeometry(0.008, 8, 8), catchMat);
  c2.position.set(0.015, -0.014, 0.018);
  pupilGroup.add(c1, c2);

  group.add(pupilGroup);

  const upperLid = new THREE.Mesh(
    new THREE.SphereGeometry(0.118, 20, 14, 0, Math.PI * 2, 0, Math.PI * 0.52),
    skinMat
  );
  upperLid.scale.set(0.95, 1.1, 0.78);
  upperLid.rotation.x = -0.88;
  group.add(upperLid);

  return { group, pupilGroup, upperLid };
}

export function buildCharacter3D(spec: CharacterSpec): RiggedCharacter {
  const root = new THREE.Group();
  // Tons de pele humanos quentes e estilizados (com contraste natural entre personagens)
  const defaultSkin = spec.id === 'npc' ? '#dfaa84' : '#f6c7a8';
  const skinColor = spec.skinColor || defaultSkin;
  // v10.18 (5): cor da roupa mapeada ao PAPEL (estudante, ferroviário, diretor...)
  const _roleKey = String(spec.role || '').toLowerCase();
  const _ROLE_SHIRTS: Record<string, string> = {
    estudante: '#2563eb', student: '#2563eb', aluna: '#2563eb',
    ferroviario: '#0f766e', 'railway worker': '#0f766e', maquinista: '#0f766e', engineer: '#0f766e',
    diretor: '#1e293b', director: '#1e293b', principal: '#1e293b', oficial: '#334155', official: '#334155',
    'cheese maker': '#f59e0b', padeiro: '#d97706', baker: '#d97706', mercador: '#b45309', merchant: '#b45309',
  };
  const _roleShirt = Object.keys(_ROLE_SHIRTS).find((k) => _roleKey.includes(k));
  const shirtColor = (_roleShirt ? _ROLE_SHIRTS[_roleShirt] : undefined) || spec.shirtColor || '#22c55e';
  const pantsColor = spec.pantsColor || '#1e293b';
  const acc = new Set(spec.accessories || []);
  const outfitStyle = normalizeOutfitStyle(spec.outfitStyle as string, acc);

  const fabricBump = getFabricBumpTexture();

  const skinMat = new THREE.MeshStandardMaterial({
    color: skinColor,
    roughness: 0.44,
    metalness: 0.0,
  });
  const pantsMat = new THREE.MeshStandardMaterial({
    color: pantsColor,
    roughness: 0.72,
    bumpMap: fabricBump,
    bumpScale: 0.008,
  });
  const armBaseMat =
    outfitStyle === 'suit' || outfitStyle === 'guard' || outfitStyle === 'king'
      ? new THREE.MeshStandardMaterial({
          color: shirtColor,
          roughness: 0.68,
          bumpMap: fabricBump,
          bumpScale: 0.008,
        })
      : skinMat; // Camisa de manga curta mostra antebraço humano quente!

  // Sombra de contato suave embaixo do personagem
  const contactShadow = new THREE.Mesh(
    new THREE.CircleGeometry(0.5, 24),
    new THREE.MeshBasicMaterial({
      map: getContactShadowTexture(),
      transparent: true,
      depthWrite: false,
    })
  );
  contactShadow.rotation.x = -Math.PI / 2;
  contactShadow.position.y = 0.005;
  root.add(contactShadow);

  // Pernas articuladas (coxa -> joelho -> canela -> tênis)
  const shoeMat = new THREE.MeshStandardMaterial({
    color: outfitStyle === 'suit' ? '#0f172a' : '#1e293b',
    roughness: 0.34,
  });
  const soleMat = new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.48 });

  const makeLeg = (xOffset: number) => {
    const hip = new THREE.Group();
    hip.position.set(xOffset, 0.72, 0);

    const thigh = new THREE.Mesh(new THREE.CapsuleGeometry(0.056, 0.25, 8, 14), pantsMat);
    thigh.position.y = -0.17;
    thigh.castShadow = true;
    hip.add(thigh);

    const knee = new THREE.Group();
    knee.position.set(0, -0.34, 0);
    hip.add(knee);

    const shin = new THREE.Mesh(new THREE.CapsuleGeometry(0.048, 0.24, 8, 14), pantsMat);
    shin.position.y = -0.15;
    shin.castShadow = true;
    knee.add(shin);

    const shoe = new THREE.Mesh(new THREE.CapsuleGeometry(0.084, 0.12, 10, 16), shoeMat);
    shoe.rotation.x = Math.PI / 2;
    shoe.position.set(0, -0.29, 0.06);
    shoe.castShadow = true;
    knee.add(shoe);

    if (outfitStyle !== 'suit') {
      const toeCap = new THREE.Mesh(
        new THREE.SphereGeometry(0.082, 14, 12, 0, Math.PI * 2, 0, Math.PI * 0.5),
        soleMat
      );
      toeCap.rotation.x = Math.PI / 2;
      toeCap.position.set(0, -0.295, 0.12);
      toeCap.scale.set(0.98, 0.9, 0.8);
      knee.add(toeCap);
    }

    const sole = new THREE.Mesh(new THREE.CapsuleGeometry(0.072, 0.14, 6, 12), soleMat);
    sole.rotation.x = Math.PI / 2;
    sole.scale.set(1.08, 1.0, 0.32);
    sole.position.set(0, -0.365, 0.065);
    knee.add(sole);

    return { hip, knee };
  };

  const leftLegRig = makeLeg(-0.13);
  const rightLegRig = makeLeg(0.13);
  root.add(leftLegRig.hip, rightLegRig.hip);

  // Tronco orgânico LatheGeometry com cintura, peito e gola 3D
  const torsoGroup = new THREE.Group();
  torsoGroup.position.set(0, 0.72, 0);

  const pelvis = new THREE.Mesh(new THREE.SphereGeometry(0.245, 22, 14), pantsMat);
  pelvis.scale.set(1.06, 0.58, 0.95);
  pelvis.position.y = 0.08;
  pelvis.castShadow = true;
  torsoGroup.add(pelvis);

  const outfitTex = makeWrappedOutfitTexture(shirtColor, outfitStyle);
  const shirtMat = new THREE.MeshStandardMaterial({
    map: outfitTex,
    roughness: 0.7,
    metalness: 0.02,
    bumpMap: fabricBump,
    bumpScale: 0.008,
  });

  const lathePts = [
    new THREE.Vector2(0.01, 0.07),
    new THREE.Vector2(0.23, 0.08),
    new THREE.Vector2(0.275, 0.22),
    new THREE.Vector2(0.265, 0.48),
    new THREE.Vector2(0.248, 0.72),
    new THREE.Vector2(0.16, 0.81),
    new THREE.Vector2(0.01, 0.83),
  ];
  const chest = new THREE.Mesh(new THREE.LatheGeometry(lathePts, 28), shirtMat);
  chest.rotation.y = Math.PI;
  chest.castShadow = true;
  chest.receiveShadow = true;
  torsoGroup.add(chest);

  // Pescoço humano curto + gola 3D
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.10, 0.12, 0.14, 16), skinMat);
  neck.position.set(0, 0.86, 0);
  torsoGroup.add(neck);

  const collarMat = new THREE.MeshStandardMaterial({
    color: outfitStyle === 'suit' ? '#f8fafc' : shirtColor,
    roughness: 0.62,
  });
  const collar = new THREE.Mesh(new THREE.TorusGeometry(0.135, 0.036, 10, 22), collarMat);
  collar.rotation.x = Math.PI / 2;
  collar.position.set(0, 0.81, 0);
  torsoGroup.add(collar);

  if (acc.has('scarf')) {
    const scarfMat = new THREE.MeshStandardMaterial({
      color: '#ef4444',
      roughness: 0.78,
      bumpMap: fabricBump,
      bumpScale: 0.01,
    });
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.20, 0.062, 12, 26), scarfMat);
    ring.rotation.x = Math.PI / 2;
    ring.position.set(0, 0.80, 0);
    const tail = new THREE.Mesh(new THREE.CapsuleGeometry(0.048, 0.19, 8, 12), scarfMat);
    tail.position.set(0.13, 0.64, 0.23);
    tail.rotation.z = -0.25;
    torsoGroup.add(ring, tail);
  }

  // Braços articulados com ombro -> braço -> cotovelo -> antebraço -> mão com polegar!
  const sleeveMat = new THREE.MeshStandardMaterial({
    color: shirtColor,
    roughness: 0.7,
    bumpMap: fabricBump,
    bumpScale: 0.008,
  });

  const makeArm = (xOffset: number) => {
    const shoulder = new THREE.Group();
    shoulder.position.set(xOffset, 0.69, 0);

    const sleeve = new THREE.Mesh(new THREE.CapsuleGeometry(0.068, 0.12, 8, 14), sleeveMat);
    sleeve.position.y = -0.06;
    sleeve.castShadow = true;
    shoulder.add(sleeve);

    const upperArm = new THREE.Mesh(new THREE.CapsuleGeometry(0.048, 0.18, 8, 14), armBaseMat);
    upperArm.position.y = -0.15;
    upperArm.castShadow = true;
    shoulder.add(upperArm);

    const elbow = new THREE.Group();
    elbow.position.set(0, -0.27, 0);
    shoulder.add(elbow);

    const forearm = new THREE.Mesh(new THREE.CapsuleGeometry(0.043, 0.18, 8, 14), armBaseMat);
    forearm.position.y = -0.14;
    forearm.castShadow = true;
    elbow.add(forearm);

    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.082, 16, 16), skinMat);
    hand.position.y = -0.28;
    hand.castShadow = true;
    elbow.add(hand);

    const thumb = new THREE.Mesh(new THREE.CapsuleGeometry(0.024, 0.04, 6, 10), skinMat);
    thumb.position.set(xOffset < 0 ? 0.06 : -0.06, -0.25, 0.045);
    thumb.rotation.z = xOffset < 0 ? -0.55 : 0.55;
    thumb.rotation.x = 0.45;
    elbow.add(thumb);

    const handAnchor = new THREE.Group();
    handAnchor.position.set(0, -0.30, 0.075);
    elbow.add(handAnchor);

    return { shoulder, elbow, handAnchor };
  };

  const left = makeArm(-0.31);
  const right = makeArm(0.31);
  torsoGroup.add(left.shoulder, right.shoulder);

  const twoHandAnchor = new THREE.Group();
  twoHandAnchor.position.set(0, 0.45, 0.46);
  torsoGroup.add(twoHandAnchor);

  // Cabeça estilizada com pele humana quente, orelhas, nariz, olhos 3D, sobrancelhas e cabelo!
  const headGroup = new THREE.Group();
  headGroup.position.set(0, 1.37, 0);

  const faceTex = getFaceTexture('neutral', 'none', skinColor, false, true, 0);
  const headMat = new THREE.MeshStandardMaterial({
    map: faceTex,
    roughness: 0.44,
    metalness: 0.0,
  });
  const headMesh = new THREE.Mesh(new THREE.SphereGeometry(0.53, 36, 32), headMat);
  headMesh.rotation.y = -Math.PI / 2;
  headMesh.castShadow = true;
  headMesh.receiveShadow = true;
  headGroup.add(headMesh);

  for (const ex of [-0.515, 0.515]) {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.095, 16, 14), skinMat);
    ear.scale.set(0.52, 1.0, 0.82);
    ear.position.set(ex, -0.01, -0.02);
    ear.castShadow = true;
    headGroup.add(ear);
  }

  const nose = new THREE.Mesh(new THREE.SphereGeometry(0.056, 16, 14), skinMat);
  nose.scale.set(1.08, 0.86, 0.96);
  nose.position.set(0, -0.045, 0.538);
  nose.castShadow = true;
  headGroup.add(nose);

  const irisHex = spec.id === 'hero' ? '#2563eb' : spec.id === 'npc' ? '#4f46e5' : '#451a03';
  const leftEye = createEye3D(-0.165, 0.065, 0.468, irisHex, skinMat);
  const rightEye = createEye3D(0.165, 0.065, 0.468, irisHex, skinMat);
  headGroup.add(leftEye.group, rightEye.group);

  const browMat = new THREE.MeshStandardMaterial({ color: '#1e1b18', roughness: 0.55 });
  const leftBrow = new THREE.Mesh(new THREE.CapsuleGeometry(0.022, 0.11, 6, 10), browMat);
  leftBrow.rotation.z = Math.PI / 2;
  leftBrow.position.set(-0.165, 0.215, 0.484);
  const rightBrow = new THREE.Mesh(new THREE.CapsuleGeometry(0.022, 0.11, 6, 10), browMat);
  rightBrow.rotation.z = Math.PI / 2;
  rightBrow.position.set(0.165, 0.215, 0.484);
  headGroup.add(leftBrow, rightBrow);

  // Cabelo esculpido (casca estilizada atrás + mechas/franja na frente!)
  const hairColor = spec.id === 'npc' ? '#27272a' : '#3b2416';
  const hairMat = new THREE.MeshStandardMaterial({ color: hairColor, roughness: 0.58 });
  // v10.18 (5): variedade — cabelo longo/rabo de cavalo para papéis femininos
  const _roleLow = String(spec.role || '').toLowerCase();
  const isFemale = /estudante|student|menina|girl|mulher|woman|female|professora|teacher|rainha|queen|princesa|princess|senhora|dama/.test(_roleLow);

  if (!acc.has('beret') && !acc.has('crown') && !acc.has('chef_hat') && !acc.has('hard_hat') && !acc.has('cap')) {
    // Calota traseira + topo estilizado + mechas frontais
    const hairCap = new THREE.Mesh(
      new THREE.SphereGeometry(0.548, 28, 20, 0, Math.PI * 2, 0, Math.PI * 0.46),
      hairMat
    );
    hairCap.rotation.x = -0.32;
    hairCap.position.set(0, 0.03, -0.04);
    hairCap.castShadow = true;
    headGroup.add(hairCap);

    if (isFemale) {
      // v10.18 (5): cabelo comprido + rabos de cavalo laterais
      const backHair = new THREE.Mesh(new THREE.SphereGeometry(0.15, 12, 10), hairMat);
      backHair.scale.set(1.0, 1.3, 0.72);
      backHair.position.set(0, -0.03, -0.11);
      headGroup.add(backHair);
      const tailGeo = new THREE.SphereGeometry(0.068, 8, 8);
      const tailL = new THREE.Mesh(tailGeo, hairMat);
      tailL.scale.set(1, 1.8, 1);
      tailL.position.set(-0.17, -0.05, -0.05);
      const tailR = new THREE.Mesh(tailGeo, hairMat);
      tailR.scale.set(1, 1.8, 1);
      tailR.position.set(0.17, -0.05, -0.05);
      headGroup.add(tailL, tailR);
    }

    for (const [hx, hy, hz, r, sx, sy, sz, rz] of [
      [-0.14, 0.44, 0.24, 0.13, 1.3, 0.7, 0.9, 0.25],
      [0.06, 0.47, 0.24, 0.14, 1.4, 0.75, 0.9, -0.18],
      [0.24, 0.40, 0.18, 0.11, 1.2, 0.7, 0.9, -0.45],
      [-0.28, 0.36, 0.14, 0.11, 1.1, 0.8, 0.9, 0.45],
    ] as Array<[number, number, number, number, number, number, number, number]>) {
      const lock = new THREE.Mesh(new THREE.SphereGeometry(r, 14, 12), hairMat);
      lock.position.set(hx, hy, hz);
      lock.scale.set(sx, sy, sz);
      lock.rotation.z = rz;
      lock.castShadow = true;
      headGroup.add(lock);
    }
  } else if (acc.has('beret')) {
    // Franja fofinha saindo de baixo da boina!
    for (const [hx, hy, hz, r] of [
      [-0.22, 0.30, 0.33, 0.095],
      [0.22, 0.30, 0.33, 0.095],
      [0.0, 0.24, -0.44, 0.16],
    ] as Array<[number, number, number, number]>) {
      const tuft = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 10), hairMat);
      tuft.position.set(hx, hy, hz);
      tuft.scale.set(1.2, 0.75, 0.9);
      headGroup.add(tuft);
    }
  }

  if (acc.has('beret')) {
    const beretMat = new THREE.MeshStandardMaterial({
      color: '#1d4ed8',
      roughness: 0.72,
      bumpMap: fabricBump,
      bumpScale: 0.012,
    });
    const beret = new THREE.Mesh(
      new THREE.SphereGeometry(0.568, 28, 18, 0, Math.PI * 2, 0, Math.PI * 0.43),
      beretMat
    );
    beret.position.set(-0.04, 0.15, -0.05);
    beret.rotation.set(-0.2, 0, 0.18);
    beret.castShadow = true;

    // Aba/dobra macia da boina (TorusGeometry)
    const band = new THREE.Mesh(new THREE.TorusGeometry(0.515, 0.042, 10, 28), beretMat);
    band.rotation.x = Math.PI / 2 - 0.2;
    band.rotation.y = 0.18;
    band.position.set(-0.04, 0.22, -0.05);

    const stem = new THREE.Mesh(new THREE.CapsuleGeometry(0.022, 0.07, 6, 10), beretMat);
    stem.position.set(-0.12, 0.71, -0.09);
    headGroup.add(beret, band, stem);
  }

  if (acc.has('glasses')) {
    const isShades = spec.id === 'snoop';
    const frameMat = new THREE.MeshStandardMaterial({
      color: isShades ? '#0f172a' : '#1e293b',
      metalness: 0.75,
      roughness: 0.22,
    });
    const lensMat = new THREE.MeshStandardMaterial({
      color: isShades ? '#090d16' : '#e0f2fe',
      transparent: true,
      opacity: isShades ? 0.76 : 0.16,
      roughness: 0.05,
    });
    for (const gx of [-0.165, 0.165]) {
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.118, 0.014, 10, 24), frameMat);
      ring.position.set(gx, 0.065, 0.56);
      ring.rotation.y = gx < 0 ? -0.14 : 0.14;
      const lens = new THREE.Mesh(new THREE.CircleGeometry(0.112, 22), lensMat);
      lens.position.set(gx, 0.065, 0.56);
      lens.rotation.y = gx < 0 ? -0.14 : 0.14;
      headGroup.add(ring, lens);
    }
    const bridge = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.11, 8), frameMat);
    bridge.rotation.z = Math.PI / 2;
    bridge.position.set(0, 0.07, 0.575);
    headGroup.add(bridge);
  }

  if (acc.has('crown')) {
    const gold = new THREE.MeshStandardMaterial({ color: '#facc15', metalness: 0.86, roughness: 0.2 });
    const crown = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.23, 0.22, 8), gold);
    crown.position.set(0, 0.58, 0);
    crown.castShadow = true;
    headGroup.add(crown);
  }

  if (acc.has('chef_hat')) {
    const white = new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.72 });
    const band = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.34, 0.22, 22), white);
    band.position.set(0, 0.53, 0);
    const puff = new THREE.Mesh(new THREE.SphereGeometry(0.38, 22, 18), white);
    puff.position.set(0, 0.73, 0);
    puff.castShadow = true;
    headGroup.add(band, puff);
  }

  if (acc.has('hard_hat')) {
    const yellow = new THREE.MeshStandardMaterial({ color: '#eab308', roughness: 0.24 });
    const dome = new THREE.Mesh(
      new THREE.SphereGeometry(0.555, 26, 18, 0, Math.PI * 2, 0, Math.PI * 0.47),
      yellow
    );
    dome.position.set(0, 0.14, 0);
    dome.castShadow = true;
    headGroup.add(dome);
  }

  if (acc.has('cap')) {
    const capMat = new THREE.MeshStandardMaterial({
      color: spec.id === 'snoop' ? '#1e293b' : '#dc2626',
      roughness: 0.68,
      bumpMap: fabricBump,
      bumpScale: 0.01,
    });
    const dome = new THREE.Mesh(
      new THREE.SphereGeometry(0.558, 26, 18, 0, Math.PI * 2, 0, Math.PI * 0.48),
      capMat
    );
    dome.position.set(0, 0.08, -0.02);
    dome.rotation.x = -0.14;
    dome.castShadow = true;
    const visor = new THREE.Mesh(
      new THREE.CylinderGeometry(0.38, 0.38, 0.036, 18, 1, false, -0.85, 1.7),
      capMat
    );
    visor.position.set(0, 0.19, 0.30);
    visor.rotation.x = 0.08;
    visor.castShadow = true;
    headGroup.add(dome, visor);
  }

  torsoGroup.add(headGroup);
  root.add(torsoGroup);

  if (spec.scale && spec.scale !== 1) {
    root.scale.setScalar(spec.scale);
  }

  return {
    root,
    headMesh,
    headGroup,
    torsoGroup,
    leftArm: left.shoulder,
    rightArm: right.shoulder,
    leftElbow: left.elbow,
    rightElbow: right.elbow,
    leftHandAnchor: left.handAnchor,
    rightHandAnchor: right.handAnchor,
    twoHandAnchor,
    leftLeg: leftLegRig.hip,
    rightLeg: rightLegRig.hip,
    leftKnee: leftLegRig.knee,
    rightKnee: rightLegRig.knee,
    leftEye,
    rightEye,
    leftBrow,
    rightBrow,
    skinColor,
  };
}

export function clearHeldProps(char: RiggedCharacter): void {
  char.leftHandAnchor.clear();
  char.rightHandAnchor.clear();
  char.twoHandAnchor.clear();
}

export function attachPropToHand(
  char: RiggedCharacter,
  propGroup: THREE.Group,
  hand: 'right' | 'left' | 'both' = 'right',
  handPropType?: string
): void {
  propGroup.position.set(0, 0, 0);
  propGroup.rotation.set(0, 0, 0);
  if (hand === 'both') {
    propGroup.scale.multiplyScalar(0.76);
  } else {
    propGroup.scale.multiplyScalar(0.62);
  }
  propGroup.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(propGroup);
  const size = new THREE.Vector3();
  const center = new THREE.Vector3();
  box.getSize(size);
  box.getCenter(center);

  if (hand === 'both') {
    propGroup.position.set(-center.x, -box.min.y - size.y * 0.35, 0.08 + size.z * 0.35);
    char.twoHandAnchor.add(propGroup);
  } else if (hand === 'left') {
    // mallet: grip na mão e geometria estendendo-se PARA BAIXO da mão (−y local) —
    // alinha o grip do martelo ao anchor da mão sem deslocar pela caixa total.
    propGroup.position.set(0, 0, 0);
    if (handPropType === 'bow') {
      // bow: mantém o arco (quase) vertical no mundo — compensa a inclinação do braço
      // no eixo X do braço para a corda ficar de pé e não diagonal.
      propGroup.rotation.x = -char.leftArm.rotation.x * 0.92;
      propGroup.rotation.z = char.rightElbow.rotation.x * 0.0;
    }
    char.leftHandAnchor.add(propGroup);
  } else {
    propGroup.position.set(-center.x + size.x * 0.22, -box.min.y - size.y * 0.25, 0.06 + size.z * 0.25);
    char.rightHandAnchor.add(propGroup);
  }
}

function enforceCharacterSelfClearance(char: RiggedCharacter, hasHeldProp: boolean): void {
  char.torsoGroup.updateMatrixWorld(true);
  const invTorso = new THREE.Matrix4().copy(char.torsoGroup.matrixWorld).invert();
  const headCenter = new THREE.Vector3(0, 1.37, 0);
  const minHeadRadius = hasHeldProp ? 0.72 : 0.62;
  const minTorsoRadius = hasHeldProp ? 0.42 : 0.34;

  const checkSide = (arm: THREE.Group, anchor: THREE.Group) => {
    for (let iter = 0; iter < 6; iter++) {
      char.torsoGroup.updateMatrixWorld(true);
      const hw = new THREE.Vector3();
      anchor.getWorldPosition(hw);
      const hl = hw.applyMatrix4(invTorso);

      const dHead = hl.distanceTo(headCenter);
      const dTorsoXZ = Math.hypot(hl.x, hl.z);
      const hitsTorso = hl.y > 0.05 && hl.y < 0.92 && dTorsoXZ < minTorsoRadius;
      if (dHead >= minHeadRadius && !hitsTorso) break;

      const curScore = Math.min(dHead, hitsTorso ? dTorsoXZ : 99);
      const origZ = arm.rotation.z;
      let bestZ = origZ;
      let bestScore = curScore;

      for (const delta of [0.16, -0.16]) {
        arm.rotation.z = origZ + delta;
        char.torsoGroup.updateMatrixWorld(true);
        const tw = new THREE.Vector3();
        anchor.getWorldPosition(tw);
        const tl = tw.applyMatrix4(invTorso);
        const tdHead = tl.distanceTo(headCenter);
        const tdTorso = Math.hypot(tl.x, tl.z);
        const tHits = tl.y > 0.05 && tl.y < 0.92 && tdTorso < minTorsoRadius;
        const sc = Math.min(tdHead, tHits ? tdTorso : 99);
        if (sc > bestScore) {
          bestScore = sc;
          bestZ = arm.rotation.z;
        }
      }
      arm.rotation.z = bestZ;
      if (bestScore <= curScore + 1e-4) {
        arm.rotation.x *= 0.9;
      }
    }
  };

  checkSide(char.leftArm, char.leftHandAnchor);
  checkSide(char.rightArm, char.rightHandAnchor);
}

function easeOutBack(t: number): number {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}

function updateEyesAndBrows(
  char: RiggedCharacter,
  expr: ExpressionName,
  isBlinking: boolean,
  shotTimeSec: number
): void {
  const special2D = expr === 'money_eyes' || expr === 'star_eyes';
  char.leftEye.group.visible = !special2D;
  char.rightEye.group.visible = !special2D;

  char.leftEye.upperLid.rotation.x = -0.88;
  char.rightEye.upperLid.rotation.x = -0.88;
  // Micro-sacada natural do olhar para os olhos nunca parecerem mortos
  const glanceX = Math.sin(shotTimeSec * 1.4) * 0.008;
  char.leftEye.pupilGroup.position.set(glanceX, 0, 0.068);
  char.rightEye.pupilGroup.position.set(glanceX, 0, 0.068);
  char.leftEye.pupilGroup.scale.setScalar(1.0);
  char.rightEye.pupilGroup.scale.setScalar(1.0);

  char.leftBrow.position.set(-0.165, 0.215, 0.484);
  char.rightBrow.position.set(0.165, 0.215, 0.484);
  char.leftBrow.rotation.set(0, 0, Math.PI / 2);
  char.rightBrow.rotation.set(0, 0, Math.PI / 2);

  if (isBlinking || expr === 'smile_closed') {
    char.leftEye.upperLid.rotation.x = 0.25;
    char.rightEye.upperLid.rotation.x = 0.25;
  } else if (expr === 'wink') {
    char.rightEye.upperLid.rotation.x = 0.25;
  } else if (expr === 'smug' || expr === 'suspicious' || expr === 'tired') {
    char.leftEye.upperLid.rotation.x = -0.25;
    char.rightEye.upperLid.rotation.x = -0.25;
  } else if (expr === 'shocked' || expr === 'mindblown') {
    char.leftEye.upperLid.rotation.x = -1.05;
    char.rightEye.upperLid.rotation.x = -1.05;
    char.leftEye.pupilGroup.scale.setScalar(0.78);
    char.rightEye.pupilGroup.scale.setScalar(0.78);
    char.leftBrow.position.y = 0.25;
    char.rightBrow.position.y = 0.25;
  }

  if (expr === 'thinking' || expr === 'curious') {
    char.leftEye.pupilGroup.position.set(0.024, 0.018, 0.068);
    char.rightEye.pupilGroup.position.set(0.024, 0.018, 0.068);
    char.rightBrow.position.y = 0.242;
  } else if (expr === 'suspicious') {
    char.leftEye.pupilGroup.position.set(0.026, 0.0, 0.068);
    char.rightEye.pupilGroup.position.set(0.026, 0.0, 0.068);
  } else if (expr === 'sad' || expr === 'worried' || expr === 'crying') {
    char.leftEye.pupilGroup.position.set(0, -0.015, 0.068);
    char.rightEye.pupilGroup.position.set(0, -0.015, 0.068);
    char.leftBrow.rotation.z = Math.PI / 2 + 0.24;
    char.rightBrow.rotation.z = Math.PI / 2 - 0.24;
  } else if (expr === 'angry' || expr === 'furious' || expr === 'determined') {
    char.leftBrow.rotation.z = Math.PI / 2 - 0.28;
    char.rightBrow.rotation.z = Math.PI / 2 + 0.28;
    char.leftBrow.position.y = 0.195;
    char.rightBrow.position.y = 0.195;
  } else if (expr === 'happy' || expr === 'excited') {
    char.leftBrow.position.y = 0.232;
    char.rightBrow.position.y = 0.232;
  }
}

export function applyCharacterPose(
  char: RiggedCharacter,
  gesture: GestureName,
  expression: ExpressionName,
  extra: FaceExtra,
  shotTimeSec: number,
  gestureStartOffsetSec: number,
  fps: number,
  expressionAlt?: ExpressionName,
  expressionAltOffsetSec?: number,
  heldHand?: 'right' | 'left' | 'both',
  speechLevel = 0
): void {
  let activeExpr = expression;
  let isBlinking = false;

  const blinkCycle = shotTimeSec % 2.9;
  if (blinkCycle > 2.74) isBlinking = true;

  if (expressionAlt && expressionAltOffsetSec !== undefined) {
    const dtAlt = shotTimeSec - expressionAltOffsetSec;
    if (Math.abs(dtAlt) < 0.07) {
      isBlinking = true;
    }
    if (dtAlt >= 0) {
      activeExpr = expressionAlt;
    }
  }

  const mat = char.headMesh.material as THREE.MeshStandardMaterial;
  mat.map = getFaceTexture(activeExpr, extra, char.skinColor, isBlinking, true, speechLevel);
  mat.needsUpdate = true;

  updateEyesAndBrows(char, activeExpr, isBlinking, shotTimeSec);

  const snapFrames = 8;
  const snapDur = snapFrames / fps;
  const rawProg = (shotTimeSec - gestureStartOffsetSec) / snapDur;
  const p = THREE.MathUtils.clamp(rawProg, 0, 1);
  const s = rawProg <= 0 ? 0 : easeOutBack(p);

  // Squash & Stretch sutil no impacto da entrada da pose
  const squash = p > 0 && p < 1 ? Math.sin(p * Math.PI) * 0.045 : 0;
  // v10.18 (4): piso de escala Y — o squash nunca zera/inverte o torso (camisa sumindo!)
  char.torsoGroup.scale.set(1 + squash * 0.5, Math.max(0.88, 1 - squash), 1 + squash * 0.5);

  const breathe = Math.sin(shotTimeSec * 3.1) * 0.022;
  const idleHeadTilt = Math.sin(shotTimeSec * 2.1) * 0.045;
  const idleHeadNod = Math.cos(shotTimeSec * 2.7) * 0.035;

  char.torsoGroup.position.y = 0.72 + breathe;
  char.headGroup.rotation.set(idleHeadNod, 0, idleHeadTilt);
  char.torsoGroup.rotation.set(0, 0, 0);
  char.leftArm.rotation.set(-0.08, 0, -0.18);
  char.rightArm.rotation.set(-0.08, 0, 0.18);
  char.leftElbow.rotation.set(-0.28, 0, 0);
  char.rightElbow.rotation.set(-0.28, 0, 0);
  char.leftLeg.rotation.set(0, 0, 0);
  char.rightLeg.rotation.set(0, 0, 0);
  char.leftKnee.rotation.set(0, 0, 0);
  char.rightKnee.rotation.set(0, 0, 0);

  switch (gesture) {
    case 'talk': {
      // Gestos assimétricos orgânicos com dobra real de cotovelo (zero pose de robô!)
      char.rightArm.rotation.set(-0.48 * s + Math.sin(shotTimeSec * 6.5) * 0.16, 0.1, 0.24);
      char.rightElbow.rotation.set(-1.15 * s + Math.cos(shotTimeSec * 7.2) * 0.22, 0, 0);
      char.leftArm.rotation.set(-0.25 * s + Math.cos(shotTimeSec * 5.2) * 0.08, -0.06, -0.22);
      char.leftElbow.rotation.set(-0.78 * s + Math.sin(shotTimeSec * 5.2) * 0.12, 0, 0);
      char.torsoGroup.rotation.z = Math.sin(shotTimeSec * 4.2) * 0.04;
      char.torsoGroup.rotation.y = Math.sin(shotTimeSec * 2.8) * 0.06;
      char.headGroup.rotation.y = Math.sin(shotTimeSec * 3.8) * 0.11;
      break;
    }
    case 'point_up': {
      char.rightArm.rotation.set(-1.85 * s, 0.08, 0.22 * s);
      char.rightElbow.rotation.set(-0.45 * s, 0, 0);
      char.leftArm.rotation.set(-0.18 * s, 0, -0.24);
      char.leftElbow.rotation.set(-0.62 * s, 0, 0);
      char.torsoGroup.rotation.z = -0.06 * s;
      char.headGroup.rotation.x = -0.1 * s + idleHeadNod;
      break;
    }
    case 'point_command': {
      char.rightArm.rotation.set(-1.05 * s + Math.sin(shotTimeSec * 5.5) * 0.07, 0.15 * s, 0.18);
      char.rightElbow.rotation.set(-0.48 * s, 0, 0);
      char.leftArm.rotation.set(-0.22 * s, 0, -0.24);
      char.leftElbow.rotation.set(-0.72 * s, 0, 0);
      char.torsoGroup.rotation.x = 0.08 * s;
      char.headGroup.rotation.y = -0.08 * s;
      break;
    }
    case 'smash_attack': {
      const swing = Math.sin(shotTimeSec * 12) * 0.72;
      char.rightArm.rotation.set(-1.15 + swing, 0, 0.22);
      char.rightElbow.rotation.set(-0.65, 0, 0);
      char.leftArm.rotation.set(-0.85 - swing * 0.35, 0, -0.24);
      char.leftElbow.rotation.set(-0.8, 0, 0);
      char.torsoGroup.rotation.x = 0.16 * s;
      break;
    }
    case 'duck_cover': {
      char.torsoGroup.position.y = 0.56;
      char.torsoGroup.rotation.x = 0.32 * s;
      char.leftArm.rotation.set(-1.45 * s, 0.35 * s, -0.26);
      char.rightArm.rotation.set(-1.45 * s, -0.35 * s, 0.26);
      char.leftElbow.rotation.set(-1.25 * s, 0, 0);
      char.rightElbow.rotation.set(-1.25 * s, 0, 0);
      char.leftKnee.rotation.set(0.45 * s, 0, 0);
      char.rightKnee.rotation.set(0.45 * s, 0, 0);
      break;
    }
    case 'present_object': {
      if (heldHand === 'both') {
        char.leftArm.rotation.set(-0.68 * s, 0.28 * s, -0.14);
        char.rightArm.rotation.set(-0.68 * s, -0.28 * s, 0.14);
        char.leftElbow.rotation.set(-0.78 * s, 0, 0);
        char.rightElbow.rotation.set(-0.78 * s, 0, 0);
      } else {
        char.rightArm.rotation.set(-0.78 * s + Math.sin(shotTimeSec * 4.5) * 0.06, -0.18 * s, 0.24 * s);
        char.rightElbow.rotation.set(-0.72 * s, 0, 0);
        char.leftArm.rotation.set(-0.18 * s, 0.12 * s, -0.24);
        char.leftElbow.rotation.set(-0.65 * s, 0, 0);
      }
      char.torsoGroup.rotation.x = 0.05 * s;
      break;
    }
    case 'give_item': {
      // Mão direita estende oferecendo com cotovelo dobrado, mão esquerda relaxada atrás/cintura
      const offer = Math.sin(shotTimeSec * 4.5) * 0.06;
      char.rightArm.rotation.set(-0.75 * s + offer, -0.22 * s, 0.18);
      char.rightElbow.rotation.set(-0.68 * s, 0, 0);
      char.leftArm.rotation.set(-0.15 * s, 0, -0.22);
      char.leftElbow.rotation.set(-0.55 * s, 0, 0);
      char.torsoGroup.rotation.x = 0.07 * s;
      char.torsoGroup.rotation.y = -0.12 * s;
      break;
    }
    case 'receive_item': {
      const bob = Math.sin(shotTimeSec * 5) * 0.05;
      char.leftArm.rotation.set(-0.68 * s + bob, 0.24 * s, -0.2 * s);
      char.leftElbow.rotation.set(-0.85 * s, 0, 0);
      char.rightArm.rotation.set(-0.52 * s - bob, -0.18 * s, 0.22 * s);
      char.rightElbow.rotation.set(-0.78 * s, 0, 0);
      char.torsoGroup.rotation.y = 0.1 * s;
      break;
    }
    case 'push_wheel': {
      const stride = Math.sin(shotTimeSec * 8) * 0.38;
      char.leftArm.rotation.set(-0.85 * s, 0, -0.12);
      char.rightArm.rotation.set(-0.85 * s, 0, 0.12);
      char.leftElbow.rotation.set(-0.55 * s, 0, 0);
      char.rightElbow.rotation.set(-0.55 * s, 0, 0);
      char.torsoGroup.rotation.x = 0.2 * s;
      char.leftLeg.rotation.x = stride;
      char.rightLeg.rotation.x = -stride;
      char.leftKnee.rotation.x = Math.max(0, -stride) * 0.9;
      char.rightKnee.rotation.x = Math.max(0, stride) * 0.9;
      break;
    }
    case 'hammer_tap': {
      const tapCycle = Math.max(0, Math.sin(shotTimeSec * 9.5));
      char.rightArm.rotation.set(-0.95 + tapCycle * 0.55, 0, 0.16);
      char.rightElbow.rotation.set(-0.75 + tapCycle * 0.35, 0, 0);
      char.leftArm.rotation.set(-0.22, 0, -0.22);
      char.leftElbow.rotation.set(-0.65, 0, 0);
      char.headGroup.rotation.x = 0.1;
      break;
    }
    case 'celebrate': {
      const bounce = Math.abs(Math.sin(shotTimeSec * 8)) * 0.12;
      char.torsoGroup.position.y = 0.72 + bounce * s;
      // v10.18 (4): braços erguidos não ultrapassam o overshoot (evita clipping na cabeça/torso)
      const sArm = Math.min(s, 1.05);
      char.leftArm.rotation.set(-2.05 * sArm, 0, -0.34 * sArm);
      char.rightArm.rotation.set(-2.05 * sArm, 0, 0.34 * sArm);
      char.leftElbow.rotation.set(-0.42 * s, 0, 0);
      char.rightElbow.rotation.set(-0.42 * s, 0, 0);
      char.leftKnee.rotation.x = bounce * 1.4;
      char.rightKnee.rotation.x = bounce * 1.4;
      break;
    }
    case 'shocked_hands': {
      char.leftArm.rotation.set(-1.35 * s, 0.25 * s, -0.36 * s);
      char.rightArm.rotation.set(-1.35 * s, -0.25 * s, 0.36 * s);
      char.leftElbow.rotation.set(-1.05 * s, 0, 0);
      char.rightElbow.rotation.set(-1.05 * s, 0, 0);
      char.torsoGroup.rotation.x = -0.1 * s;
      char.headGroup.rotation.z = Math.sin(shotTimeSec * 12) * 0.04;
      break;
    }
    case 'facepalm': {
      char.rightArm.rotation.set(-1.45 * s, -0.38 * s, 0.22);
      char.rightElbow.rotation.set(-1.2 * s, 0, 0);
      char.leftArm.rotation.set(-0.18, 0, -0.22);
      char.leftElbow.rotation.set(-0.55, 0, 0);
      char.headGroup.rotation.x = 0.18 * s;
      break;
    }
    case 'carry_box': {
      char.leftArm.rotation.set(-0.68 * s, 0.28 * s, -0.12);
      char.rightArm.rotation.set(-0.68 * s, -0.28 * s, 0.12);
      char.leftElbow.rotation.set(-0.85 * s, 0, 0);
      char.rightElbow.rotation.set(-0.85 * s, 0, 0);
      break;
    }
    case 'walk': {
      // Caminhada / corrida dinâmica natural com joelhos e cotovelos dobrando em fase!
      const phase = shotTimeSec * 10.5;
      const w = Math.sin(phase) * 0.56;
      char.leftLeg.rotation.x = w;
      char.rightLeg.rotation.x = -w;
      char.leftKnee.rotation.x = Math.max(0, -w) * 1.15;
      char.rightKnee.rotation.x = Math.max(0, w) * 1.15;
      char.leftArm.rotation.x = -w * 0.78 - 0.18;
      char.rightArm.rotation.x = w * 0.78 - 0.18;
      char.leftElbow.rotation.x = -0.75;
      char.rightElbow.rotation.x = -0.75;
      char.torsoGroup.rotation.x = 0.12;
      char.torsoGroup.rotation.y = -w * 0.12;
      char.torsoGroup.position.y = 0.72 + Math.abs(Math.cos(phase)) * 0.065;
      break;
    }
    case 'cry_hands': {
      char.leftArm.rotation.set(-1.25 * s, 0.32 * s, -0.2);
      char.rightArm.rotation.set(-1.25 * s, -0.32 * s, 0.2);
      char.leftElbow.rotation.set(-1.15 * s, 0, 0);
      char.rightElbow.rotation.set(-1.15 * s, 0, 0);
      char.headGroup.rotation.x = 0.2 * s;
      char.headGroup.rotation.z = Math.sin(shotTimeSec * 10) * 0.06;
      break;
    }
    case 'nod': {
      char.headGroup.rotation.x = Math.sin(shotTimeSec * 8) * 0.16 * s;
      char.leftElbow.rotation.set(-0.55, 0, 0);
      char.rightElbow.rotation.set(-0.55, 0, 0);
      break;
    }
    case 'inspect_lean': {
      char.torsoGroup.rotation.x = 0.18 * s;
      char.headGroup.rotation.x = 0.12 * s;
      char.rightArm.rotation.set(-0.62 * s, 0, 0.22);
      char.rightElbow.rotation.set(-0.72 * s, 0, 0);
      char.leftArm.rotation.set(-0.18, 0, -0.22);
      char.leftElbow.rotation.set(-0.45, 0, 0);
      break;
    }
    case 'forge_strike': {
      // Ferreiro: pancadas determinísticas sobre a metalada (tempo LOCAL do shot).
      // A malha do martelar fica na mão ESQUERDA do ferreiro (olha para a anvil em +x local).
      const strikes = [1.0, 2.9, 4.8, 6.7, 8.6];
      const t = shotTimeSec;
      let raise = 0.12;
      for (const st of strikes) {
        const windStart = st - 0.62;
        if (t < windStart) continue;
        if (t < st) {
          const u = Math.min(1, (t - windStart) / 0.62);
          raise = 0.06 + 0.94 * (u * u * (3 - 2 * u)); // wind-up 0.06→1.0
          break;
        }
        if (t < st + 0.07) {
          raise = Math.max(0.05, 1.0 - (t - st) / 0.07); // slam (0.07s)
          break;
        }
        if (t < st + 0.45) {
          const u = (t - st - 0.07) / 0.38;
          raise = 0.05 + 0.04 * (1 - u); // recoil hold
          break;
        }
      }
      const lastStrike = strikes[strikes.length - 1];
      const inInspect = t >= lastStrike + 0.45;  // smith inspeciona após a ultima pancada
      if (inInspect) {
        // INSPEÇÃO: martelo abaixa à cintura, mão direita solta, cabeça cai sobre o metal
        const u = Math.min(1, (t - lastStrike - 0.45) / 0.85);
        const e = u * u * (3 - 2 * u);
        char.leftArm.rotation.set(-0.42 - 0.14 * (1 - e), -0.06, -0.16 + 0.05 * (1 - e));
        char.leftElbow.rotation.set(-0.52, 0, 0);
        char.rightArm.rotation.set(-0.14, 0.24, 0.18);
        char.rightElbow.rotation.set(-0.42, 0, 0);
        char.torsoGroup.rotation.x = 0.16 + 0.12 * e;
        char.torsoGroup.rotation.y = 0.0;
        char.headGroup.rotation.x = 0.24 + 0.24 * e + Math.sin(t * 2.4) * 0.015;
        char.headGroup.rotation.y = 0.0;
        break;
      }
      if (raise <= 0.13) raise = 0.12 + 0.05 * Math.sin(t * 4.4); // ready bob
      // braço esquerdo sobe/abaixa (o ferreiro fala com a esquerda em frente à bigorna)
      char.leftArm.rotation.set(-0.60 - 1.05 * raise, -0.06 * raise, -0.14 + 0.04 * raise);
      char.leftElbow.rotation.set(-0.35 - 0.20 * raise, 0, 0);
      // mão direita relaxada (apoio)
      char.rightArm.rotation.set(-0.16, 0, 0.26);
      char.rightElbow.rotation.set(-0.34, 0, 0);
      // torso: inclina em direção à bigorna quando o martelo está abaixo (contato)
      char.torsoGroup.rotation.x = 0.06 + 0.22 * (1 - raise);
      char.torsoGroup.rotation.y = 0.0;
      char.headGroup.rotation.x = 0.10 + 0.18 * (1 - raise) + Math.sin(t * 2.1) * 0.02;
      char.headGroup.rotation.y = 0.0;
      break;
    }
    case 'push_gate': {
      // Porta pesada: resistência → raspa lento → abertura → porta aberta (tempo LOCAL).
      // O guarda empurra a face da porta; enquanto a face está ao alcance, root.z é
      // ajustado para as mãos tocarem a face. No fim, as mãos se soltam e o guarda se acalma.
      const t = shotTimeSec;
      const REST_END = 1.5, SLOW_END = 3.1, OPEN_END = 7.0, REST_ANGLE = 2.05;
      const HINGE_X = -1.55, HINGE_Z = 0.18;
      const RELEASE_START = 5.3;
      let gateAngle = 0;
      if (t <= REST_END) gateAngle = 0;
      else if (t <= SLOW_END) { const u = (t - REST_END) / (SLOW_END - REST_END); gateAngle = 0.28 * u * u; }
      else if (t <= OPEN_END) { const u = (t - SLOW_END) / (OPEN_END - SLOW_END); gateAngle = 0.28 + (REST_ANGLE - 0.28) * u * u; }
      else gateAngle = REST_ANGLE;

      const releaseU = t <= RELEASE_START ? 0 : Math.min(1, (t - RELEASE_START) / 1.5);

      // esforço progressivo (braços/torso/legs)
      let push = 0.42, lean = 0.08;
      if (t <= REST_END) {
        push = 0.42 + 0.04 * Math.sin(t * 8.0); lean = 0.08;
      } else if (t <= SLOW_END) {
        const u = (t - REST_END) / (SLOW_END - REST_END);
        push = 0.50 + 0.30 * u; lean = 0.10 + 0.14 * u;
      } else if (t <= OPEN_END) {
        const u = (t - SLOW_END) / (OPEN_END - SLOW_END);
        push = 0.78 + 0.20 * u; lean = 0.22 + 0.18 * u;
      } else {
        push = 0.55; lean = 0.24;
      }
      push *= (1 - releaseU);
      lean = lean * (1 - releaseU) + 0.05 * releaseU;

      // braços: extensões claras na porta → relaxados no fim
      const armPushRx = -1.44 - 0.16 * push;
      const armRestRx = -0.12;
      const armRx = armPushRx + (armRestRx - armPushRx) * releaseU;
      const elbowPush = -0.16;
      const elbowRest = -0.34;
      const elbowRx = elbowPush + (elbowRest - elbowPush) * releaseU;
      char.rightArm.rotation.set(armRx, 0.32, 0.26);
      char.rightElbow.rotation.set(elbowRx, 0, 0);
      char.leftArm.rotation.set(armRx, -0.32, -0.26);
      char.leftElbow.rotation.set(elbowRx, 0, 0);

      char.torsoGroup.rotation.x = lean;              // inclinação ADELANTE (na porta)
      char.torsoGroup.rotation.y = 0.0;
      char.headGroup.rotation.x = 0.05 + 0.10 * push * (1 - releaseU);
      char.leftLeg.rotation.x = 0.22 * push * (1 + 0.10 * Math.sin(t * 3.0));
      char.rightLeg.rotation.x = -0.22 * push * (1 + 0.10 * Math.sin(t * 3.0 + 1.4));
      char.leftKnee.rotation.x = Math.max(0, Math.sin(t * 6.0)) * 0.20 * push;
      char.rightKnee.rotation.x = Math.max(0, -Math.sin(t * 6.0)) * 0.20 * push;
      char.headGroup.rotation.y = 0.0;

      // guarda vira para facear a face da porta enquanto empurra
      char.root.rotation.y = Math.PI + gateAngle * (1 - releaseU);

      // Contato com a face da porta: ajusta root.z para as mãos ficarem na face.
      const canTouch = t <= OPEN_END && gateAngle < 1.0 && releaseU < 0.6;
      const baseZ = t <= OPEN_END ? 0.60 : 0.40;
      char.root.position.z = baseZ;
      char.root.updateMatrixWorld(true);
      if (canTouch) {
        const lh = new THREE.Vector3(); char.leftHandAnchor.getWorldPosition(lh);
        const rh = new THREE.Vector3(); char.rightHandAnchor.getWorldPosition(rh);
        const nx = Math.sin(gateAngle), nz = Math.cos(gateAngle);
        const faceDist = (h: THREE.Vector3) => (h.x - HINGE_X) * nx + (h.z - HINGE_Z) * nz;
        const d = (faceDist(lh) + faceDist(rh)) / 2;
        const target = 0.115; // mãos na face (0.085 meio-thickness + pequena folga)
        const denom = Math.max(0.3, nz);
        const delta = THREE.MathUtils.clamp((target - d) / denom, -0.30, 0.30);
        char.root.position.z += delta;
        char.root.updateMatrixWorld(true);
      }
      break;
    }
    case 'aim_arrow': {
      // Arqueiro: arco carregado → lançamento (tempo LOCAL).
      // Braço esquerdo (mão do arco) estendido na mira; mão direita (corda) puxa a
      // corda → relâmpago de disparo → descanso. A flecha lê o impacto no alvo.
      const t = shotTimeSec;
      const DRAW_START = 0.55, RELEASE = 1.45, FOLLOW = 1.45 + 0.35, IMPACT = 1.45 + 0.55;

      // força de mira: sobe de relaxado → cheio; libera no release; relaxa depois
      let aim = 0;                       // 0 = relaxado (arco baixo), 1 = mira total
      let pull = 0;                      // 0 = nunca puxou (corda solta), 1 = cheio
      if (t < DRAW_START) {
        aim = 0; pull = 0;
      } else if (t < RELEASE) {
        const u = (t - DRAW_START) / (RELEASE - DRAW_START);
        const draw = u * u * (3 - 2 * u);                 // smoothstep draw
        aim = draw; pull = draw;
      } else if (t < FOLLOW) {
        const u = (t - RELEASE) / (FOLLOW - RELEASE);      // relâmpago de disparo
        aim = 1.0 - 0.35 * u;
        pull = Math.max(0, 1.0 - u * 4.0);                 // corda voa pra trás
      } else {
        aim = 0.0;                                         // relaxado (arco baixo)
        pull = 0;
      }
      // braço do arco: relaxado ~16° para a frente; mira total ~85° horizontal
      const armRx = -0.30 - 1.10 * aim;

      // mão do arco (esquerda — braço de trás do conjunto: local -x)
      char.leftArm.rotation.set(armRx, -0.26, -0.22 - 0.06 * aim);
      char.leftElbow.rotation.set(-0.38 + 0.28 * aim, 0, 0);
      // mão da corda (direita): relaxado solto; enchendo, chega ao queixo
      const rightRx = -0.28 - 0.52 * aim + 0.28 * pull * (1 - aim);
      const rightElbowRx = -0.32 - 0.62 * aim + 0.22 * pull * (1 - aim);
      char.rightArm.rotation.set(rightRx, 0.12 + 0.06 * aim, 0.10 + 0.06 * aim);
      char.rightElbow.rotation.set(rightElbowRx, 0, 0);

      // torso: inclina para a frente levemente (estresse da mira); leve torção sutil
      char.torsoGroup.rotation.x = 0.06 * aim + 0.03;
      char.torsoGroup.rotation.y = -0.05 * aim;
      char.headGroup.rotation.x = 0.03 + 0.08 * aim;
      char.headGroup.rotation.y = 0.0;
      // pernas: leve apoio na mira
      char.leftLeg.rotation.x = 0.20 * aim;
      char.rightLeg.rotation.x = -0.20 * aim;
      char.leftKnee.rotation.x = Math.max(0, aim * 0.55);
      char.rightKnee.rotation.x = Math.max(0, aim * 0.55);
      // inclinação do corpo suave (pulsação lenta de respiração)
      char.root.rotation.x = 0.0;
      break;
    }
        case 'knockdown_victim': {
      // Vítima de ataque: antecipação → choque (contato) → queda → repouso final (tempo LOCAL).
      // O choque começa exatamente quando a criatura alcança o tronco; a queda deriva dele.
      const t = shotTimeSec;
      const IMPACT_T = 1.24;                   // cabeça/muzal já no tronco do viajante
      const SHOCK_END = 1.58;
      const FALL_START = 1.32;                 // queda começa a partir do choque
      const FALL_END = 2.42;
      // choque inicial — braços arrepiam repentinamente ao lado do corpo (impacto)
      let shock = 0;
      if (t >= IMPACT_T && t < SHOCK_END) shock = Math.max(0, 1 - (t - IMPACT_T) / (SHOCK_END - IMPACT_T));
      // queda — root gira para trás e pernas retraídas
      let fallP = 0;
      if (t >= FALL_START) {
        const u = Math.min(1, (t - FALL_START) / (FALL_END - FALL_START));
        fallP = Math.min(1, u * (0.35 + 0.65 * u));
      }
      // recuo espacial — impacto dispara o viajante para longe da criatura (+x),
      // acompanhado de um deslocamento acumulado durante a queda
      char.root.position.x += 0.20 * shock + 0.26 * fallP;
      // pernas retraídas quando o impacto chega
      char.leftLeg.rotation.x = 0.0;
      char.rightLeg.rotation.x = 0.0;
      char.leftKnee.rotation.x = 0.30 * Math.min(1, fallP * 2);
      char.rightKnee.rotation.x = 0.30 * Math.min(1, fallP * 2);
      // braços: flare súbito no choque; depois estendidos lateralmente; depois deitados
      if (shock > 0) {
        // braços arrebicados para os lados (não cobrem a área de contato)
        char.leftArm.rotation.set(-0.30 * shock, 0.42 * shock, -0.78 * shock);
        char.rightArm.rotation.set(-0.30 * shock, -0.42 * shock, 0.78 * shock);
        char.leftElbow.rotation.set(-0.95 * shock, 0, 0);
        char.rightElbow.rotation.set(-0.95 * shock, 0, 0);
      } else if (fallP > 0 && fallP < 0.9) {
        char.leftArm.rotation.set(-0.85 * fallP, 0.28 * fallP, -0.42 * fallP);
        char.rightArm.rotation.set(-0.85 * fallP, -0.28 * fallP, 0.42 * fallP);
        char.leftElbow.rotation.set(-0.62 * fallP, 0, 0);
        char.rightElbow.rotation.set(-0.62 * fallP, 0, 0);
      } else if (fallP >= 0.9) {
        // deitado: braços abrem e repousam ao lado do corpo
        char.leftArm.rotation.set(0.32, 0.44, -0.42);
        char.rightArm.rotation.set(0.32, -0.44, 0.42);
        char.leftElbow.rotation.set(-0.12, 0, 0);
        char.rightElbow.rotation.set(-0.12, 0, 0);
      } else {
        // antecipação — braços tensos e recolhidos (aguardam o golpe)
        char.leftArm.rotation.set(-0.16 + Math.sin(t * 3.5) * 0.04, 0.08, -0.10);
        char.rightArm.rotation.set(-0.16 - Math.sin(t * 3.5 + 1.2) * 0.04, -0.08, 0.10);
        char.leftElbow.rotation.set(-0.45, 0, 0);
        char.rightElbow.rotation.set(-0.45, 0, 0);
      }
      // torso: arqueia para trás no choque; inclinado/achatado durante a queda
      char.torsoGroup.rotation.x = 0.05 + 0.30 * fallP + 0.26 * shock;
      char.torsoGroup.rotation.y = 0.0;
      char.torsoGroup.rotation.z = 0.0;
      // head: arremessa para trás no choque; cai para o lado na queda
      char.headGroup.rotation.x = 0.06 - 0.26 * fallP - 0.46 * shock;
      char.headGroup.rotation.z = fallP * 0.24;
      // root: gira para trás (corpo fica deitado) — não trava a rotação Y
      char.root.rotation.z = 1.50 * fallP;
      // respiração no repouso final
      if (fallP >= 1) char.root.rotation.z = 1.50 + Math.sin(t * 2.9) * 0.012;
      break;
    }
    default: {
      char.leftArm.rotation.set(-0.1, 0, -0.18 - Math.sin(shotTimeSec * 2) * 0.03);
      char.rightArm.rotation.set(-0.1, 0, 0.18 + Math.sin(shotTimeSec * 2) * 0.03);
      char.leftElbow.rotation.set(-0.35, 0, 0);
      char.rightElbow.rotation.set(-0.35, 0, 0);
      break;
    }
  }

  const hasHeld =
    char.leftHandAnchor.children.length > 0 ||
    char.rightHandAnchor.children.length > 0 ||
    char.twoHandAnchor.children.length > 0;
  // forge_strike / push_gate / knockdown_victim: poses deliberadas que esticam braços
  // através da máscara de cabeça/corpo — a trava de auto-clearance (que relaxa
  // rotation.x repetidamente e rotaciona rotation.z) destruiria a pose.
  if (gesture === 'forge_strike' || gesture === 'push_gate' || gesture === 'knockdown_victim' || gesture === 'aim_arrow') return;
  enforceCharacterSelfClearance(char, hasHeld);
}
