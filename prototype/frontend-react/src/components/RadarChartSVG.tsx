import React from 'react';

export interface RubricReport {
  accuracy: number;
  causality_and_boundary: number;
  player_grounding: number;
  clarity: number;
  total_score: number;
  top_flaw: string;
  evidence_quote: string;
  next_action: string;
}

interface RadarChartSVGProps {
  report: RubricReport;
}

/**
 * Pure inline SVG 4-axis diamond radar chart (0..25 per axis, zero external chart library).
 */
export const RadarChartSVG: React.FC<RadarChartSVGProps> = ({ report }) => {
  const cx = 140;
  const cy = 128;
  const maxR = 82;

  const axes = [
    { label: '概念准确', val: report.accuracy, dx: 0, dy: -1, lx: cx, ly: cy - maxR - 14, anchor: 'middle' as const },
    { label: '边界因果', val: report.causality_and_boundary, dx: 1, dy: 0, lx: cx + maxR + 10, ly: cy + 4, anchor: 'start' as const },
    { label: '玩家落地', val: report.player_grounding, dx: 0, dy: 1, lx: cx, ly: cy + maxR + 22, anchor: 'middle' as const },
    { label: '通俗清晰', val: report.clarity, dx: -1, dy: 0, lx: cx - maxR - 10, ly: cy + 4, anchor: 'end' as const },
  ];

  const rings = [0.25, 0.5, 0.75, 1.0];

  const scorePoints = axes
    .map((a) => {
      const ratio = Math.max(0, Math.min(1, Number(a.val || 0) / 25));
      return `${(cx + a.dx * maxR * ratio).toFixed(1)},${(cy + a.dy * maxR * ratio).toFixed(1)}`;
    })
    .join(' ');

  return (
    <svg
      viewBox="0 0 280 260"
      style={{ width: '100%', maxWidth: 300, display: 'block', margin: '0 auto' }}
      role="img"
      aria-label={`四维评分雷达图：概念准确 ${report.accuracy}，边界因果 ${report.causality_and_boundary}，玩家落地 ${report.player_grounding}，通俗清晰 ${report.clarity}`}
    >
      {/* Concentric diamond rings */}
      {rings.map((r) => {
        const pts = axes.map((a) => `${cx + a.dx * maxR * r},${cy + a.dy * maxR * r}`).join(' ');
        return <polygon key={r} points={pts} fill={r === 1 ? '#FFFDF7' : 'none'} stroke="#CBD5E1" strokeWidth="1.5" />;
      })}

      {/* Axis cross lines */}
      <line x1={cx} y1={cy - maxR} x2={cx} y2={cy + maxR} stroke="#94A3B8" strokeWidth="1.5" strokeDasharray="4 3" />
      <line x1={cx - maxR} y1={cy} x2={cx + maxR} y2={cy} stroke="#94A3B8" strokeWidth="1.5" strokeDasharray="4 3" />

      {/* Score polygon */}
      <polygon points={scorePoints} fill="rgba(34, 197, 94, 0.34)" stroke="#1E293B" strokeWidth="3" strokeLinejoin="round" />

      {/* Score dots */}
      {axes.map((a) => {
        const ratio = Math.max(0, Math.min(1, Number(a.val || 0) / 25));
        const px = cx + a.dx * maxR * ratio;
        const py = cy + a.dy * maxR * ratio;
        return <circle key={a.label} cx={px} cy={py} r="4.5" fill="#FDE047" stroke="#1E293B" strokeWidth="2" />;
      })}

      {/* Labels */}
      {axes.map((a) => (
        <text
          key={a.label}
          x={a.lx}
          y={a.ly}
          textAnchor={a.anchor}
          fontSize="12"
          fontWeight="800"
          fill="#1E293B"
        >
          {a.label} {a.val}/25
        </text>
      ))}
    </svg>
  );
};
