import React, { useMemo, useState } from 'react';
import type { FeynmanNode, PackResponse, ProgressResponse } from '../types/feynman';
import { FlameGlyph, LockGlyph, StarGlyph } from '../components/GameIcons';
import { SourceLibraryModal } from '../components/SourceLibraryModal';
import { StudyGuideModal } from '../components/StudyGuideModal';
import { chapterToBiome, soundEngine } from '../utils/soundEngine';

interface FeynmanMapProps {
  pack: PackResponse;
  progress: ProgressResponse;
  onStartNode: (node: FeynmanNode) => void;
}

/** Coordinates (x%, y%) placing stepping-stone platforms directly along each island's illustrated paths. */
function getPlatformCoords(count: number): Array<{ x: number; y: number }> {
  if (count === 1) return [{ x: 50, y: 54 }];
  if (count === 2) {
    return [
      { x: 32, y: 60 },
      { x: 68, y: 44 },
    ];
  }
  if (count === 3) {
    return [
      { x: 25, y: 63 },
      { x: 51, y: 44 },
      { x: 76, y: 60 },
    ];
  }
  return [
    { x: 22, y: 66 },
    { x: 42, y: 42 },
    { x: 64, y: 62 },
    { x: 80, y: 38 },
  ];
}

export const FeynmanMap: React.FC<FeynmanMapProps> = ({ pack, progress, onStartNode }) => {
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [badgesOpen, setBadgesOpen] = useState(false);
  const [previewNode, setPreviewNode] = useState<FeynmanNode | null>(null);
  const [studyNode, setStudyNode] = useState<FeynmanNode | null>(null);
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

  const isNodeUnlocked = (node: FeynmanNode) =>
    node.level <= highestClearedLevel + 2 || completedSet.has(node.node_id);

  return (
    <div>
      {/* Top Game HUD */}
      <header className="hud-bar">
        <div className="hud-inner">
          <div className="player-badge">
            <div className="player-avatar-frame">
              <img src="/app/assets/mascot.png" alt="小冒险家" />
            </div>
            <div>
              <h1 className="brand-title">启思 · 浮岛冒险图鉴</h1>
              <p className="brand-sub">游戏策划全栈 · 7 座生态浮岛 · {pack.nodes.length} 关费曼试炼</p>
            </div>
          </div>

          <div className="hud-pills">
            <span className="hud-pill" title="连续打卡天数">
              <FlameGlyph size={14} />
              {progress.streak_days} 天连胜
            </span>
            <span className="hud-pill" title="已获星级">
              <StarGlyph size={14} filled />
              {totalStars} / {pack.nodes.length * 3}
            </span>
            <span className="hud-pill" title="通关进度">
              🏝️ {progress.completed_nodes.length}/{pack.nodes.length}
            </span>
          </div>
        </div>
      </header>

      <main className="world-shell">
        <div className="world-intro-banner">
          <div>
            <strong style={{ fontSize: 15, color: '#FEF3C7' }}>
              ✨ 冒险指南：先点浮岛上的关卡平台「📖 去学习」，再「▶ 开始挑战」
            </strong>
            <div style={{ fontSize: 12.5, color: '#A7F3D0', marginTop: 2 }}>
              7 座浮岛由浅入深暗示难度：晨光草原 → 密语森林 → 迷雾沼泽 → 晶石冰原 → 黄昏遗迹 → 熔岩峡谷 → 星穹浮岛
            </div>
          </div>
        </div>

        {/* 7 Illustrated 2.5D Floating Island Chapters */}
        {pack.chapters.map((chapter, chIndex) => {
          const biome = chapterToBiome(chapter.chapter_id);
          const rawNodes = chapter.node_ids
            .map((id) => nodeMap.get(id))
            .filter((n): n is FeynmanNode => Boolean(n));
          const chapterCleared = rawNodes.filter((n) => completedSet.has(n.node_id)).length;
          const coords = getPlatformCoords(rawNodes.length);

          return (
            <section key={chapter.chapter_id} className="island-chapter-card">
              <div className="island-header-bar">
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <span className="island-world-ribbon">
                    WORLD {chIndex + 1} · {biome.label}
                  </span>
                  <h2 className="island-chapter-title">{chapter.title}</h2>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span className="island-diff-chip">{biome.difficultyLabel}</span>
                  <span className="island-diff-chip">
                    {chapterCleared}/{rawNodes.length} 已通关
                  </span>
                </div>
              </div>

              {/* 16:9 Illustrated Floating Island Stage */}
              <div className="island-stage">
                <img
                  className="island-art-img"
                  src={`/app/assets/biomes/${biome.key}.jpg`}
                  alt={`${biome.label} 浮岛地图`}
                />
                <div className="island-vignette" />

                {/* Dotted stepping trail between platforms on the island */}
                {coords.length > 1 && (
                  <svg className="island-trail-svg" viewBox="0 0 100 100" preserveAspectRatio="none">
                    <polyline
                      points={coords.map((c) => `${c.x},${c.y}`).join(' ')}
                      fill="none"
                      stroke="#FFF8DC"
                      strokeWidth="0.9"
                      strokeDasharray="2 2"
                      strokeLinecap="round"
                      opacity="0.85"
                    />
                  </svg>
                )}

                {/* Interactive Platform Stepping Stones */}
                {rawNodes.map((node, idx) => {
                  const pos = coords[idx] || { x: 50, y: 50 };
                  const unlocked = isNodeUnlocked(node);
                  const cleared = completedSet.has(node.node_id);
                  const isCurrent = unlocked && !cleared && node.level === highestClearedLevel + 1;
                  const stars = Number(progress.node_stars?.[node.node_id] || 0);

                  return (
                    <div
                      key={node.node_id}
                      className="island-node-anchor"
                      style={{ left: `${pos.x}%`, top: `${pos.y}%` }}
                    >
                      {isCurrent && (
                        <img
                          className="mascot-float"
                          src="/app/assets/mascot.png"
                          alt="当前冒险点"
                        />
                      )}

                      <div className="island-node-stars">
                        {[1, 2, 3].map((s) => (
                          <StarGlyph key={s} size={12} filled={stars >= s} />
                        ))}
                      </div>

                      <button
                        type="button"
                        disabled={!unlocked}
                        className={`island-node-btn ${cleared ? 'island-node-btn--cleared' : ''} ${isCurrent ? 'island-node-btn--current' : ''} ${!unlocked ? 'island-node-btn--locked' : ''}`}
                        onClick={() => {
                          soundEngine.play('step');
                          setPreviewNode(node);
                        }}
                      >
                        {!unlocked ? (
                          <LockGlyph size={17} />
                        ) : (
                          <>
                            <span style={{ fontSize: 13.5, lineHeight: 1.1 }}>LV.{node.level}</span>
                            <span style={{ fontSize: 10, opacity: 0.85 }}>{node.node_id}</span>
                          </>
                        )}
                      </button>

                      <div className="island-node-label" title={node.title}>
                        {node.title}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          );
        })}
      </main>

      {/* Floating Bottom RPG Navigation Dock */}
      <nav className="bottom-dock" aria-label="快捷工具栏">
        <button
          type="button"
          className="dock-btn dock-btn--active"
          onClick={() => {
            soundEngine.play('click');
            window.scrollTo({ top: 0, behavior: 'smooth' });
          }}
        >
          🗺️ 浮岛地图
        </button>
        <button
          type="button"
          className="dock-btn"
          onClick={() => {
            soundEngine.play('open');
            setLibraryOpen(true);
          }}
        >
          📚 溯源图鉴 ({pack.sources.length})
        </button>
        <button
          type="button"
          className="dock-btn"
          onClick={() => {
            soundEngine.play('open');
            setBadgesOpen(true);
          }}
        >
          🏅 徽章 ({progress.unlocked_badges.length}/{pack.badges.length})
        </button>
        <button
          type="button"
          className="dock-btn"
          onClick={() => setMuted(soundEngine.toggleMute())}
        >
          {muted ? '🔇 静音' : '🔊 音效'}
        </button>
      </nav>

      {/* Node Brief Modal with "📖 去学习" + "▶ 开始挑战" */}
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
          <div className="parchment-modal" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
            <div className="parchment-pin parchment-pin--left" />
            <div className="parchment-pin parchment-pin--right" />

            <div className="modal-header">
              <div>
                <span className="gold-pill">
                  {chapterToBiome(previewNode.chapter_id).label} · LV.{previewNode.level} ({previewNode.node_id})
                </span>
                <h2 style={{ margin: '8px 0 0', fontSize: 20, fontWeight: 900, color: '#3B2818' }}>
                  {previewNode.title}
                </h2>
              </div>
              <button
                type="button"
                className="btn-cream"
                onClick={() => {
                  soundEngine.play('click');
                  setPreviewNode(null);
                }}
              >
                返回地图
              </button>
            </div>

            <div className="study-block">
              <div className="study-block-title">本关知识预览</div>
              <p className="study-block-text">{previewNode.definition}</p>
            </div>

            <div className="keyword-row" style={{ marginBottom: 14 }}>
              {previewNode.keywords.map((kw) => (
                <span key={kw} className="keyword-pill">
                  #{kw}
                </span>
              ))}
            </div>

            <div className="study-block" style={{ marginBottom: 16 }}>
              <div className="study-block-title">建议通关节奏（约 {previewNode.estimated_minutes} 分钟）</div>
              <ol className="study-list">
                <li><strong>先去学习</strong>：1 分钟速览核心定义、设计原则、避坑提示与权威原文</li>
                <li><strong>热身 + 3 轮费曼讲解</strong>：用自己的话教会 AI 策划萌新</li>
                <li><strong>四维雷达结算</strong>：赢取星级、连胜与 1 条精准漏洞诊断</li>
              </ol>
            </div>

            <div className="modal-footer-actions">
              <button
                type="button"
                className="btn-study"
                onClick={() => {
                  soundEngine.play('open');
                  const chosen = previewNode;
                  setPreviewNode(null);
                  setStudyNode(chosen);
                }}
              >
                📖 去学习（知识卡片 + 原文）
              </button>
              <button
                type="button"
                className="btn-gold-play"
                onClick={() => {
                  const chosen = previewNode;
                  setPreviewNode(null);
                  onStartNode(chosen);
                }}
              >
                ▶ 直接开始挑战
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Pre-Challenge Study Guide Modal ("去学习") */}
      <StudyGuideModal
        node={studyNode}
        sources={pack.sources}
        onClose={() => setStudyNode(null)}
        onStartChallenge={(n) => onStartNode(n)}
      />

      {/* Achievements Modal */}
      {badgesOpen && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          onClick={() => {
            soundEngine.play('click');
            setBadgesOpen(false);
          }}
        >
          <div className="parchment-modal" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
            <div className="parchment-pin parchment-pin--left" />
            <div className="parchment-pin parchment-pin--right" />
            <div className="modal-header">
              <h2 style={{ margin: 0, fontSize: 19, fontWeight: 900 }}>🏅 冒险徽章陈列柜</h2>
              <button type="button" className="btn-cream" onClick={() => setBadgesOpen(false)}>
                关闭
              </button>
            </div>
            {pack.badges.map((b) => {
              const unlocked = unlockedBadgesSet.has(b.badge_id);
              return (
                <div
                  key={b.badge_id}
                  className="study-block"
                  style={{ opacity: unlocked ? 1 : 0.65, background: unlocked ? '#DCFCE7' : 'rgba(255,255,255,0.65)' }}
                >
                  <strong style={{ fontSize: 14 }}>
                    {unlocked ? '★ ' : '☆ '}
                    {b.title} {unlocked ? '（已解锁）' : '（未解锁）'}
                  </strong>
                  <div style={{ fontSize: 12.5, color: '#5C4028', marginTop: 3 }}>{b.description}</div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Full Source Library Modal */}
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
