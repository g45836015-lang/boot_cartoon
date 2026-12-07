// OLHOS v2: bundle 1x + renderStill em loop (frame-chave por shot)
const path = require('path');
const fs = require('fs');
const { bundle } = require('@remotion/bundler');
const { renderStill, selectComposition, openBrowser } = require('@remotion/renderer');

const ROOT = __dirname;
const OUT = '/home/user/analysis/render/stills';
const SCALE = 0.75;

// frames-chave: meio de cada shot + momentos de trigger
const FRAMES = [35, 114, 177, 192, 268, 375, 477, 547, 555, 623, 704, 783, 779, 858, 931, 992, 1065, 1086, 1148, 1235];

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  console.log('bundling...');
  const serveUrl = await bundle({ entryPoint: path.join(ROOT, 'src', 'index.ts') });
  console.log('bundle ok:', serveUrl);
  const comp = await selectComposition({ serveUrl, id: 'Cartoon3DShort' });
  console.log('comp:', comp.width, 'x', comp.height, comp.durationInFrames, 'frames');
  const browser = await openBrowser({ gl: 'swiftshader' });
  for (const f of FRAMES) {
    const out = path.join(OUT, `f${String(f).padStart(4, '0')}.png`);
    await renderStill({
      composition: comp,
      serveUrl,
      frame: f,
      output: out,
      browserInstance: browser,
      gl: 'swiftshader',
      scale: SCALE,
      chromiumOptions: { gl: 'swiftshader' },
    });
    console.log('still ok:', f, '->', out);
  }
  console.log('ALL STILLS DONE');
  process.exit(0);
})().catch((e) => { console.error('FATAL', e); process.exit(1); });
