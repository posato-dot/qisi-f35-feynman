import React, { useEffect, useState } from 'react';
import type { FeynmanNode } from '../types/feynman';
import { chapterToBiome, soundEngine } from '../utils/soundEngine';

interface BiomeTransitionProps {
  node: FeynmanNode | null;
  onComplete: () => void;
}

/**
 * Full-screen biome-themed level entry transition:
 * - Phase 1 (0..420ms): Biome curtain closes (branches, mist, frost, stone gate, magma, star iris)
 * - Phase 2 (420..760ms): Level crest holds briefly while loading
 * - Phase 3 (760..1120ms): Curtain opens to reveal the challenge arena
 */
export const BiomeTransition: React.FC<BiomeTransitionProps> = ({ node, onComplete }) => {
  const [phase, setPhase] = useState<'closing' | 'hold' | 'opening'>('closing');

  useEffect(() => {
    if (!node) return;
    const biome = chapterToBiome(node.chapter_id);
    setPhase('closing');
    soundEngine.play(biome.sfx);

    const t1 = window.setTimeout(() => setPhase('hold'), 380);
    const t2 = window.setTimeout(() => setPhase('opening'), 760);
    const t3 = window.setTimeout(() => onComplete(), 1140);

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
      className={`biome-transition biome-transition--${biome.key} biome-transition--${phase}`}
      role="status"
      aria-live="polite"
    >
      {/* Left & Right Curtain Panels */}
      <div className="bt-panel bt-panel--left">
        {biome.key === 'forest' && (
          <svg className="bt-art" viewBox="0 0 200 400" preserveAspectRatio="none">
            <path d="M0,0 L160,0 C190,60 140,110 195,165 C150,210 195,270 165,330 C185,365 150,400 150,400 L0,400 Z" fill="#1B4332" />
            <path d="M0,30 L130,55 L95,85 L155,120 L105,155 L160,195 L90,235 L150,280 L100,320 L145,365 L0,385 Z" fill="#2D6A4F" opacity="0.9" />
            <circle cx="145" cy="90" r="24" fill="#40916C" />
            <circle cx="155" cy="210" r="28" fill="#40916C" />
            <circle cx="135" cy="320" r="22" fill="#52B788" />
          </svg>
        )}
        {biome.key === 'swamp' && (
          <div className="bt-mist bt-mist--left" />
        )}
        {biome.key === 'tundra' && (
          <svg className="bt-art" viewBox="0 0 200 400" preserveAspectRatio="none">
            <polygon points="0,0 175,0 140,70 195,130 145,205 190,275 150,340 180,400 0,400" fill="#0284C7" />
            <polygon points="0,0 140,0 115,85 160,150 110,220 155,295 115,400 0,400" fill="#7DD3FC" opacity="0.65" />
          </svg>
        )}
        {biome.key === 'ruins' && (
          <div className="bt-stone-door bt-stone-door--left">
            <span className="bt-rune">◈</span>
          </div>
        )}
        {biome.key === 'magma' && (
          <div className="bt-magma-wall bt-magma-wall--left" />
        )}
        {biome.key === 'meadow' && (
          <div className="bt-meadow-curtain bt-meadow-curtain--left" />
        )}
        {biome.key === 'starlight' && (
          <div className="bt-star-curtain bt-star-curtain--left" />
        )}
      </div>

      <div className="bt-panel bt-panel--right">
        {biome.key === 'forest' && (
          <svg className="bt-art" viewBox="0 0 200 400" preserveAspectRatio="none">
            <path d="M200,0 L40,0 C10,60 60,110 5,165 C50,210 5,270 35,330 C15,365 50,400 50,400 L200,400 Z" fill="#1B4332" />
            <path d="M200,30 L70,55 L105,85 L45,120 L95,155 L40,195 L110,235 L50,280 L100,320 L55,365 L200,385 Z" fill="#2D6A4F" opacity="0.9" />
            <circle cx="55" cy="110" r="26" fill="#40916C" />
            <circle cx="45" cy="240" r="24" fill="#52B788" />
          </svg>
        )}
        {biome.key === 'swamp' && (
          <div className="bt-mist bt-mist--right" />
        )}
        {biome.key === 'tundra' && (
          <svg className="bt-art" viewBox="0 0 200 400" preserveAspectRatio="none">
            <polygon points="200,0 25,0 60,70 5,130 55,205 10,275 50,340 20,400 200,400" fill="#0284C7" />
            <polygon points="200,0 60,0 85,85 40,150 90,220 45,295 85,400 200,400" fill="#7DD3FC" opacity="0.65" />
          </svg>
        )}
        {biome.key === 'ruins' && (
          <div className="bt-stone-door bt-stone-door--right">
            <span className="bt-rune">◈</span>
          </div>
        )}
        {biome.key === 'magma' && (
          <div className="bt-magma-wall bt-magma-wall--right" />
        )}
        {biome.key === 'meadow' && (
          <div className="bt-meadow-curtain bt-meadow-curtain--right" />
        )}
        {biome.key === 'starlight' && (
          <div className="bt-star-curtain bt-star-curtain--right" />
        )}
      </div>

      {/* Center Stage Crest */}
      <div className="bt-crest">
        <div className="bt-crest-tag">
          {biome.label} · LV.{node.level}
        </div>
        <h2 className="bt-crest-title">{node.title}</h2>
        <p className="bt-crest-sub">{biome.transitionHint}</p>
      </div>
    </div>
  );
};
