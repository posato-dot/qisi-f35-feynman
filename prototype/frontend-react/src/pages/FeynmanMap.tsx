import React, { useMemo, useState } from 'react';
import type { FeynmanNode, PackResponse, ProgressResponse } from '../types/feynman';
import { BookGlyph, ChapterIcon, FlameGlyph, LockGlyph, StarGlyph } from '../components/GameIcons';
import { SourceLibraryModal } from '../components/SourceLibraryModal';
import { chapterToBiome, soundEngine } from '../utils/soundEngine';

interface FeynmanMapProps {
  pack: PackResponse;
  progress: ProgressResponse;
  onStartNode: (node: FeynmanNode) => void;
}

/** Scenic flat-cartoon SVG background props for each biome zone. */
const BiomeBackdrop: React.FC<{ biomeKey: string }> = ({ biomeKey }) => {
  switch (biomeKey) {
    case 'meadow':
      return (
        <svg className="biome-backdrop-svg" viewBox="0 0 800 320" preserveAspectRatio="none">
          <circle cx="110" cy="64" r="32" fill="#FEF08A" />
          <ellipse cx="260" cy="60" rx="46" ry="18" fill="#FFFFFF" />
          <ellipse cx="640" cy="76" rx="58" ry="20" fill="#FFFFFF" />
          <path d="M0,260 Q180,185 380,255 T800,240 L800,320 L0,320 Z" fill="#4ADE80" />
          <path d="M0,285 Q240,230 500,285 T800,275 L800,320 L0,320 Z" fill="#22C55E" />
        </svg>
      );
    case 'forest':
      return (
        <svg className="biome-backdrop-svg" viewBox="0 0 800 320" preserveAspectRatio="none">
          <polygon points="70,290 120,120 170,290" fill="#15803D" />
          <polygon points="150,290 210,95 270,290" fill="#166534" />
          <polygon points="580,290 640,110 700,290" fill="#15803D" />
          <polygon points="670,290 730,130 790,290" fill="#166534" />
          <rect x="0" y="275" width="800" height="45" fill="#14532D" />
        </svg>
      );
    case 'swamp':
      return (
        <svg className="biome-backdrop-svg" viewBox="0 0 800 320" preserveAspectRatio="none">
          <ellipse cx="180" cy="240" rx="140" ry="30" fill="#0F766E" />
          <ellipse cx="620" cy="255" rx="160" ry="32" fill="#115E59" />
          <ellipse cx="140" cy="140" rx="160" ry="35" fill="#E2E8F0" opacity="0.55" />
          <ellipse cx="640" cy="160" rx="190" ry="40" fill="#CBD5E1" opacity="0.5" />
          <circle cx="170" cy="235" r="14" fill="#84CC16" />
          <circle cx="635" cy="252" r="16" fill="#84CC16" />
        </svg>
      );
    case 'tundra':
      return (
        <svg className="biome-backdrop-svg" viewBox="0 0 800 320" preserveAspectRatio="none">
          <polygon points="40,290 190,80 340,290" fill="#E0F2FE" />
          <polygon points="460,290 620,65 780,290" fill="#F0F9FF" />
          <circle cx="120" cy="60" r="4" fill="#FFFFFF" />
          <circle cx="310" cy="95" r="5" fill="#FFFFFF" />
          <circle cx="520" cy="50" r="4" fill="#FFFFFF" />
          <circle cx="710" cy="110" r="5" fill="#FFFFFF" />
          <rect x="0" y="275" width="800" height="45" fill="#BAE6FD" />
        </svg>
      );
    case 'ruins':
      return (
        <svg className="biome-backdrop-svg" viewBox="0 0 800 320" preserveAspectRatio="none">
          <circle cx="670" cy="80" r="48" fill="#FEF08A" opacity="0.7" />
          <rect x="65" y="130" width="38" height="160" fill="#92400E" />
          <rect x="135" y="175" width="34" height="115" fill="#78350F" />
          <rect x="650" y="145" width="40" height="145" fill="#92400E" />
          <rect x="0" y="275" width="800" height="45" fill="#78350F" />
        </svg>
      );
    case 'magma':
      return (
        <svg className="biome-backdrop-svg" viewBox="0 0 800 320" preserveAspectRatio="none">
          <polygon points="0,280 130,115 260,280" fill="#292524" />
          <polygon points="540,280 680,105 800,280" fill="#292524" />
          <path d="M0,280 Q200,250 400,280 T800,270 L800,320 L0,320 Z" fill="#F97316" />
          <circle cx="240" cy="140" r="4" fill="#FDE047" />
          <circle cx="480" cy="110" r="5" fill="#FDE047" />
          <circle cx="610" cy="160" r="3.5" fill="#FB923C" />
        </svg>
      );
    default: // starlight
      return (
        <svg className="biome-backdrop-svg" viewBox="0 0 800 320" preserveAspectRatio="none">
          <circle cx="90" cy="55" r="3" fill="#FEF08A" />
          <circle cx="220" cy="85" r="4" fill="#E0F2FE" />
          <circle cx="420" cy="40" r="3.5" fill="#FEF08A" />
          <circle cx="610" cy="70" r="4.5" fill="#BAE6FD" />
          <circle cx="725" cy="50" r="3" fill="#FEF08A" />
          <ellipse cx="400" cy="275" rx="220" ry="34" fill="#38BDF8" opacity="0.35" />
        </svg>
      );
  }
};

const ROW_ALIGNMENTS: Array<'left' | 'center' | 'right'> = ['left', 'center', 'right', 'center'];

export const FeynmanMap: React.FC<FeynmanMapProps> = ({ pack, progress, onStartNode }) => {
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [previewNode, setPreviewNode] = useState<FeynmanNode | null>(null);
  const [muted, setMuted] = useState<boolean>(() => soundEngine.isMuted());

  const nodeMap = useMemo(() => {
    const m = new Map<string, FeynmanNode>();
    for (const n of pack.nodes) m.set(n.node_id, n);
    return m;
  }, [pack.nodes]);

  const completedSet = useMemo(() => new Set(progress.completed_nodes), [progress.completed_nodes]);
  const unlockedBadgesSet = useMemo(() => new Set(progress.unlocked_badges), [progress.unlocked_badges]);

  const totalStars = useMemo(
    () => Object.values(progress.node_stars || {}).reduce((acc, s) => acc + Number(s || 0), 0),
    [progress.node_stars]
  );

  const highestClearedLevel = useMemo(() => {
    let maxLv = 0;
    for (const n of pack.nodes) {
      if (completedSet.has(n.node_id) && n.level > maxLv) maxLv = n.level;
    }
    return maxLv;
  }, [pack.nodes, completedSet]);

  // Allow exploring up to +2 levels ahead so learners can jump across nearby platforms
  const isNodeUnlocked = (node: FeynmanNode) =>
    node.level <= highestClearedLevel + 2 || completedSet.has(node.node_id);

  return (
    <div>
      {/* Sticky Adventure HUD */}
      <header className="hud-bar">
        <div className="hud-inner">
          <div className="brand-block">
            <span className="brand-stamp">F35</span>
            <div>
              <h1 className="brand-title">启思 · 游戏策划冒险岛</h1>
              <p className="brand-sub">7 大地貌世界 · {pack.nodes.length} 座费曼挑战平台</p>
            </div>
          </div>

          <div className="hud-stats">
            <span className="stat-pill stat-pill--flame" title="连续打卡天数">
              <FlameGlyph size={15} />
              {progress.streak_days} 天连胜
            </span>
            <span className="stat-pill stat-pill--stars" title="已获星级 / 总星级">
              <StarGlyph size={15} filled />
              {totalStars}/{pack.nodes.length * 3}
            </span>
            <button
              type="button"
              className="btn-paper"
              onClick={() => setMuted(soundEngine.toggleMute())}
              title="开关游戏音效"
            >
              {muted ? '🔇 静音' : '🔊 音效开'}
            </button>
            <button
              type="button"
              className="btn-ink"
              onClick={() => {
                soundEngine.play('open');
                setLibraryOpen(true);
              }}
            >
              <BookGlyph size={15} />
              溯源图鉴 ({pack.sources.length})
            </button>
          </div>
        </div>
      </header>

      <main className="world-shell">
        {/* Badge Shelf */}
        <section className="badge-shelf" aria-label="冒险徽章墙">
          <span className="badge-shelf-label">🏅 冒险徽章</span>
          {pack.badges.map((badge) => {
            const unlocked = unlockedBadgesSet.has(badge.badge_id);
            return (
              <span
                key={badge.badge_id}
                className={`badge-chip ${unlocked ? 'badge-chip--unlocked' : ''}`}
                title={badge.description}
              >
                {unlocked ? '★' : '☆'} {badge.title}
              </span>
            );
          })}
        </section>

        {/* 7 Biome World Zones */}
        {pack.chapters.map((chapter, chIndex) => {
          const biome = chapterToBiome(chapter.chapter_id);
          const rawNodes = chapter.node_ids
            .map((id) => nodeMap.get(id))
            .filter((n): n is FeynmanNode => Boolean(n));
          const chapterCleared = rawNodes.filter((n) => completedSet.has(n.node_id)).length;

          return (
            <section key={chapter.chapter_id} className={`biome-zone biome-zone--${biome.key}`}>
              <BiomeBackdrop biomeKey={biome.key} />

              <div className="biome-header">
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <span className="biome-tag">
                    <ChapterIcon chapterId={chapter.chapter_id} size={15} />
                    WORLD {chIndex + 1} · {biome.label}
                  </span>
                  <h2 className="biome-title">{chapter.title}</h2>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span className="biome-diff-pill">{biome.difficultyLabel}</span>
                  <span className="priority-tag">
                    {chapterCleared}/{rawNodes.length} 通关
                  </span>
                </div>
              </div>

              {/* Winding S-Curve Stepping Stone Platforms */}
              <div className="stage-track">
                {rawNodes.map((node, idx) => {
                  const unlocked = isNodeUnlocked(node);
                  const cleared = completedSet.has(node.node_id);
                  const isCurrent = unlocked && !cleared && node.level === highestClearedLevel + 1;
                  const stars = Number(progress.node_stars?.[node.node_id] || 0);
                  const align = ROW_ALIGNMENTS[(chIndex * 2 + idx) % ROW_ALIGNMENTS.length];

                  return (
                    <div key={node.node_id} className={`stage-row stage-row--${align}`}>
                      <div className="platform-wrapper">
                        {isCurrent && (
                          <div className="explorer-mascot">★ 当前冒险点</div>
                        )}

                        <div className="platform-stars" aria-label={`获得 ${stars} 颗星`}>
                          {[1, 2, 3].map((s) => (
                            <StarGlyph key={s} size={13} filled={stars >= s} />
                          ))}
                        </div>

                        <button
                          type="button"
                          disabled={!unlocked}
                          className={`platform-btn platform-btn--${biome.key} ${cleared ? 'platform-btn--cleared' : ''} ${isCurrent ? 'platform-btn--current' : ''} ${!unlocked ? 'platform-btn--locked' : ''}`}
                          onClick={() => {
                            soundEngine.play('step');
                            setPreviewNode(node);
                          }}
                        >
                          {!unlocked ? (
                            <LockGlyph size={20} />
                          ) : (
                            <>
                              <span className="platform-lv">LV.{node.level}</span>
                              <span className="platform-code">{node.node_id}</span>
                            </>
                          )}
                        </button>

                        <div className="platform-sign">
                          {node.title}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          );
        })}
      </main>

      {/* RPG-Style Stage Brief Popup */}
      {previewNode && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          onClick={() => {
            soundEngine.play('click');
            setPreviewNode(null);
          }}
        >
          <div className="modal-panel" style={{ maxWidth: 580 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <span className="level-badge">
                  {chapterToBiome(previewNode.chapter_id).label} · LV.{previewNode.level} ({previewNode.node_id})
                </span>
                <h2 style={{ margin: '8px 0 0', fontSize: 20, fontWeight: 900 }}>{previewNode.title}</h2>
              </div>
              <button
                type="button"
                className="btn-paper"
                onClick={() => {
                  soundEngine.play('click');
                  setPreviewNode(null);
                }}
              >
                返回地图
              </button>
            </div>

            <p style={{ fontSize: 14, marginTop: 0 }}>
              <strong>本关核心锚点：</strong>
              {previewNode.definition}
            </p>

            <div className="keyword-row" style={{ marginBottom: 14 }}>
              {previewNode.keywords.map((kw) => (
                <span key={kw} className="keyword-pill">
                  #{kw}
                </span>
              ))}
            </div>

            <div className="source-card" style={{ marginBottom: 16 }}>
              <strong style={{ fontSize: 13 }}>闯关三步曲（约 {previewNode.estimated_minutes} 分钟）：</strong>
              <ol style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 13, color: 'var(--ink-soft)' }}>
                <li>热身快测：{previewNode.warmup_questions.length} 道精选选择题热身</li>
                <li>3 轮费曼讲解：向 AI 策划萌新讲清概念、反例边界与通俗类比</li>
                <li>四维雷达结算：获取星级、连胜打卡与 1 条精准核心漏洞诊断</li>
              </ol>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
              <button
                type="button"
                className="btn-paper"
                onClick={() => {
                  soundEngine.play('open');
                  setPreviewNode(null);
                  setLibraryOpen(true);
                }}
              >
                <BookGlyph size={14} />
                查看关联资料 ({previewNode.source_ids.join(', ')})
              </button>
              <button
                type="button"
                className="btn-game"
                onClick={() => {
                  const chosen = previewNode;
                  setPreviewNode(null);
                  onStartNode(chosen);
                }}
              >
                踏上平台 · 开始挑战 ▶
              </button>
            </div>
          </div>
        </div>
      )}

      <SourceLibraryModal
        open={libraryOpen}
        sources={pack.sources}
        onClose={() => {
          soundEngine.play('click');
          setLibraryOpen(false);
        }}
      />
    </div>
  );
};
