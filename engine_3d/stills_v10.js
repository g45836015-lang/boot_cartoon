// OLHOS v10: stills do plano melhorado (inputProps) para verificação visual
const path = require('path');
const fs = require('fs');
const { bundle } = require('@remotion/bundler');
const { renderStill, selectComposition, openBrowser } = require('@remotion/renderer');

const ROOT = __dirname;
const OUT = '/home/user/analysis/render/stills_v10';
const SCALE = 0.75;
const FRAMES = [477, 605, 712, 1235];
const plan = require(path.join(ROOT, 'public', 'scene_plan_v10.json'));

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  console.log('bundling...');
  const serveUrl = await bundle({ entryPoint: path.join(ROOT, 'src', 'index.ts') });
  console.log('bundle ok');
  const comp = await selectComposition({ serveUrl, id: 'Cartoon3DShort' });
  const browser = await openBrowser({ gl: 'swiftshader' });
  for (const f of FRAMES) {
    const out = path.join(OUT, `f${String(f).padStart(4, '0')}.png`);
    await renderStill({
      composition: comp, serveUrl, frame: f, output: out,
      inputProps: { plan }, browserInstance: browser, gl: 'swiftshader', scale: SCALE,
    });
    console.log('still v10 ok:', f);
  }
  console.log('ALL V10 STILLS DONE');
  process.exit(0);
})().catch((e) => { console.error('FATAL', e); process.exit(1); });
