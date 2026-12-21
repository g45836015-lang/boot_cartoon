import React, { useLayoutEffect, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { useCurrentFrame, useVideoConfig, Easing } from 'remotion';
import {
  applyCharacterPose,
  attachPropToHand,
  buildCharacter3D,
  clearHeldProps,
  RiggedCharacter,
} from './Character3D';
import { buildDynamicWorld3D, mapEnvironmentToWorld, normalizeWorldSpec } from './DynamicWorld3D';
import {
  resolveCharacterPositions,
  ShotPhysicsBake,
  simulateShotPhysics,
} from './PhysicsWorld';
import { buildInfoProp3D, buildSceneProp, pruneLabelTextureCache, disposeLabelTextureCache } from './Props3D';
import { buildCrowd3D } from './Crowd3D';
import { CameraMoveType, ScenePlan, ShotSpec } from './types';

// v10.19 item 4: `spread` ABRE o enquadramento — multidões, objetos grandes e
// cenografia densa afastam a câmera e elevam o horizonte (o ambiente e a ação
// citados pela narração são os protagonistas, não um close nos bonecos)
function computeCameraPosition(
  move: CameraMoveType,
  target: [number, number, number],
  p: number,
  startOverride?: [number, number, number],
  endOverride?: [number, number, number],
  spread = 1
): [number, number, number] {
  const raw = computeCameraBase(move, target, p, startOverride, endOverride);
  if (spread === 1 || (startOverride && endOverride)) return raw;
  const tz = target[2];
  return [raw[0], raw[1] + (spread - 1) * 1.2, tz + (raw[2] - tz) * spread];
}

function computeCameraBase(
  move: CameraMoveType,
  target: [number, number, number],
  p: number,
  startOverride?: [number, number, number],
  endOverride?: [number, number, number]
): [number, number, number] {
  if (startOverride && endOverride) {
    return [
      THREE.MathUtils.lerp(startOverride[0], endOverride[0], p),
      THREE.MathUtils.lerp(startOverride[1], endOverride[1], p),
      THREE.MathUtils.lerp(startOverride[2], endOverride[2], p),
    ];
  }
  const tx = target[0];
  const ty = target[1];
  const tz = target[2];

  // Enquadramento amplo/médio estilo Ricks Clips: deixa o cenário 3D respirar e nunca corta cabeças!
  switch (move) {
    case 'dolly_in':
      return [tx + 0.18 * (1 - p), ty + 0.65 - 0.12 * p, tz + 7.9 - 1.0 * p];
    case 'dolly_out':
      return [tx - 0.15 * p, ty + 0.52 + 0.25 * p, tz + 6.6 + 1.4 * p];
    case 'orbit_left': {
      const ang = THREE.MathUtils.lerp(0.24, -0.24, p);
      const r = 7.4;
      return [tx + Math.sin(ang) * r, ty + 0.72, tz + Math.cos(ang) * r];
    }
    case 'orbit_right': {
      const ang = THREE.MathUtils.lerp(-0.24, 0.24, p);
      const r = 7.4;
      return [tx + Math.sin(ang) * r, ty + 0.72, tz + Math.cos(ang) * r];
    }
    case 'pan_left':
      return [tx + 0.35 - 0.7 * p, ty + 0.65, tz + 7.4];
    case 'pan_right':
      return [tx - 0.35 + 0.7 * p, ty + 0.65, tz + 7.4];
    case 'low_angle_push':
      return [tx + 0.1 * p, Math.max(0.75, ty - 0.2), tz + 7.2 - 0.8 * p];
    case 'over_shoulder':
      return [tx + 0.95 - 0.25 * p, ty + 0.85, tz + 6.9 - 0.4 * p];
    case 'vault_reveal':
      return [tx + 0.08 * (1 - p), ty + 0.65, tz + 8.1 - 1.8 * p];
    // v10.17 item 4: enquadramentos ABERTOS para grupos e objetos grandes
    case 'wide_establishing':
      return [tx + 0.5 * (1 - p), ty + 2.4 - 0.4 * p, tz + 11.0 - 0.9 * p];
    case 'crane_up':
      return [tx + 0.55 - 0.25 * p, Math.max(0.9, ty - 0.3) + 2.5 * p, tz + 8.6 - 0.7 * p];
    default:
      return [tx, ty + 0.65, tz + 7.4 - 0.6 * p];
  }
}

export const ThreeSceneCanvas: React.FC<{ plan: ScenePlan }> = ({ plan }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const timeSec = frame / fps;

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const envMapRef = useRef<THREE.Texture | null>(null);

  const activeShot: ShotSpec = useMemo(() => {
    const found = plan.shots.find((s) => timeSec >= s.startSec && timeSec < s.endSec);
    return found || plan.shots[plan.shots.length - 1];
  }, [plan.shots, timeSec]);

  const charMap = useMemo(() => {
    const m = new Map<string, RiggedCharacter>();
    for (const spec of plan.charactersCatalog) {
      m.set(spec.id, buildCharacter3D(spec));
    }
    return m;
  }, [plan.charactersCatalog]);

  // v10.19: cache de MUNDOS dinâmicos — worldSpec por shot; planos antigos caem
  // no mapeamento determinístico do ambiente legado (compatibilidade total).
  // v10.21 (2): normalizeWorldSpec HERDA o mundo do shot anterior quando o worldSpec
  // vem incompleto — NUNCA céu preto/chão branco por padrão.
  const worldCache = useMemo(() => {
    const cache = new Map<string, ReturnType<typeof buildDynamicWorld3D>>();
    let prevWorld: ReturnType<typeof normalizeWorldSpec> | undefined;
    for (const s of plan.shots) {
      const key = `w${s.id}_${s.lightingMood || 'warm_studio'}`;
      if (!cache.has(key)) {
        const normalized = s.worldSpec
          ? normalizeWorldSpec(s.worldSpec, prevWorld)
          : normalizeWorldSpec(mapEnvironmentToWorld(s.environment, s.lightingMood), prevWorld);
        prevWorld = normalized;
        cache.set(key, buildDynamicWorld3D(normalized));
      }
    }
    return cache;
  }, [plan.shots]);

  // Pré-simula física 3D determinística (cannon-es) para todas as tomadas
  const physicsCache = useMemo(() => {
    const map = new Map<number, ShotPhysicsBake>();
    for (const s of plan.shots) {
      map.set(s.id, simulateShotPhysics(s, fps));
    }
    return map;
  }, [plan.shots, fps]);

  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (!rendererRef.current) {
      const renderScale = 0.72; // 778x1382 nítido mantendo performance ágil em SwiftShader
      const renderer = new THREE.WebGLRenderer({
        canvas,
        antialias: false,
        preserveDrawingBuffer: true,
        powerPreference: 'default',
      });
      renderer.setSize(Math.round(width * renderScale), Math.round(height * renderScale), false);
      renderer.setPixelRatio(1);
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.BasicShadowMap;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.04;
      rendererRef.current = renderer;

      // Gera IBL (Image-Based Lighting) gratuito de estúdio para reflexos PBR em ouro, olhos, vidro e vinil
      const pmrem = new THREE.PMREMGenerator(renderer);
      const roomEnv = new RoomEnvironment();
      envMapRef.current = pmrem.fromScene(roomEnv, 0.04).texture;
      roomEnv.dispose();
      pmrem.dispose();
    }
    return () => {
      // mantém renderer durante renderizações de frames
      // v10.23.1 FASE 1 (aut. A): encerramento do ciclo de vida — flush DETERMINÍSTICO
      // do registro de rótulos (LRU + evictadas, cada textura EXATAMENTE 1x). NÃO roda
      // entre frames: deps [width,height] são fixas por composição (plan 1080x1920,
      // calculateMetadata idêntico) -> só dispara no UNMOUNT. No unmount a cena do
      // último frame já é unreachable (o efeito de frame não tem cleanup nem refs
      // persistentes) -> não existe textura "necessária". Remontagem re-busca e
      // recria determinísticamente (mesmo texto => mesmo desenho). Seguro com registro
      // vazio (itera Map vazio = no-op). renderer NÃO é tocado aqui (fora do escopo).
      disposeLabelTextureCache();
    };
  }, [width, height]);

  // Render síncrono em useLayoutEffect antes da captura de tela do Remotion
  useLayoutEffect(() => {
    const renderer = rendererRef.current;
    if (!renderer) return;

    // v10.23.1 FASE 1 (revisão GPU): reconciliação por geração — ANTES dos builds
    // deste frame. Todo material com rótulo é reconstruído abaixo (tempNodes por
    // frame) e re-sela sua textura como "em uso"; entradas sem fetch há >2 frames
    // não têm material vivo e são descartadas da VRAM (dispose). Único caller
    // de produção; contrato completo em Props3D.ts (pruneLabelTextureCache).
    pruneLabelTextureCache();

    const scene = new THREE.Scene();
    // v10.19 item 1: MUNDO DINÂMICO — céu, chão procedural e perímetro vêm do worldSpec
    const worldKey = `w${activeShot.id}_${activeShot.lightingMood || 'warm_studio'}`;
    const env =
      worldCache.get(worldKey) ||
      buildDynamicWorld3D(activeShot.worldSpec || mapEnvironmentToWorld(activeShot.environment, activeShot.lightingMood));

    scene.background = new THREE.Color(env.bgColor);
    scene.fog = new THREE.FogExp2(env.fogColor, env.fogDensity);
    if (envMapRef.current) {
      scene.environment = envMapRef.current;
      scene.environmentIntensity = activeShot.lightingMood === 'dramatic_vault' ? 0.45 : 0.68;
    }
    scene.add(env.group);

    // Iluminação 3-pontos TINTADA pela atmosfera do mundo (Key + Fill + Rim de recorte)
    const atm = activeShot.worldSpec?.atmosphere;
    const hemi = new THREE.HemisphereLight(atm?.ambientColor || '#fffaf0', '#334155', 0.92);
    scene.add(hemi);

    const keyLight = new THREE.DirectionalLight(atm?.directionalColor || '#fff5e6', 1.75);
    keyLight.position.set(5.2, 8.5, 5.2);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(512, 512);
    keyLight.shadow.camera.near = 0.5;
    keyLight.shadow.camera.far = 25;
    keyLight.shadow.camera.left = -6.5;
    keyLight.shadow.camera.right = 6.5;
    keyLight.shadow.camera.top = 6.5;
    keyLight.shadow.camera.bottom = -6.5;
    keyLight.shadow.bias = -0.0012;
    keyLight.shadow.normalBias = 0.035;
    scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight('#dbeafe', 0.58);
    fillLight.position.set(-5.0, 3.8, 4.2);
    scene.add(fillLight);

    const rimLight = new THREE.DirectionalLight('#bae6fd', 0.85);
    rimLight.position.set(-3.2, 4.8, -5.5);
    scene.add(rimLight);

    const shotDur = Math.max(0.2, activeShot.endSec - activeShot.startSec);
    const shotTime = Math.max(0, timeSec - activeShot.startSec);
    const shotProg = THREE.MathUtils.clamp(shotTime / shotDur, 0, 1);
    // v10.16 item 1: progresso da CÂMERA com Easing.bezier — dolly/orbit ganham
    // aceleração suave e desaceleram no fim (fim do movimento robótico)
    const camProg = Easing.bezier(0.25, 1, 0.5, 1)(shotProg);

    // Sincronia labial (Lip-sync) guiada por wordTimings do plano
    const activeWord = plan.wordTimings?.find((w) => timeSec >= w.start && timeSec <= w.end);
    let globalSpeechLevel = 0;
    if (activeWord) {
      const wDur = Math.max(0.06, activeWord.end - activeWord.start);
      const wProg = (timeSec - activeWord.start) / wDur;
      const syll = Math.abs(Math.sin(timeSec * 17.5 + activeWord.word.length));
      const envFade = Math.sin(Math.min(1, Math.max(0, wProg)) * Math.PI);
      globalSpeechLevel = THREE.MathUtils.clamp(0.32 + 0.68 * syll * (0.55 + 0.45 * envFade), 0, 1);
    }

    // Escolhe qual personagem está falando na tomada (para cenas de diálogo não moverem todos juntos)
    let speakerIdx = -1;
    if (globalSpeechLevel > 0 && activeShot.characters.length > 0) {
      const talkingPoseIdx = activeShot.characters.findIndex(
        (c) =>
          c.gesture === 'talk' ||
          c.gesture === 'point_up' ||
          c.gesture === 'point_command' ||
          c.gesture === 'present_object'
      );
      if (talkingPoseIdx >= 0) {
        speakerIdx = talkingPoseIdx;
      } else if (activeShot.characters.length === 1) {
        speakerIdx = 0;
      } else {
        const heroIdx = activeShot.characters.findIndex((c) => c.characterId === 'hero');
        speakerIdx = heroIdx >= 0 ? heroIdx : 0;
      }
    }

    // Personagens da tomada com trava anti-colisão contra outros personagens e móveis
    const resolvedChars = resolveCharacterPositions(activeShot.characters, activeShot.environment, shotProg);
    const usedIds = new Map<string, number>();
    activeShot.characters.forEach((cp, cIdx) => {
      const seen = usedIds.get(cp.characterId) || 0;
      usedIds.set(cp.characterId, seen + 1);
      let rig = seen === 0 ? charMap.get(cp.characterId) : undefined;
      if (!rig) {
        const spec = plan.charactersCatalog.find((c) => c.id === cp.characterId) || plan.charactersCatalog[0];
        if (!spec) return;
        rig = buildCharacter3D(spec);
      }

      clearHeldProps(rig);
      if (cp.heldProp) {
        const heldMesh = buildSceneProp(
          { type: cp.heldProp, position: [0, 0, 0], animate: 'none', scale: 1.05 },
          shotTime,
          fps,
          true
        );
        attachPropToHand(rig, heldMesh, cp.heldHand || 'right', cp.heldProp);
      }

      const rPos = resolvedChars[cIdx] || { x: cp.position[0], y: cp.position[1], z: cp.position[2], rotY: cp.rotationY ?? 0 };
      rig.root.position.set(rPos.x, rPos.y, rPos.z);
      rig.root.rotation.y = rPos.rotY;

      const trigOff = cp.gestureTriggerSec !== undefined ? cp.gestureTriggerSec - activeShot.startSec : 0;
      const altOff = cp.expressionAltSec !== undefined ? cp.expressionAltSec - activeShot.startSec : undefined;
      const charSpeech = cIdx === speakerIdx ? globalSpeechLevel : 0;
      applyCharacterPose(
        rig,
        cp.gesture,
        cp.expression,
        cp.extra || 'none',
        shotTime,
        trigOff,
        fps,
        cp.expressionAlt,
        altOff,
        cp.heldHand,
        charSpeech
      );
      scene.add(rig.root);
    });

    // Props 3D da tomada com física determinística (cannon-es) + placas flutuantes
    const tempNodes = new THREE.Group();
    const shotBake = physicsCache.get(activeShot.id);

    activeShot.props.forEach((prop, pIdx) => {
      // v10.16 item 2: triggerSec convertido para tempo LOCAL do shot UMA vez —
      // o prop nasce NA palavra citada (binding do storyboard_director), e a física
      // também só começa nesse instante (o bake é indexado pelo tempo pós-trigger)
      const trigLocal = (prop.triggerSec ?? activeShot.startSec) - activeShot.startSec;
      if (shotTime < trigLocal - 0.02) return;
      const pMeta = shotBake?.props[pIdx];
      if (pMeta && pMeta.isDynamic) {
        const physicsT = Math.max(0, shotTime - trigLocal);
        const fIdx = Math.min(pMeta.frames.length - 1, Math.max(0, Math.round(physicsT * fps)));
        const tr = pMeta.frames[fIdx];
        if (!tr || !tr.visible) return;
        const meshGroup = buildSceneProp({ ...prop, triggerSec: trigLocal }, shotTime, fps, true);
        meshGroup.position.set(-pMeta.centerOffset[0], -pMeta.centerOffset[1], -pMeta.centerOffset[2]);

        const pivot = new THREE.Group();
        pivot.position.set(tr.position[0], tr.position[1], tr.position[2]);
        pivot.quaternion.set(tr.quaternion[0], tr.quaternion[1], tr.quaternion[2], tr.quaternion[3]);
        pivot.add(meshGroup);
        tempNodes.add(pivot);
      } else {
        tempNodes.add(buildSceneProp({ ...prop, triggerSec: trigLocal }, shotTime, fps));
      }
    });
    // v10.17 item 3: multidões leves — nascem no triggerSec (palavra exata) e,
    // se 'on_prop', balançam junto com o prop pai (mesma fase do 'float')
    for (const crowd of activeShot.crowds || []) {
      const trigLocal = (crowd.triggerSec ?? activeShot.startSec) - activeShot.startSec;
      if (shotTime < trigLocal - 0.02) continue;
      tempNodes.add(buildCrowd3D({ ...crowd, triggerSec: trigLocal }, shotTime, fps));
    }
    for (const info of activeShot.infoProps || []) {
      const adjInfo = { ...info, triggerSec: info.triggerSec - activeShot.startSec };
      tempNodes.add(buildInfoProp3D(adjInfo, shotTime, fps));
    }

    // Partículas atmosféricas sutis (poeira dourada/brilho ambiental 3D)
    const isOutdoor = atm
      ? !atm.isIndoor
      : activeShot.environment === 'street_plaza' ||
        activeShot.environment === 'market_square' ||
        activeShot.environment === 'mansion_exterior' ||
        activeShot.environment === 'ocean_harbor';
    const moteGeo = new THREE.SphereGeometry(0.022, 6, 6);
    const moteMat = new THREE.MeshBasicMaterial({
      color: isOutdoor ? '#ffffff' : '#fef08a',
      transparent: true,
      opacity: isOutdoor ? 0.34 : 0.42,
    });
    for (let m = 0; m < 18; m++) {
      const mote = new THREE.Mesh(moteGeo, moteMat);
      const bx = Math.sin(m * 1.93) * 2.6;
      const by = 0.7 + ((m * 0.47 + timeSec * 0.16) % 2.9);
      const bz = -2.2 + ((m * 0.83) % 3.6);
      mote.position.set(bx + Math.sin(timeSec * 0.9 + m) * 0.18, by, bz);
      tempNodes.add(mote);
    }

    scene.add(tempNodes);

    // Câmera 9:16 vertical em movimento contínuo (Regra 6)
    const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 60);
    // v10.19 item 4: planos ABERTOS automáticos — multidões, objetos grandes
    // (scale >= 1.5) e cenografia densa abrem a câmera; centro livre para a ação
    const bigPropScale = Math.max(1, ...(activeShot.props || []).map((p) => p.scale ?? 1));
    const scatterN = (activeShot.worldSpec?.perimeterScatter || []).reduce((a, b) => a + (b.count || 0), 0);
    const crowdN = (activeShot.crowds || []).reduce((a, c) => a + (c.count || 0), 0);
    const openFraming = crowdN > 0 || bigPropScale >= 1.5 || scatterN >= 24;
    const spread = !openFraming ? 1 : bigPropScale >= 1.8 || scatterN >= 44 || crowdN >= 40 ? 1.45 : 1.28;
    const camPos = computeCameraPosition(
      activeShot.cameraMove,
      activeShot.cameraTarget,
      camProg,
      activeShot.cameraStartPos,
      activeShot.cameraEndPos,
      spread
    );
    camera.position.set(...camPos);
    // v10.16 item 1: handheld orgânico sutil (sin/cos em frequências incongruentes) —
    // a câmera NUNCA está congelada, mas o amplitude é imperceptível como "shake"
    camera.position.x += Math.sin(timeSec * 1.7) * 0.02 + Math.sin(timeSec * 0.9) * 0.012;
    camera.position.y += Math.cos(timeSec * 2.3) * 0.015;
    // v10.16 item 2: impulso do lookAt para o prop que ACABOU de nascer no triggerSec
    // (glance de ~0.45s que "apresenta" o elemento novo ao espectador)
    const look = new THREE.Vector3(...activeShot.cameraTarget);
    let newest: { pos: [number, number, number]; dt: number } | null = null;
    for (const prop of activeShot.props) {
      const dtp = shotTime - ((prop.triggerSec ?? activeShot.startSec) - activeShot.startSec);
      if (dtp >= 0 && dtp <= 0.45 && (!newest || dtp < newest.dt)) {
        newest = { pos: prop.position, dt: dtp };
      }
    }
    if (newest) {
      look.lerp(
        new THREE.Vector3(newest.pos[0], newest.pos[1], newest.pos[2]),
        0.35 * (1 - newest.dt / 0.45)
      );
    }
    look.x += Math.cos(timeSec * 2.3) * 0.03;
    look.y += Math.sin(timeSec * 1.7) * 0.02;
    camera.lookAt(look);

    renderer.render(scene, camera);
  }, [activeShot, charMap, fps, height, physicsCache, plan.charactersCatalog, plan.wordTimings, timeSec, width, worldCache]);

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%' }}>
      <canvas
        ref={canvasRef}
        width={width}
        height={height}
        style={{ width: '100%', height: '100%', display: 'block' }}
      />
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          background:
            'radial-gradient(ellipse at center, rgba(0,0,0,0) 62%, rgba(10,15,28,0.28) 100%)',
        }}
      />
    </div>
  );
};
