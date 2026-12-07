import React from 'react';
import { Composition } from 'remotion';
import defaultPlan from '../public/scene_plan.json';
import { ShortComposition } from './ShortComposition';
import { ScenePlan } from './types';

export const RemotionRoot: React.FC = () => {
  const plan = defaultPlan as unknown as ScenePlan;
  const fps = plan.fps || 30;
  const durationInFrames = Math.max(30, Math.round((plan.durationSec || 10) * fps));

  return (
    <Composition
      id="Cartoon3DShort"
      component={ShortComposition}
      durationInFrames={durationInFrames}
      fps={fps}
      width={plan.width || 1080}
      height={plan.height || 1920}
      defaultProps={{ plan }}
      calculateMetadata={({ props }) => {
        const p = (props as { plan: ScenePlan }).plan || plan;
        const f = p.fps || 30;
        return {
          durationInFrames: Math.max(30, Math.round((p.durationSec || 10) * f)),
          fps: f,
          width: p.width || 1080,
          height: p.height || 1920,
        };
      }}
    />
  );
};
