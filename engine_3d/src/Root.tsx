import React from 'react';
import { Composition } from 'remotion';
import { ShortComposition } from './ShortComposition';
import { ScenePlan } from './types';

// v17: o plano 3D é carregado em RUNTIME via CLI props (--props).
// NOTHING é importado estaticamente aqui — assim `npm run build` / tsc não falha
// por falta de engine_3d/public/scene_plan.json (arquivo runtime-only).
// Quando nenhum --props é passado (ex.: remotion studio), o default mínimo é
// usado para que a composição não quebre — o render real sempre passa --props.
const emptyPlan: ScenePlan = {
  title: '(plano ausente — passe --props=props.json)',
  language: 'pt',
  fps: 30,
  width: 1080,
  height: 1920,
  durationSec: 1,
  audioFile: '',
  wordTimings: [],
  charactersCatalog: [],
  shots: [],
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="Cartoon3DShort"
      component={ShortComposition}
      durationInFrames={30}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{ plan: emptyPlan }}
      calculateMetadata={({ props }) => {
        const p = (props as { plan: ScenePlan }).plan || emptyPlan;
        const f = p.fps || 30;
        return {
          durationInFrames: Math.max(30, Math.round((Number(p.durationSec) || 1) * f)),
          fps: f,
          width: 1080,
          height: 1920,
        };
      }}
    />
  );
};
