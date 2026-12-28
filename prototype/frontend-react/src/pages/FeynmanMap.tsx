import React, { useMemo, useState } from 'react';
import type { FeynmanNode, PackResponse, ProgressResponse } from '../types/feynman';
import { BookGlyph, ChapterIcon, FlameGlyph, LockGlyph, StarGlyph } from '../components/GameIcons';
import { SourceLibraryModal } from '../components/SourceLibraryModal';

interface FeynmanMapProps {
  pack: PackResponse;
  progress: ProgressResponse;
  onStartNode: (node: FeynmanNode) => void;
}

const CHAPTER_ACCENTS: Record<string, string> = {
  CH1: '#D94E3B',
  CH2: '#2B4C7E',
  CH3: '#C98223',
  CH4: '#2F6F4E',
  CH5: '#6D3B5E',
  CH6: '#1F6E73',
  CH7: '#9B3D26',
};

export const FeynmanMap: React.FC<FeynmanMapProps> = ({ pack, progress, onStartNode }) => {
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [previewNode, setPreviewNode] = useState<FeynmanNode | null>(null);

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

  // Unlock rule: level 1 always unlocked; level k unlocked if level k-1 is completed OR k <= completed + 2 (flexible exploration)
  const highestClearedLevel = useMemo(() => {
    let maxLv = 0;
    for (const n of pack.nodes) {
      if (completedSet.has(n.node_id) && n.level > maxLv) maxLv = n.level;
    }
    return maxLv;
  }, [pack.nodes, completedSet]);

  const isNodeUnlocked = (node: FeynmanNode) => node.level <= highestClearedLevel + 2 || completedSet.has(node.node_id);

  return (
    <div>
      {/* Sticky Top HUD */}
      <header className="hud-bar">
        <div className="hud-inner">
          <div className="brand-block">
            <span className="brand-stamp">F35</span>
            <div>
              <h1 className="brand-title">{pack.title}</h1>
              <p className="brand-sub">费曼讲解闯关地图 · 7 大章节 · {pack.nodes.length} 关全栈知识图谱</p>
            </div>
          </div>

          <div className="hud-stats">
            <span className="stat-pill stat-pill--flame" title="连续打卡天数">
              <FlameGlyph size={15} />
              连胜 {progress.streak_days} 天
            </span>
            <span className="stat-pill stat-pill--stars" title="已获星级 / 总星级">
              <StarGlyph size={15} filled />
              {totalStars} / {pack.nodes.length * 3}
            </span>
            <span className="stat-pill" title="已通关数">
              已通关 {progress.completed_nodes.length}/{pack.nodes.length}
            </span>
            <button type="button" className="btn-ink" onClick={() => setLibraryOpen(true)}>
              <BookGlyph size={15} />
              知识溯源库 ({pack.sources.length})
            </button>
          </div>
        </div>
      </header>

      <main className="map-shell">
        {/* Achievements Shelf */}
        <section className="badge-shelf" aria-label="成就徽章墙">
          <span className="badge-shelf-label">成就徽章</span>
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

        {/* 7 Chapters Serpentine Map */}
        {pack.chapters.map((chapter, chIndex) => {
          const accent = CHAPTER_ACCENTS[chapter.chapter_id] || '#1F2937';
          const rawNodes = chapter.node_ids
            .map((id) => nodeMap.get(id))
            .filter((n): n is FeynmanNode => Boolean(n));
          // Alternate visual order on odd chapters for serpentine S-path rhythm
          const displayNodes = chIndex % 2 === 1 ? [...rawNodes].reverse() : rawNodes;
          const chapterCleared = rawNodes.filter((n) => completedSet.has(n.node_id)).length;

          return (
            <section key={chapter.chapter_id} className="chapter-section">
              <div className="chapter-banner" style={{ borderLeftColor: accent }}>
                <div className="chapter-banner-left">
                  <span className="chapter-icon-box" style={{ backgroundColor: accent }}>
                    <ChapterIcon chapterId={chapter.chapter_id} size={20} />
                  </span>
                  <div>
                    <h2 className="chapter-title">{chapter.title}</h2>
                    <div className="chapter-meta">
                      本章进度：{chapterCleared} / {rawNodes.length} 关 · 路径方向：{chIndex % 2 === 0 ? '从左到右 →' : '← 从右到左（S 形）'}
                    </div>
                  </div>
                </div>
                <span className="priority-tag">{chapter.priority}</span>
              </div>

              <div className="serpentine-grid">
                {displayNodes.map((node) => {
                  const unlocked = isNodeUnlocked(node);
                  const cleared = completedSet.has(node.node_id);
                  const isCurrent = unlocked && !cleared && node.level === highestClearedLevel + 1;
                  const stars = Number(progress.node_stars?.[node.node_id] || 0);

                  return (
                    <button
                      key={node.node_id}
                      type="button"
                      disabled={!unlocked}
                      className={`level-card ${cleared ? 'level-card--cleared' : ''} ${isCurrent ? 'level-card--current' : ''} ${!unlocked ? 'level-card--locked' : ''}`}
                      onClick={() => setPreviewNode(node)}
                    >
                      <div className="level-card-top">
                        <span className="level-badge">
                          {!unlocked && <LockGlyph size={12} />}
                          LV.{node.level} · {node.node_id}
                        </span>
                        <span className="level-stars" aria-label={`获得 ${stars} 颗星`}>
                          {[1, 2, 3].map((s) => (
                            <StarGlyph key={s} size={14} filled={stars >= s} />
                          ))}
                        </span>
                      </div>

                      <h3 className="level-title">{node.title}</h3>
                      <p className="level-def">{node.definition}</p>

                      <div className="keyword-row">
                        {node.keywords.slice(0, 3).map((kw) => (
                          <span key={kw} className="keyword-pill">
                            {kw}
                          </span>
                        ))}
                      </div>

                      <div className="level-footer">
                        <span>预计 {node.estimated_minutes} 分钟 · {node.warmup_questions.length} 道热身题</span>
                        <strong style={{ color: unlocked ? accent : 'var(--ink-faint)' }}>
                          {cleared ? '再次复盘 →' : unlocked ? '进入挑战 →' : '待解锁'}
                        </strong>
                      </div>
                    </button>
                  );
                })}
              </div>
            </section>
          );
        })}
      </main>

      {/* Node Brief Modal before entering 3-round Challenge */}
      {previewNode && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={() => setPreviewNode(null)}>
          <div className="modal-panel" style={{ maxWidth: 620 }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div>
                <span className="level-badge">
                  LV.{previewNode.level} · {previewNode.node_id} · {previewNode.priority}
                </span>
                <h2 style={{ margin: '8px 0 0', fontSize: 20 }}>{previewNode.title}</h2>
              </div>
              <button type="button" className="btn-paper" onClick={() => setPreviewNode(null)}>
                返回地图
              </button>
            </div>

            <p style={{ fontSize: 14, marginTop: 0 }}>
              <strong>核心概念锚点：</strong>
              {previewNode.definition}
            </p>

            <div className="source-card" style={{ marginBottom: 14 }}>
              <strong style={{ fontSize: 13 }}>挑战流程（约 {previewNode.estimated_minutes} 分钟）：</strong>
              <ol style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 13, color: 'var(--ink-soft)' }}>
                <li>热身快测：{previewNode.warmup_questions.length} 道选择题激活前置直觉</li>
                <li>3 轮费曼讲解：向 AI 新手策划同学讲清定义、边界反例与通俗类比</li>
                <li>四维 Rubric 诊断报告：精准定位 1 个核心漏洞并引用你的原话</li>
              </ol>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
              <button
                type="button"
                className="btn-paper"
                onClick={() => {
                  setPreviewNode(null);
                  setLibraryOpen(true);
                }}
              >
                <BookGlyph size={14} />
                查看关联溯源 ({previewNode.source_ids.join(', ')})
              </button>
              <button
                type="button"
                className="btn-ink"
                onClick={() => {
                  const chosen = previewNode;
                  setPreviewNode(null);
                  onStartNode(chosen);
                }}
              >
                开始本关费曼挑战 →
              </button>
            </div>
          </div>
        </div>
      )}

      <SourceLibraryModal open={libraryOpen} sources={pack.sources} onClose={() => setLibraryOpen(false)} />
    </div>
  );
};
