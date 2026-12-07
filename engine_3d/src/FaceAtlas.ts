import * as THREE from 'three';
import { ExpressionName, FaceExtra } from './types';

const textureCache = new Map<string, THREE.CanvasTexture>();

export function getFaceTexture(
  expression: ExpressionName,
  extra: FaceExtra = 'none',
  skinColor = '#f6c7a8',
  blink = false,
  eyes3D = true,
  speechLevel = 0 // 0=fechada/expressão, 1=entreaberta, 2=média, 3=bem aberta
): THREE.CanvasTexture {
  const sp = Math.max(0, Math.min(3, Math.round(speechLevel)));
  const key = `v9_${expression}_${extra}_${skinColor}_${blink ? 1 : 0}_${eyes3D ? 1 : 0}_${sp}`;
  const cached = textureCache.get(key);
  if (cached) return cached;

  const size = 512;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;

  // Fundo da pele humana estilizada com brilho suave na testa/bochechas (SSS simulado)
  ctx.fillStyle = skinColor;
  ctx.fillRect(0, 0, size, size);

  const warmGlow = ctx.createRadialGradient(256, 252, 24, 256, 252, 180);
  warmGlow.addColorStop(0, 'rgba(255, 245, 235, 0.22)');
  warmGlow.addColorStop(0.65, 'rgba(255, 210, 185, 0.06)');
  warmGlow.addColorStop(1, 'rgba(120, 60, 40, 0.08)');
  ctx.fillStyle = warmGlow;
  ctx.fillRect(0, 0, size, size);

  // Sombra suave embaixo do nariz e nas pálpebras inferiores para profundidade
  const noseShadow = ctx.createRadialGradient(256, 286, 4, 256, 286, 26);
  noseShadow.addColorStop(0, 'rgba(130, 60, 40, 0.16)');
  noseShadow.addColorStop(1, 'rgba(130, 60, 40, 0)');
  ctx.fillStyle = noseShadow;
  ctx.beginPath();
  ctx.ellipse(256, 286, 26, 14, 0, 0, Math.PI * 2);
  ctx.fill();

  // Bochechas coradas naturais com gradiente macio
  const blushAlpha =
    extra === 'blush' ? 0.36 : expression === 'happy' || expression === 'excited' ? 0.26 : 0.16;
  for (const bx of [168, 344]) {
    const bg = ctx.createRadialGradient(bx, 288, 4, bx, 288, 44);
    bg.addColorStop(0, `rgba(232, 92, 98, ${blushAlpha})`);
    bg.addColorStop(1, 'rgba(232, 92, 98, 0)');
    ctx.fillStyle = bg;
    ctx.beginPath();
    ctx.ellipse(bx, 288, 46, 25, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // Sardas discretas e fofas perto das bochechas
  ctx.fillStyle = 'rgba(155, 82, 58, 0.22)';
  for (const [fx, fy] of [[162, 284], [174, 290], [182, 282], [330, 282], [338, 290], [350, 284]]) {
    ctx.beginPath();
    ctx.arc(fx, fy, 2.2, 0, Math.PI * 2);
    ctx.fill();
  }

  const lx = 205;
  const rx = 307;
  const ey = 236;

  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  const use2DEyes = !eyes3D || expression === 'money_eyes' || expression === 'star_eyes';

  if (use2DEyes) {
    if (blink || expression === 'smile_closed') {
      ctx.strokeStyle = '#332220';
      ctx.lineWidth = 7;
      for (const x of [lx, rx]) {
        ctx.beginPath();
        if (expression === 'smile_closed') {
          ctx.arc(x, ey + 8, 22, Math.PI * 1.15, Math.PI * 1.85);
        } else {
          ctx.moveTo(x - 22, ey);
          ctx.lineTo(x + 22, ey);
        }
        ctx.stroke();
      }
    } else if (expression === 'money_eyes') {
      ctx.fillStyle = '#15803d';
      ctx.font = 'bold 54px sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('$', lx, ey);
      ctx.fillText('$', rx, ey);
    } else if (expression === 'star_eyes') {
      ctx.fillStyle = '#d97706';
      ctx.font = 'bold 52px sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('★', lx, ey);
      ctx.fillText('★', rx, ey);
    }
  }

  // --- BOCA + LIP-SYNC REALISTA ---
  const mx = 256;
  const my = 320;
  ctx.strokeStyle = '#5c2c26';
  ctx.lineWidth = 4.5;

  if (sp > 0 && expression !== 'shocked' && expression !== 'mindblown') {
    // Abertura dinâmica da boca sincronizada com a fala (wordTimings)
    const openH = sp === 1 ? 11 : sp === 2 ? 19 : 27;
    const openW = sp === 1 ? 22 : sp === 2 ? 27 : 30;
    const smileCurve =
      expression === 'angry' || expression === 'furious' || expression === 'sad' || expression === 'worried'
        ? -4
        : 6;

    ctx.fillStyle = '#7c1e2a';
    ctx.beginPath();
    ctx.ellipse(mx, my + 2, openW, openH, 0, 0, Math.PI * 2);
    ctx.fill();

    // Língua rosada dentro da boca
    if (sp >= 2) {
      ctx.fillStyle = '#fb7185';
      ctx.beginPath();
      ctx.ellipse(mx, my + openH * 0.45, openW * 0.56, openH * 0.42, 0, 0, Math.PI * 2);
      ctx.fill();
    }

    // Dentes superiores arredondados
    ctx.fillStyle = '#fffdf8';
    ctx.beginPath();
    ctx.roundRect(mx - openW * 0.7, my - openH * 0.85, openW * 1.4, Math.min(9, openH * 0.48), 4);
    ctx.fill();

    // Contorno suave dos lábios
    ctx.beginPath();
    ctx.ellipse(mx, my + 2, openW, openH + smileCurve * 0.1, 0, 0, Math.PI * 2);
    ctx.stroke();
  } else if (expression === 'happy' || expression === 'excited' || expression === 'star_eyes' || expression === 'money_eyes') {
    ctx.fillStyle = '#8b1e2b';
    ctx.beginPath();
    ctx.arc(mx, my - 6, 31, 0.08 * Math.PI, 0.92 * Math.PI);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = '#fb7185';
    ctx.beginPath();
    ctx.ellipse(mx, my + 14, 16, 8, 0, Math.PI, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = '#fffdf8';
    ctx.beginPath();
    ctx.roundRect(mx - 20, my - 5, 40, 8.5, 4);
    ctx.fill();

    ctx.beginPath();
    ctx.arc(mx, my - 6, 31, 0.08 * Math.PI, 0.92 * Math.PI);
    ctx.closePath();
    ctx.stroke();
  } else if (expression === 'smile_closed' || expression === 'smug' || expression === 'wink') {
    ctx.beginPath();
    ctx.arc(mx, my - 8, 22, 0.16 * Math.PI, 0.84 * Math.PI);
    ctx.stroke();
  } else if (expression === 'shocked' || expression === 'mindblown' || expression === 'oops') {
    const rW = expression === 'oops' ? 12 : 18;
    const rH = expression === 'oops' ? 16 : 24;
    ctx.fillStyle = '#7c1d28';
    ctx.beginPath();
    ctx.ellipse(mx, my + 4, rW, rH, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else if (expression === 'sad' || expression === 'worried' || expression === 'crying' || expression === 'furious') {
    ctx.beginPath();
    ctx.arc(mx, my + 20, 22, Math.PI * 1.15, Math.PI * 1.85);
    ctx.stroke();
  } else if (expression === 'angry' || expression === 'determined') {
    ctx.beginPath();
    ctx.moveTo(mx - 20, my + 6);
    ctx.quadraticCurveTo(mx, my + 1, mx + 20, my + 3);
    ctx.stroke();
  } else if (expression === 'thinking' || expression === 'confused' || expression === 'suspicious') {
    ctx.beginPath();
    ctx.moveTo(mx - 15, my + 4);
    ctx.quadraticCurveTo(mx, my - 3, mx + 16, my + 5);
    ctx.stroke();
  } else {
    ctx.beginPath();
    ctx.arc(mx, my - 5, 17, 0.2 * Math.PI, 0.8 * Math.PI);
    ctx.stroke();
  }

  // Sombra sutil do lábio inferior
  const lipShadow = ctx.createRadialGradient(mx, my + 32, 2, mx, my + 32, 20);
  lipShadow.addColorStop(0, 'rgba(130, 60, 40, 0.14)');
  lipShadow.addColorStop(1, 'rgba(130, 60, 40, 0)');
  ctx.fillStyle = lipShadow;
  ctx.beginPath();
  ctx.ellipse(mx, my + 32, 22, 8, 0, 0, Math.PI * 2);
  ctx.fill();

  if (extra === 'sweat_drop') {
    ctx.fillStyle = '#38bdf8';
    ctx.strokeStyle = '#0284c7';
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    ctx.moveTo(368, 175);
    ctx.quadraticCurveTo(388, 208, 368, 224);
    ctx.quadraticCurveTo(348, 208, 368, 175);
    ctx.fill();
    ctx.stroke();
  } else if (extra === 'tear_drop' || expression === 'crying') {
    ctx.fillStyle = '#60a5fa';
    for (const tx of [lx - 8, rx + 8]) {
      ctx.beginPath();
      ctx.ellipse(tx, ey + 34, 7, 13, 0, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (extra === 'anger_vein') {
    ctx.strokeStyle = '#ef4444';
    ctx.lineWidth = 5;
    const vx = 354;
    const vy = 165;
    ctx.beginPath();
    ctx.moveTo(vx - 10, vy - 14);
    ctx.quadraticCurveTo(vx - 2, vy - 2, vx - 14, vy + 2);
    ctx.moveTo(vx + 10, vy - 14);
    ctx.quadraticCurveTo(vx + 2, vy - 2, vx + 14, vy + 2);
    ctx.moveTo(vx - 14, vy + 12);
    ctx.quadraticCurveTo(vx, vy + 4, vx + 14, vy + 12);
    ctx.stroke();
  } else if (extra === 'sparkle') {
    ctx.fillStyle = '#fbbf24';
    ctx.font = 'bold 34px sans-serif';
    ctx.fillText('✦', 142, 168);
    ctx.fillText('✦', 362, 168);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  textureCache.set(key, tex);
  return tex;
}
