import React, { useEffect, useState } from 'react';
import type { FeynmanNode } from '../types/feynman';
import { chapterToBiome, soundEngine } from '../utils/soundEngine';

interface BiomeTransitionProps {
  node: FeynmanNode | null;
  onComplete: () => void;
}

/**
 * Illustrated full-screen biome entry transition using each chapter's 2.5D artwork
 * paired with dual biome atmospheric shutters and mascot crest.
 */
export const BiomeTransition: React.FC<BiomeTransitionProps> = ({ node, onComplete }) => {
  const [phase, setPhase] = useState<'closing' | 'hold' | 'opening'>('closing');

  useEffect(() => {
    if (!node) return;
    const biome = chapterToBiome(node.chapter_id);
    setPhase('closing');
    soundEngine.play(biome.sfx);

    const t1 = window.setTimeout(() => setPhase('hold'), 380);
    const t2 = window.setTimeout(() => setPhase('opening'), 780);
    const t3 = window.setTimeout(() => onComplete(), 1150);

    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.clearTimeout(t3);
    };
  }, [node, onComplete]);

  if (!node) return null;
  const biome = chapterToBiome(node.chapter_id);

  return (
    <div
      className={`biome-transition biome-transition--${phase}`}
      role="status"
      aria-live="polite"
    >
      <img
        className="bt-bg-art"
        src={`/app/assets/biomes/${biome.key}.jpg`}
        alt={biome.label}
      />
      <div className={`bt-shutter bt-shutter--left bt-shutter--${biome.key}`} />
      <div className={`bt-shutter bt-shutter--right bt-shutter--${biome.key}`} />

      <div className="bt-crest">
        <img
          src="/app/assets/mascot.png"
          alt="冒险家"
          style={{ width: 64, height: 64, objectFit: 'contain', marginBottom: 4 }}
        />
        <div>
          <span className="gold-pill">
            {biome.label} · LV.{node.level}
          </span>
        </div>
        <h2 style={{ margin: '8px 0 4px', fontSize: 20, fontWeight: 900 }}>{node.title}</h2>
        <p style={{ margin: 0, fontSize: 13, color: '#6b4e34', fontWeight: 700 }}>
          {biome.transitionHint}
        </p>
      </div>
    </div>
  );
};
