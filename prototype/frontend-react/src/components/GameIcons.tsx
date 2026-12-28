import React from 'react';

interface IconProps {
  size?: number;
  className?: string;
}

/** Monochrome tabletop / game-design SVG icon set (offline-safe, inspired by Game Icons CC-BY 3.0). */
export const ChapterIcon: React.FC<{ chapterId: string; size?: number }> = ({ chapterId, size = 20 }) => {
  const common = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  switch (chapterId) {
    case 'CH1': // Core loop / dice
      return (
        <svg {...common}>
          <rect x="3" y="3" width="18" height="18" rx="3" />
          <circle cx="8.5" cy="8.5" r="1.2" fill="currentColor" />
          <circle cx="15.5" cy="8.5" r="1.2" fill="currentColor" />
          <circle cx="12" cy="12" r="1.2" fill="currentColor" />
          <circle cx="8.5" cy="15.5" r="1.2" fill="currentColor" />
          <circle cx="15.5" cy="15.5" r="1.2" fill="currentColor" />
        </svg>
      );
    case 'CH2': // Systems & combat / crossed swords
      return (
        <svg {...common}>
          <path d="M14.5 17.5L3 6V3h3l11.5 11.5" />
          <path d="M13 19l6-6" />
          <path d="M16 16l4 4" />
          <path d="M9.5 17.5L21 6V3h-3L6.5 14.5" />
        </svg>
      );
    case 'CH3': // Economy & numbers / scales
      return (
        <svg {...common}>
          <path d="M12 3v18" />
          <path d="M5 7h14" />
          <path d="M5 7l-2.5 6h5L5 7z" />
          <path d="M19 7l-2.5 6h5L19 7z" />
          <path d="M8 21h8" />
        </svg>
      );
    case 'CH4': // Level design / map compass
      return (
        <svg {...common}>
          <polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21" />
          <line x1="9" y1="3" x2="9" y2="18" />
          <line x1="15" y1="6" x2="15" y2="21" />
        </svg>
      );
    case 'CH5': // Narrative & UX / quill scroll
      return (
        <svg {...common}>
          <path d="M20.24 12.24a6 6 0 0 0-8.49-8.49L5 10.5V19h8.5z" />
          <line x1="16" y1="8" x2="2" y2="22" />
          <line x1="17.5" y1="15" x2="9" y2="15" />
        </svg>
      );
    case 'CH6': // Live ops & metrics / chart
      return (
        <svg {...common}>
          <path d="M3 3v18h18" />
          <path d="M7 15l4-4 3 3 5-6" />
        </svg>
      );
    default: // CH7 AI & Future / spark crystal
      return (
        <svg {...common}>
          <polygon points="12 2 15.5 8.5 22 12 15.5 15.5 12 22 8.5 15.5 2 12 8.5 8.5" />
          <circle cx="12" cy="12" r="2" />
        </svg>
      );
  }
};

export const StarGlyph: React.FC<IconProps & { filled?: boolean }> = ({ size = 15, filled = false }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill={filled ? '#D98A2B' : 'none'} stroke="#1F2937" strokeWidth="2" strokeLinejoin="round">
    <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
  </svg>
);

export const FlameGlyph: React.FC<IconProps> = ({ size = 16 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="#D94E3B" stroke="#1F2937" strokeWidth="1.8" strokeLinejoin="round">
    <path d="M12 2c.5 3.5-2 5.5-2 8.5 0 1.4 1 2.5 2.3 2.5 1.7 0 2.7-1.6 2.7-3.5 2.5 1.8 4 4.4 4 7.2A7 7 0 0 1 5 16.7C5 12 8.4 7.6 12 2z" />
  </svg>
);

export const BookGlyph: React.FC<IconProps> = ({ size = 16 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
    <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
  </svg>
);

export const LockGlyph: React.FC<IconProps> = ({ size = 14 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="4" y="11" width="16" height="10" rx="2" />
    <path d="M8 11V7a4 4 0 0 1 8 0v4" />
  </svg>
);
