import React from 'react';
import { AbsoluteFill, Audio, staticFile } from 'remotion';
import { CaptionsOverlay } from './CaptionsOverlay';
import { ThreeSceneCanvas } from './ThreeSceneCanvas';
import { ScenePlan } from './types';

export const ShortComposition: React.FC<{ plan: ScenePlan }> = ({ plan }) => {
  return (
    <AbsoluteFill style={{ backgroundColor: '#111827' }}>
      <ThreeSceneCanvas plan={plan} />
      <CaptionsOverlay wordTimings={plan.wordTimings} />
      {plan.audioFile ? <Audio src={staticFile(plan.audioFile)} /> : null}
    </AbsoluteFill>
  );
};
