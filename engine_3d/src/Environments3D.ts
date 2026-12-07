import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { EnvironmentType } from './types';

function makeWoodPlankFloor(base = '#a16b3b', line = '#6d4421'): { map: THREE.CanvasTexture; bump: THREE.CanvasTexture } {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const ctx = c.getContext('2d')!;

  const b = document.createElement('canvas');
  b.width = 512;
  b.height = 512;
  const bctx = b.getContext('2d')!;

  ctx.fillStyle = base;
  ctx.fillRect(0, 0, 512, 512);
  bctx.fillStyle = '#909090';
  bctx.fillRect(0, 0, 512, 512);

  // Variação tonal e veios sutis em cada tábua
  for (let row = 0; row < 4; row++) {
    const y0 = row * 128;
    ctx.fillStyle = row % 2 === 0 ? 'rgba(255,255,255,0.04)' : 'rgba(0,0,0,0.05)';
    ctx.fillRect(0, y0, 512, 128);

    ctx.strokeStyle = 'rgba(60, 30, 10, 0.14)';
    ctx.lineWidth = 2;
    bctx.strokeStyle = 'rgba(110, 110, 110, 0.45)';
    bctx.lineWidth = 2;
    for (let g = 0; g < 6; g++) {
      const gy = y0 + 18 + g * 19;
      ctx.beginPath();
      ctx.moveTo(0, gy);
      ctx.bezierCurveTo(170, gy - 6, 340, gy + 6, 512, gy);
      ctx.stroke();

      bctx.beginPath();
      bctx.moveTo(0, gy);
      bctx.bezierCurveTo(170, gy - 6, 340, gy + 6, 512, gy);
      bctx.stroke();
    }
  }

  // Frestas das tábuas
  ctx.strokeStyle = line;
  ctx.lineWidth = 5;
  bctx.strokeStyle = '#202020';
  bctx.lineWidth = 6;
  for (let y = 0; y < 512; y += 128) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(512, y);
    ctx.stroke();
    bctx.beginPath();
    bctx.moveTo(0, y);
    bctx.lineTo(512, y);
    bctx.stroke();

    const xOff = (y / 128) % 2 === 0 ? 128 : 384;
    ctx.beginPath();
    ctx.moveTo(xOff, y);
    ctx.lineTo(xOff, y + 128);
    ctx.stroke();
    bctx.beginPath();
    bctx.moveTo(xOff, y);
    bctx.lineTo(xOff, y + 128);
    bctx.stroke();
  }

  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(12, 12);
  map.colorSpace = THREE.SRGBColorSpace;

  const bump = new THREE.CanvasTexture(b);
  bump.wrapS = bump.wrapT = THREE.RepeatWrapping;
  bump.repeat.set(12, 12);

  return { map, bump };
}

function makeSkyGradientTexture(top: string, bottom: string): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 16;
  c.height = 256;
  const ctx = c.getContext('2d')!;
  const grad = ctx.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, top);
  grad.addColorStop(0.65, bottom);
  grad.addColorStop(1, '#ffffff');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 16, 256);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeTileFloor(colorA: string, colorB: string, grout = 'rgba(0,0,0,0.16)'): { map: THREE.CanvasTexture; bump: THREE.CanvasTexture } {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext('2d')!;

  const b = document.createElement('canvas');
  b.width = 256;
  b.height = 256;
  const bctx = b.getContext('2d')!;

  ctx.fillStyle = colorA;
  ctx.fillRect(0, 0, 256, 256);
  ctx.fillStyle = colorB;
  ctx.fillRect(0, 0, 128, 128);
  ctx.fillRect(128, 128, 128, 128);

  // Micro veios sutis de pedra/mármore
  ctx.strokeStyle = 'rgba(255,255,255,0.14)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(12, 30);
  ctx.quadraticCurveTo(95, 70, 220, 42);
  ctx.moveTo(40, 190);
  ctx.quadraticCurveTo(150, 160, 240, 225);
  ctx.stroke();

  // Rejunte fino
  ctx.strokeStyle = grout;
  ctx.lineWidth = 4;
  ctx.strokeRect(0, 0, 128, 128);
  ctx.strokeRect(128, 0, 128, 128);
  ctx.strokeRect(0, 128, 128, 128);
  ctx.strokeRect(128, 128, 128, 128);

  bctx.fillStyle = '#c8c8c8';
  bctx.fillRect(0, 0, 256, 256);
  bctx.strokeStyle = '#303030';
  bctx.lineWidth = 5;
  bctx.strokeRect(0, 0, 128, 128);
  bctx.strokeRect(128, 0, 128, 128);
  bctx.strokeRect(0, 128, 128, 128);
  bctx.strokeRect(128, 128, 128, 128);

  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(14, 14);
  map.colorSpace = THREE.SRGBColorSpace;

  const bump = new THREE.CanvasTexture(b);
  bump.wrapS = bump.wrapT = THREE.RepeatWrapping;
  bump.repeat.set(14, 14);
  return { map, bump };
}

function makeOrganicGrassTexture(base = '#38a169', dark = '#2f855a'): { map: THREE.CanvasTexture; bump: THREE.CanvasTexture } {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = base;
  ctx.fillRect(0, 0, 256, 256);

  const b = document.createElement('canvas');
  b.width = 256;
  b.height = 256;
  const bctx = b.getContext('2d')!;
  bctx.fillStyle = '#808080';
  bctx.fillRect(0, 0, 256, 256);

  // Manchas e tufinhos orgânicos determinísticos
  for (let i = 0; i < 140; i++) {
    const x = (i * 73) % 256;
    const y = (i * 137) % 256;
    const r = 6 + (i % 12);
    ctx.fillStyle = i % 2 === 0 ? dark : 'rgba(134, 239, 172, 0.28)';
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();

    bctx.fillStyle = i % 2 === 0 ? '#686868' : '#a8a8a8';
    bctx.beginPath();
    bctx.arc(x, y, r * 0.6, 0, Math.PI * 2);
    bctx.fill();
  }

  const map = new THREE.CanvasTexture(c);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(14, 14);
  map.colorSpace = THREE.SRGBColorSpace;

  const bump = new THREE.CanvasTexture(b);
  bump.wrapS = bump.wrapT = THREE.RepeatWrapping;
  bump.repeat.set(14, 14);
  return { map, bump };
}

function makeWallPanelTexture(base: string, stripe: string, repeatX = 10): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = base;
  ctx.fillRect(0, 0, 256, 256);
  ctx.fillStyle = stripe;
  for (let x = 0; x < 256; x += 64) {
    ctx.fillRect(x, 0, 26, 256);
  }
  ctx.fillStyle = 'rgba(0,0,0,0.18)';
  ctx.fillRect(0, 212, 256, 44);
  ctx.fillStyle = 'rgba(255,255,255,0.14)';
  ctx.fillRect(0, 208, 256, 4);
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeatX, 1);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makePottedPlant(x: number, z: number): THREE.Group {
  const g = new THREE.Group();
  const pot = new THREE.Mesh(
    new THREE.CylinderGeometry(0.24, 0.18, 0.36, 16),
    new THREE.MeshStandardMaterial({ color: '#b45309', roughness: 0.52 })
  );
  pot.position.y = 0.18;
  pot.castShadow = true;
  const rim = new THREE.Mesh(
    new THREE.TorusGeometry(0.24, 0.032, 8, 18),
    new THREE.MeshStandardMaterial({ color: '#92400e', roughness: 0.5 })
  );
  rim.rotation.x = Math.PI / 2;
  rim.position.y = 0.35;
  const leafMat = new THREE.MeshStandardMaterial({ color: '#16a34a', roughness: 0.48 });
  for (const [lx, ly, lz, r] of [
    [0, 0.54, 0, 0.24],
    [-0.14, 0.46, 0.1, 0.17],
    [0.14, 0.48, -0.08, 0.17],
    [0.04, 0.64, -0.05, 0.15],
  ]) {
    const leaf = new THREE.Mesh(new THREE.SphereGeometry(r, 14, 12), leafMat);
    leaf.position.set(lx, ly, lz);
    leaf.castShadow = true;
    g.add(leaf);
  }
  g.add(pot, rim);
  g.position.set(x, 0, z);
  return g;
}

export function buildEnvironment(
  envType: EnvironmentType,
  mood: 'warm_studio' | 'dramatic_vault' | 'sunny_plaza' | 'cool_night' = 'warm_studio'
): { group: THREE.Group; bgColor: string; fogColor: string; fogDensity: number } {
  const group = new THREE.Group();

  let bgColor = '#2b241d';
  let fogColor = '#2b241d';
  let fogDensity = 0.022;

  if (mood === 'dramatic_vault') {
    bgColor = '#1e293b';
    fogColor = '#1e293b';
    fogDensity = 0.026;
  } else if (mood === 'sunny_plaza') {
    bgColor = '#60a5fa';
    fogColor = '#bae6fd';
    fogDensity = 0.012;
  } else if (mood === 'cool_night') {
    bgColor = '#0f172a';
    fogColor = '#1e3a8a';
    fogDensity = 0.02;
  }

  if (
    envType === 'street_plaza' ||
    envType === 'city_rooftop' ||
    envType === 'ocean_harbor' ||
    envType === 'battlefield' ||
    envType === 'space_launch' ||
    envType === 'mansion_exterior' ||
    envType === 'market_square'
  ) {
    const isNight = mood === 'cool_night' || envType === 'space_launch';
    const topC = isNight ? '#020617' : envType === 'battlefield' ? '#0369a1' : '#0284c7';
    const botC = isNight ? '#1e3a8a' : envType === 'battlefield' ? '#fde68a' : '#bae6fd';
    const skyTex = makeSkyGradientTexture(topC, botC);
    const sky = new THREE.Mesh(
      new THREE.SphereGeometry(28, 22, 16),
      new THREE.MeshBasicMaterial({ map: skyTex, side: THREE.BackSide, fog: false })
    );
    group.add(sky);
    const orb = new THREE.Mesh(
      new THREE.SphereGeometry(1.15, 18, 18),
      new THREE.MeshBasicMaterial({ color: isNight ? '#f8fafc' : '#fef08a', fog: false })
    );
    orb.position.set(4.5, 9.2, -16);
    group.add(orb);
  }

  const floorPair =
    envType === 'ocean_harbor'
      ? makeTileFloor('#0284c7', '#0369a1', 'rgba(255,255,255,0.1)')
      : envType === 'battlefield'
        ? makeOrganicGrassTexture('#65a30d', '#4d7c0f')
        : envType === 'space_launch'
          ? makeTileFloor('#1e293b', '#0f172a')
          : envType === 'underground_mine'
            ? makeTileFloor('#475569', '#334155')
            : envType === 'government_hall'
              ? makeTileFloor('#1e3a8a', '#172554')
              : envType === 'mansion_exterior'
                ? makeOrganicGrassTexture('#4ade80', '#22c55e')
                : envType === 'market_square'
                  ? makeTileFloor('#e7e5e4', '#d6d3d1')
                  : envType === 'street_plaza' || envType === 'city_rooftop'
                    ? makeTileFloor('#cbd5e1', '#94a3b8')
                    : envType === 'vault_room'
                      ? makeTileFloor('#334155', '#1e293b')
                      : envType === 'factory_floor' || envType === 'office_desk' || envType === 'bakery_shop'
                        ? makeWoodPlankFloor('#b87d4b', '#7c4d25')
                        : makeTileFloor('#efe2cc', '#dfc5a1');

  const isPolishedFloor =
    envType === 'bank_counter' ||
    envType === 'vault_room' ||
    envType === 'government_hall' ||
    envType === 'palace_throne';

  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(40, 40),
    new THREE.MeshStandardMaterial({
      map: floorPair.map,
      roughness: isPolishedFloor ? 0.28 : 0.78,
      metalness: isPolishedFloor ? 0.08 : 0.0,
    })
  );
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  group.add(floor);

  const wallWarm = new THREE.MeshStandardMaterial({ color: '#e7d7bf', roughness: 0.85 });
  const woodMat = new THREE.MeshStandardMaterial({ color: '#784b2a', roughness: 0.56 });
  const darkWoodMat = new THREE.MeshStandardMaterial({ color: '#4a2e19', roughness: 0.6 });
  const stoneMat = new THREE.MeshStandardMaterial({ color: '#e2e8f0', roughness: 0.65 });
  const greenBankMat = new THREE.MeshStandardMaterial({
    map: makeWallPanelTexture('#14532d', '#166534', 12),
    roughness: 0.72,
  });
  const goldMat = new THREE.MeshStandardMaterial({ color: '#facc15', roughness: 0.22, metalness: 0.85 });
  const glassMat = new THREE.MeshStandardMaterial({
    color: '#bae6fd',
    roughness: 0.08,
    metalness: 0.1,
  });

  if (envType === 'bank_counter') {
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(24, 10, 0.4), greenBankMat);
    backWall.position.set(0, 5, -4.5);
    backWall.receiveShadow = true;
    group.add(backWall);

    // Rodapé de madeira na parede
    const baseboard = new THREE.Mesh(new THREE.BoxGeometry(24, 0.35, 0.48), darkWoodMat);
    baseboard.position.set(0, 0.175, -4.45);
    group.add(baseboard);

    for (const cx of [-4.2, 4.2]) {
      const col = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.36, 7, 20), stoneMat);
      col.position.set(cx, 3.5, -3.9);
      col.castShadow = true;
      const cap = new THREE.Mesh(new RoundedBoxGeometry(0.9, 0.24, 0.9, 3, 0.06), goldMat);
      cap.position.set(cx, 0.12, -3.9);
      group.add(col, cap);
    }

    // Balcão central com bordas arredondadas (topo exato em y = 1.13!)
    const counter = new THREE.Mesh(new RoundedBoxGeometry(4.4, 1.05, 1.2, 4, 0.06), woodMat);
    counter.position.set(0, 0.525, -0.35);
    counter.castShadow = true;
    counter.receiveShadow = true;
    group.add(counter);

    const counterTop = new THREE.Mesh(
      new RoundedBoxGeometry(4.6, 0.1, 1.35, 4, 0.04),
      new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.22,
 })
    );
    counterTop.position.set(0, 1.08, -0.35);
    counterTop.receiveShadow = true;
    group.add(counterTop);

    for (const lx of [-1.4, 1.4]) {
      const cord = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 2.2, 8), darkWoodMat);
      cord.position.set(lx, 4.4, -0.4);
      const shade = new THREE.Mesh(new THREE.ConeGeometry(0.32, 0.24, 20), goldMat);
      shade.position.set(lx, 3.3, -0.4);
      const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.11, 12, 12), new THREE.MeshBasicMaterial({ color: '#fef08a' }));
      bulb.position.set(lx, 3.18, -0.4);
      const warmSpot = new THREE.PointLight('#fde68a', 0.55, 6.5, 1.8);
      warmSpot.position.set(lx, 3.05, -0.35);
      group.add(cord, shade, bulb, warmSpot);
    }
    const bankRug = new THREE.Mesh(
      new RoundedBoxGeometry(3.2, 0.025, 2.0, 2, 0.01),
      new THREE.MeshStandardMaterial({ color: '#991b1b', roughness: 0.92 })
    );
    bankRug.position.set(0, 0.012, 0.8);
    bankRug.receiveShadow = true;
    group.add(bankRug, makePottedPlant(-2.3, -2.5), makePottedPlant(2.3, -2.5));
  } else if (envType === 'vault_room') {
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(22, 12, 0.4), new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.8 }));
    backWall.position.set(0, 6, -10);
    group.add(backWall);

    const steelMat = new THREE.MeshStandardMaterial({ color: '#64748b', metalness: 0.65, roughness: 0.3 });
    for (const side of [-2.3, 2.3]) {
      for (let z = -1.8; z >= -8.4; z -= 2.2) {
        const rack = new THREE.Group();
        rack.position.set(side, 0, z);
        for (const px of [-0.55, 0.55]) {
          const post = new THREE.Mesh(new RoundedBoxGeometry(0.1, 4.8, 0.9, 2, 0.02), steelMat);
          post.position.set(px, 2.4, 0);
          rack.add(post);
        }
        for (let y = 0.8; y <= 4.4; y += 0.9) {
          const shelf = new THREE.Mesh(new RoundedBoxGeometry(1.2, 0.07, 0.9, 2, 0.02), woodMat);
          shelf.position.set(0, y, 0);
          shelf.castShadow = true;
          rack.add(shelf);
          for (const iz of [-0.22, 0.22]) {
            const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.28, 0.22, 18), new THREE.MeshStandardMaterial({ color: '#eab308', roughness: 0.42, metalness: 0.25 }));
            wheel.position.set(0, y + 0.15, iz);
            rack.add(wheel);
          }
        }
        group.add(rack);
      }
    }

    for (let z = -1.5; z >= -8.5; z -= 2.8) {
      const strip = new THREE.Mesh(
        new RoundedBoxGeometry(1.6, 0.08, 0.28, 2, 0.02),
        new THREE.MeshBasicMaterial({ color: '#fef08a' })
      );
      strip.position.set(0, 4.9, z);
      group.add(strip);
    }
  } else if (envType === 'factory_floor') {
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(24, 10, 0.4), wallWarm);
    backWall.position.set(0, 5, -4.8);
    group.add(backWall);

    for (const rx of [-2.4, 2.4]) {
      for (let y = 0.6; y <= 3.6; y += 0.85) {
        const plank = new THREE.Mesh(new RoundedBoxGeometry(2.0, 0.08, 0.8, 2, 0.02), darkWoodMat);
        plank.position.set(rx, y, -3.4);
        group.add(plank);
        for (const cx of [-0.55, 0, 0.55]) {
          const item = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.2, 18), new THREE.MeshStandardMaterial({ color: '#f59e0b', roughness: 0.5 }));
          item.position.set(rx + cx, y + 0.14, -3.4);
          group.add(item);
        }
      }
    }

    const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.95, 20), darkWoodMat);
    barrel.position.set(1.5, 0.475, -1.6);
    barrel.castShadow = true;
    const crate = new THREE.Mesh(new RoundedBoxGeometry(0.85, 0.75, 0.85, 3, 0.05), woodMat);
    crate.position.set(-1.6, 0.375, -1.8);
    crate.castShadow = true;
    group.add(barrel, crate);
  } else if (envType === 'office_desk') {
    const wall = new THREE.Mesh(
      new THREE.BoxGeometry(22, 10, 0.4),
      new THREE.MeshStandardMaterial({ map: makeWallPanelTexture('#e2e8f0', '#cbd5e1', 10), roughness: 0.85 })
    );
    wall.position.set(0, 5, -4.2);
    group.add(wall);

    const frame = new THREE.Mesh(new RoundedBoxGeometry(2.4, 1.5, 0.12, 3, 0.03), darkWoodMat);
    frame.position.set(0, 2.9, -3.95);
    const art = new THREE.Mesh(new RoundedBoxGeometry(2.15, 1.25, 0.14, 2, 0.02), new THREE.MeshStandardMaterial({ color: '#38bdf8', roughness: 0.5 }));
    art.position.set(0, 2.9, -3.93);
    group.add(frame, art);

    // Escrivaninha chanfrada (topo em y = 0.98!)
    const desk = new THREE.Mesh(new RoundedBoxGeometry(3.4, 0.12, 1.3, 4, 0.04), woodMat);
    desk.position.set(0, 0.92, -0.4);
    desk.castShadow = true;
    desk.receiveShadow = true;
    const deskFront = new THREE.Mesh(new RoundedBoxGeometry(3.15, 0.88, 0.1, 3, 0.03), darkWoodMat);
    deskFront.position.set(0, 0.44, 0.15);
    deskFront.castShadow = true;
    for (const lx of [-1.5, 1.5]) {
      const leg = new THREE.Mesh(new RoundedBoxGeometry(0.12, 0.9, 1.1, 2, 0.02), darkWoodMat);
      leg.position.set(lx, 0.45, -0.4);
      group.add(leg);
    }
    group.add(desk, deskFront);
    const deskRug = new THREE.Mesh(new RoundedBoxGeometry(2.8, 0.025, 1.8, 2, 0.01), new THREE.MeshStandardMaterial({ color: '#1e3a8a', roughness: 0.92 }));
    deskRug.position.set(0, 0.012, 0.9);
    deskRug.receiveShadow = true;
    const lampBase = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.14, 0.06, 14), goldMat);
    lampBase.position.set(-1.2, 1.01, -0.4);
    const lampStem = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.35, 10), goldMat);
    lampStem.position.set(-1.2, 1.18, -0.4);
    const lampShade = new THREE.Mesh(new THREE.ConeGeometry(0.18, 0.16, 16), new THREE.MeshStandardMaterial({ color: '#15803d', roughness: 0.35 }));
    lampShade.position.set(-1.2, 1.38, -0.4);
    const monStand = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.08, 0.16, 12), new THREE.MeshStandardMaterial({ color: '#334155', metalness: 0.5 }));
    monStand.position.set(0.35, 1.06, -0.35);
    const monFrame = new THREE.Mesh(new RoundedBoxGeometry(0.92, 0.62, 0.07, 3, 0.02), new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.35 }));
    monFrame.position.set(0.35, 1.42, -0.35);
    const monScreen = new THREE.Mesh(new RoundedBoxGeometry(0.82, 0.50, 0.08, 2, 0.01), new THREE.MeshBasicMaterial({ color: '#0284c7' }));
    monScreen.position.set(0.35, 1.42, -0.34);
    const keyboard = new THREE.Mesh(new RoundedBoxGeometry(0.62, 0.03, 0.24, 2, 0.01), new THREE.MeshStandardMaterial({ color: '#e2e8f0', roughness: 0.5 }));
    keyboard.position.set(0.35, 0.99, 0.02);
    group.add(deskRug, lampBase, lampStem, lampShade, monStand, monFrame, monScreen, keyboard, makePottedPlant(-2.1, -2.3), makePottedPlant(2.1, -2.3));
  } else if (envType === 'street_plaza' || envType === 'city_rooftop') {
    const road = new THREE.Mesh(
      new THREE.PlaneGeometry(3.6, 22),
      new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.88 })
    );
    road.rotation.x = -Math.PI / 2;
    road.position.set(0, 0.01, -4.5);
    road.receiveShadow = true;
    group.add(road);

    for (let dz = 1.5; dz >= -11.5; dz -= 2.2) {
      const dash = new THREE.Mesh(
        new THREE.PlaneGeometry(0.14, 1.0),
        new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.85 })
      );
      dash.rotation.x = -Math.PI / 2;
      dash.position.set(0, 0.015, dz);
      group.add(dash);
    }

    // Postes de luz clássicos nas calçadas
    for (const lx of [-2.1, 2.1]) {
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.075, 2.9, 10), darkWoodMat);
      pole.position.set(lx, 1.45, -2.9);
      pole.castShadow = true;
      const globe = new THREE.Mesh(
        new THREE.SphereGeometry(0.16, 12, 12),
        new THREE.MeshBasicMaterial({ color: '#fef08a' })
      );
      globe.position.set(lx, 2.98, -2.9);
      group.add(pole, globe);
    }

    for (const bx of [-3.9, 3.9]) {
      const h = bx < 0 ? 5.2 : 6.0;
      const bld = new THREE.Mesh(
        new RoundedBoxGeometry(2.6, h, 2.6, 3, 0.08),
        new THREE.MeshStandardMaterial({ color: bx < 0 ? '#f59e0b' : '#f1f5f9', roughness: 0.72 })
      );
      bld.position.set(bx, h / 2, -5.2);
      bld.castShadow = true;
      bld.receiveShadow = true;
      group.add(bld);
      for (let wy = 1.4; wy <= h - 1.0; wy += 1.4) {
        const winFrame = new THREE.Mesh(new RoundedBoxGeometry(0.12, 0.82, 0.78, 2, 0.02), darkWoodMat);
        winFrame.position.set(bx + (bx < 0 ? 1.3 : -1.3), wy, -4.8);
        const win = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.68, 0.64), glassMat);
        win.position.set(bx + (bx < 0 ? 1.31 : -1.31), wy, -4.8);
        group.add(winFrame, win);
      }
    }

    const leafMat = new THREE.MeshStandardMaterial({ color: '#22c55e', roughness: 0.65 });
    for (const [tx, tz] of [[-2.2, -4.2], [2.2, -4.6]]) {
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.15, 1.3, 12), darkWoodMat);
      trunk.position.set(tx, 0.65, tz);
      trunk.castShadow = true;
      group.add(trunk);
      for (const [ox, oy, oz, r] of [[0, 1.75, 0, 0.62], [-0.32, 1.55, 0.18, 0.45], [0.32, 1.6, -0.15, 0.45]]) {
        const puff = new THREE.Mesh(new THREE.SphereGeometry(r, 16, 14), leafMat);
        puff.position.set(tx + ox, oy, tz + oz);
        puff.castShadow = true;
        group.add(puff);
      }
    }

    const cloudMat = new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.9, fog: false });
    for (const [cx, cy, cz] of [[-2.6, 5.8, -11.5], [2.4, 6.4, -12.0], [0.0, 7.0, -13.0]]) {
      for (const [ox, oy, r] of [[0, 0, 0.65], [-0.5, -0.1, 0.48], [0.5, -0.08, 0.5]]) {
        const puff = new THREE.Mesh(new THREE.SphereGeometry(r, 14, 12), cloudMat);
        puff.position.set(cx + ox, cy + oy, cz);
        group.add(puff);
      }
    }
  } else if (envType === 'bakery_shop') {
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(22, 10, 0.4), new THREE.MeshStandardMaterial({ color: '#fef3c7', roughness: 0.85 }));
    backWall.position.set(0, 5, -4.6);
    group.add(backWall);

    const counter = new THREE.Mesh(new RoundedBoxGeometry(4.2, 1.0, 1.15, 4, 0.06), woodMat);
    counter.position.set(0, 0.5, -0.5);
    counter.castShadow = true;
    const glassTop = new THREE.Mesh(
      new RoundedBoxGeometry(4.0, 0.48, 0.95, 3, 0.03),
      new THREE.MeshStandardMaterial({ color: '#e0f2fe', transparent: true, opacity: 0.42, roughness: 0.06,
 })
    );
    glassTop.position.set(0, 1.24, -0.5);
    group.add(counter, glassTop);

    const cakeColors = ['#f472b6', '#fb7185', '#facc15', '#a78bfa'];
    for (let i = 0; i < 4; i++) {
      const cake = new THREE.Mesh(
        new THREE.CylinderGeometry(0.24, 0.26, 0.22, 18),
        new THREE.MeshStandardMaterial({ color: cakeColors[i], roughness: 0.42 })
      );
      cake.position.set(-1.35 + i * 0.9, 1.12, -0.5);
      const icing = new THREE.Mesh(
        new THREE.CylinderGeometry(0.25, 0.25, 0.06, 18),
        new THREE.MeshStandardMaterial({ color: '#fffbeb', roughness: 0.25,
 })
      );
      icing.position.set(-1.35 + i * 0.9, 1.24, -0.5);
      group.add(cake, icing);
    }
    for (let i = -3; i <= 3; i++) {
      const stripe = new THREE.Mesh(
        new RoundedBoxGeometry(0.85, 0.35, 1.4, 2, 0.04),
        new THREE.MeshStandardMaterial({ color: i % 2 === 0 ? '#ef4444' : '#ffffff', roughness: 0.55 })
      );
      stripe.position.set(i * 0.85, 3.8, -1.6);
      stripe.rotation.x = 0.35;
      group.add(stripe);
    }
  } else if (envType === 'ocean_harbor') {
    const pier = new THREE.Mesh(new RoundedBoxGeometry(5.6, 0.35, 3.2, 3, 0.05), woodMat);
    pier.position.set(0, 0.05, 0.5);
    pier.receiveShadow = true;
    group.add(pier);

    const fortWall = new THREE.Mesh(new RoundedBoxGeometry(3.2, 2.6, 1.8, 3, 0.08), stoneMat);
    fortWall.position.set(-2.4, 1.3, -6.2);
    const fortTower = new THREE.Mesh(new THREE.CylinderGeometry(0.75, 0.85, 3.8, 18), stoneMat);
    fortTower.position.set(-3.4, 1.9, -6.0);
    group.add(fortWall, fortTower);
  } else if (envType === 'palace_throne') {
    const wall = new THREE.Mesh(
      new THREE.BoxGeometry(22, 10, 0.4),
      new THREE.MeshStandardMaterial({ map: makeWallPanelTexture('#7f1d1d', '#991b1b', 10), roughness: 0.78 })
    );
    wall.position.set(0, 5, -4.6);
    const carpet = new THREE.Mesh(new RoundedBoxGeometry(2.4, 0.03, 9.0, 2, 0.01), new THREE.MeshStandardMaterial({ color: '#dc2626', roughness: 0.9 }));
    carpet.position.set(0, 0.015, -0.5);
    carpet.receiveShadow = true;
    const throneBase = new THREE.Mesh(new RoundedBoxGeometry(1.4, 0.4, 1.2, 3, 0.05), goldMat);
    throneBase.position.set(0, 0.2, -2.0);
    const throneBack = new THREE.Mesh(new RoundedBoxGeometry(1.1, 2.3, 0.25, 3, 0.05), goldMat);
    throneBack.position.set(0, 1.45, -2.45);
    const cushion = new THREE.Mesh(new RoundedBoxGeometry(0.95, 0.25, 0.95, 4, 0.06), new THREE.MeshStandardMaterial({ color: '#b91c1c', roughness: 0.75 }));
    cushion.position.set(0, 0.52, -2.0);
    group.add(wall, carpet, throneBase, throneBack, cushion);
    for (const cx of [-2.8, 2.8]) {
      const col = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.32, 6.5, 18), goldMat);
      col.position.set(cx, 3.25, -3.5);
      group.add(col);
    }
  } else if (envType === 'battlefield') {
    const sandMat = new THREE.MeshStandardMaterial({ color: '#d97706', roughness: 0.92 });
    for (const sx of [-1.8, -0.9, 0.9, 1.8]) {
      const bag = new THREE.Mesh(new THREE.CapsuleGeometry(0.26, 0.55, 8, 12), sandMat);
      bag.rotation.z = Math.PI / 2;
      bag.position.set(sx, 0.26, -1.5);
      bag.castShadow = true;
      group.add(bag);
    }
    const ruinWall = new THREE.Mesh(new RoundedBoxGeometry(2.6, 2.2, 0.6, 3, 0.06), stoneMat);
    ruinWall.position.set(2.2, 1.1, -5.0);
    ruinWall.rotation.z = 0.08;
    group.add(ruinWall);
  } else if (envType === 'space_launch') {
    const pad = new THREE.Mesh(new RoundedBoxGeometry(5.2, 0.3, 4.2, 3, 0.05), new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.6 }));
    pad.position.set(0, 0.15, -1.0);
    const tower = new THREE.Mesh(new RoundedBoxGeometry(0.7, 5.8, 0.7, 2, 0.04), new THREE.MeshStandardMaterial({ color: '#f97316', roughness: 0.5 }));
    tower.position.set(-2.2, 2.9, -2.6);
    group.add(pad, tower);
  } else if (envType === 'mansion_exterior') {
    const canal = new THREE.Mesh(
      new THREE.BoxGeometry(24, 0.04, 2.2),
      new THREE.MeshStandardMaterial({ color: '#0284c7', roughness: 0.12,
 })
    );
    canal.position.set(0, 0.02, -5.8);
    const mansionBody = new THREE.Mesh(
      new RoundedBoxGeometry(4.8, 2.8, 2.4, 3, 0.08),
      new THREE.MeshStandardMaterial({ color: '#f8fafc', roughness: 0.68 })
    );
    mansionBody.position.set(0.4, 1.4, -3.2);
    mansionBody.castShadow = true;
    mansionBody.receiveShadow = true;
    const roof = new THREE.Mesh(
      new THREE.ConeGeometry(3.55, 1.3, 4),
      new THREE.MeshStandardMaterial({ color: '#b91c1c', roughness: 0.55 })
    );
    roof.rotation.y = Math.PI / 4;
    roof.position.set(0.4, 3.4, -3.2);
    roof.castShadow = true;
    const door = new THREE.Mesh(new RoundedBoxGeometry(0.78, 1.38, 0.12, 3, 0.03), goldMat);
    door.position.set(0.4, 0.69, -1.96);
    group.add(canal, mansionBody, roof, door);
    for (const cx of [-1.2, 2.0]) {
      const col = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.18, 2.75, 16), stoneMat);
      col.position.set(cx, 1.38, -1.9);
      col.castShadow = true;
      group.add(col);
    }
    for (const wx of [-0.65, 1.45]) {
      const wFrame = new THREE.Mesh(new RoundedBoxGeometry(0.72, 0.65, 0.12, 2, 0.02), darkWoodMat);
      wFrame.position.set(wx, 1.95, -1.97);
      const win = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.53, 0.13), new THREE.MeshBasicMaterial({ color: '#fef08a' }));
      win.position.set(wx, 1.95, -1.95);
      group.add(wFrame, win);
    }
    group.add(makePottedPlant(-2.4, -1.6), makePottedPlant(3.0, -1.6));
  } else if (envType === 'underground_mine') {
    const rockMat = new THREE.MeshStandardMaterial({ color: '#64748b', roughness: 0.9 });
    const deepRockMat = new THREE.MeshStandardMaterial({ color: '#475569', roughness: 0.92 });
    const backRock = new THREE.Mesh(new THREE.BoxGeometry(22, 11, 0.8), deepRockMat);
    backRock.position.set(0, 5.5, -8.5);
    group.add(backRock);

    for (const side of [-1, 1]) {
      for (let z = -1.5; z >= -7.5; z -= 2.0) {
        const boulder = new THREE.Mesh(new THREE.DodecahedronGeometry(1.15, 1), rockMat);
        boulder.scale.set(1.0, 2.4, 1.1);
        boulder.position.set(side * 2.9, 1.8, z);
        boulder.castShadow = true;
        group.add(boulder);
      }
    }
    for (const z of [-1.8, -4.4, -7.0]) {
      for (const sx of [-2.2, 2.2]) {
        const post = new THREE.Mesh(new RoundedBoxGeometry(0.24, 4.4, 0.24, 2, 0.03), darkWoodMat);
        post.position.set(sx, 2.2, z);
        post.castShadow = true;
        group.add(post);
      }
      const beam = new THREE.Mesh(new RoundedBoxGeometry(4.8, 0.26, 0.28, 2, 0.03), darkWoodMat);
      beam.position.set(0, 4.35, z);
      group.add(beam);
      const lantern = new THREE.Mesh(new THREE.SphereGeometry(0.16, 12, 12), new THREE.MeshBasicMaterial({ color: '#fbbf24' }));
      lantern.position.set(0, 4.02, z);
      group.add(lantern);
    }
    const ironMat = new THREE.MeshStandardMaterial({ color: '#94a3b8', metalness: 0.78, roughness: 0.28 });
    for (const rx of [-0.42, 0.42]) {
      const rail = new THREE.Mesh(new RoundedBoxGeometry(0.08, 0.06, 10, 2, 0.01), ironMat);
      rail.position.set(rx, 0.03, -2.5);
      group.add(rail);
    }
  } else if (envType === 'government_hall') {
    const wall = new THREE.Mesh(
      new THREE.BoxGeometry(22, 10, 0.4),
      new THREE.MeshStandardMaterial({ map: makeWallPanelTexture('#1e3a8a', '#1d4ed8', 10), roughness: 0.76 })
    );
    wall.position.set(0, 5, -4.6);
    const sealRing = new THREE.Mesh(new THREE.CylinderGeometry(0.95, 0.95, 0.1, 28), goldMat);
    sealRing.rotation.x = Math.PI / 2;
    sealRing.position.set(0, 2.9, -4.35);
    const sealInner = new THREE.Mesh(new THREE.CylinderGeometry(0.72, 0.72, 0.12, 28), new THREE.MeshStandardMaterial({ color: '#dc2626', roughness: 0.55 }));
    sealInner.rotation.x = Math.PI / 2;
    sealInner.position.set(0, 2.9, -4.33);
    const redCarpet = new THREE.Mesh(new RoundedBoxGeometry(2.6, 0.025, 8.0, 2, 0.01), new THREE.MeshStandardMaterial({ color: '#b91c1c', roughness: 0.9 }));
    redCarpet.position.set(0, 0.012, -0.5);
    redCarpet.receiveShadow = true;
    const podium = new THREE.Mesh(new RoundedBoxGeometry(1.15, 1.08, 0.65, 3, 0.04), woodMat);
    podium.position.set(0, 0.54, -0.55);
    podium.castShadow = true;
    group.add(wall, sealRing, sealInner, redCarpet, podium);
    for (const cx of [-2.8, 2.8]) {
      const col = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.32, 6.5, 18), stoneMat);
      col.position.set(cx, 3.25, -3.5);
      group.add(col);
    }
  } else if (envType === 'market_square') {
    for (const [bx, col] of [[-2.6, '#dc2626'], [2.6, '#2563eb']] as [number, string][]) {
      const stall = new THREE.Mesh(new RoundedBoxGeometry(1.8, 1.0, 1.2, 3, 0.05), woodMat);
      stall.position.set(bx, 0.5, -2.5);
      stall.castShadow = true;
      const awning = new THREE.Mesh(
        new RoundedBoxGeometry(2.05, 0.16, 1.5, 3, 0.04),
        new THREE.MeshStandardMaterial({ color: col, roughness: 0.52 })
      );
      awning.position.set(bx, 2.3, -2.5);
      awning.rotation.x = 0.25;
      awning.castShadow = true;
      for (const px of [-0.8, 0.8]) {
        const post = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 1.4, 10), darkWoodMat);
        post.position.set(bx + px, 1.65, -2.0);
        group.add(post);
      }
      group.add(stall, awning);
    }

    // Muro de pedra e fachadas ao fundo para fechar o horizonte da praça
    const lowWall = new THREE.Mesh(new RoundedBoxGeometry(16, 0.85, 0.45, 2, 0.04), stoneMat);
    lowWall.position.set(0, 0.425, -5.8);
    lowWall.receiveShadow = true;
    group.add(lowWall);

    const houseSpecs: [number, number, number, string, string][] = [
      [-4.2, 4.4, -7.8, '#fde68a', '#b91c1c'],
      [-1.3, 5.2, -8.2, '#fed7aa', '#9a3412'],
      [1.6, 4.6, -8.0, '#e0f2fe', '#1e40af'],
      [4.5, 5.0, -7.7, '#fecaca', '#7f1d1d'],
    ];
    for (const [hx, hh, hz, wallCol, roofCol] of houseSpecs) {
      const facade = new THREE.Mesh(
        new RoundedBoxGeometry(2.6, hh, 2.0, 3, 0.06),
        new THREE.MeshStandardMaterial({ color: wallCol, roughness: 0.78 })
      );
      facade.position.set(hx, hh / 2, hz);
      facade.castShadow = true;
      const roof = new THREE.Mesh(
        new THREE.ConeGeometry(2.05, 1.35, 4),
        new THREE.MeshStandardMaterial({ color: roofCol, roughness: 0.65 })
      );
      roof.rotation.y = Math.PI / 4;
      roof.position.set(hx, hh + 0.65, hz);
      group.add(facade, roof);
      for (const wx of [-0.6, 0.6]) {
        const win = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.58, 0.1), glassMat);
        win.position.set(hx + wx, hh - 1.35, hz + 1.01);
        group.add(win);
      }
    }

    // Postes e árvore na praça
    for (const lx of [-2.0, 2.0]) {
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 2.7, 10), darkWoodMat);
      pole.position.set(lx, 1.35, -4.6);
      const globe = new THREE.Mesh(new THREE.SphereGeometry(0.15, 12, 12), new THREE.MeshBasicMaterial({ color: '#fef08a' }));
      globe.position.set(lx, 2.78, -4.6);
      group.add(pole, globe);
    }
    const treeTrunk = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 1.4, 10), darkWoodMat);
    treeTrunk.position.set(0, 0.7, -5.0);
    const treeTop = new THREE.Mesh(new THREE.SphereGeometry(0.85, 14, 12), new THREE.MeshStandardMaterial({ color: '#16a34a', roughness: 0.68 }));
    treeTop.position.set(0, 2.0, -5.0);
    treeTop.castShadow = true;
    group.add(treeTrunk, treeTop);
  } else {
    const stage = new THREE.Mesh(new THREE.CylinderGeometry(2.6, 2.9, 0.25, 32), new THREE.MeshStandardMaterial({ color: '#334155', roughness: 0.4 }));
    stage.position.set(0, 0.125, -0.4);
    stage.receiveShadow = true;
    group.add(stage);

    for (const x of [-3.2, 3.2]) {
      const pillar = new THREE.Mesh(new RoundedBoxGeometry(0.7, 6.5, 0.7, 2, 0.05), new THREE.MeshStandardMaterial({ color: '#1e293b', roughness: 0.7 }));
      pillar.position.set(x, 3.25, -3.8);
      group.add(pillar);
    }
  }

  return { group, bgColor, fogColor, fogDensity };
}
