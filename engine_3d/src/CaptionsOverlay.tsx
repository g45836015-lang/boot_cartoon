import React, { useMemo } from 'react';
import { useCurrentFrame, useVideoConfig } from 'remotion';
import { WordTiming } from './types';

interface WordChunk {
  words: WordTiming[];
  start: number;
  end: number;
}

export const CaptionsOverlay: React.FC<{ wordTimings: WordTiming[] }> = ({ wordTimings }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const chunks: WordChunk[] = useMemo(() => {
    const out: WordChunk[] = [];
    let cur: WordTiming[] = [];
    let charCount = 0;

    for (const wt of wordTimings) {
      const wlen = wt.word.length;
      if (cur.length > 0 && (cur.length >= 2 || charCount + wlen + 1 > 13)) {
        out.push({
          words: cur,
          start: cur[0].start,
          end: cur[cur.length - 1].end,
        });
        cur = [wt];
        charCount = wlen;
      } else {
        cur.push(wt);
        charCount += (cur.length > 1 ? 1 : 0) + wlen;
      }
    }
    if (cur.length > 0) {
      out.push({
        words: cur,
        start: cur[0].start,
        end: cur[cur.length - 1].end,
      });
    }
    return out;
  }, [wordTimings]);

  const active = chunks.find((c) => t >= c.start - 0.04 && t <= c.end + 0.12);
  if (!active) return null;

  return (
    <div
      style={{
        position: 'absolute',
        left: 70,
        right: 120,
        bottom: 615, // Safe Zone estrita: 32% da base, 100% livre da UI inferior e acima dos pés!
        display: 'flex',
        justifyContent: 'center',
        flexWrap: 'wrap',
        columnGap: '22px',
        rowGap: '10px',
        pointerEvents: 'none',
      }}
    >
      {active.words.map((w, idx) => {
        const isCurrent = t >= w.start - 0.02 && t <= w.end + 0.06;
        return (
          <span
            key={`${w.start}_${idx}`}
            style={{
              display: 'inline-block',
              fontFamily: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
              fontWeight: 900,
              fontSize: 60,
              lineHeight: 1.15,
              textTransform: 'uppercase',
              color: isCurrent ? '#facc15' : '#ffffff',
              transform: isCurrent ? 'scale(1.06)' : 'scale(1)',
              textShadow:
                '-4px -4px 0 #000, 4px -4px 0 #000, -4px 4px 0 #000, 4px 4px 0 #000, 0 8px 18px rgba(0,0,0,0.65)',
              letterSpacing: '0.5px',
            }}
          >
            {w.word}
          </span>
        );
      })}
    </div>
  );
};
