import React from 'react';
import type { FeynmanNode, KnowledgeSource } from '../types/feynman';
import { chapterToBiome, soundEngine } from '../utils/soundEngine';

interface StudyGuideModalProps {
  node: FeynmanNode | null;
  sources: KnowledgeSource[];
  onClose: () => void;
  onStartChallenge: (node: FeynmanNode) => void;
}

/**
 * Dedicated pre-challenge "去学习" study sheet so learners can read the core definition,
 * design principles, common pitfalls, and verified external references before answering.
 */
export const StudyGuideModal: React.FC<StudyGuideModalProps> = ({
  node,
  sources,
  onClose,
  onStartChallenge,
}) => {
  if (!node) return null;
  const biome = chapterToBiome(node.chapter_id);
  const relatedSources = sources.filter((s) => node.source_ids.includes(s.id));

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={`学习卡片：${node.title}`}
      onClick={() => {
        soundEngine.play('click');
        onClose();
      }}
    >
      <div className="parchment-modal" onClick={(e) => e.stopPropagation()}>
        <div className="parchment-pin parchment-pin--left" />
        <div className="parchment-pin parchment-pin--right" />

        <div className="modal-header">
          <div>
            <span className="gold-pill">
              📖 课前学习手账 · {biome.label} LV.{node.level}
            </span>
            <h2 style={{ margin: '8px 0 0', fontSize: 21, fontWeight: 900, color: '#3B2818' }}>
              {node.title}
            </h2>
          </div>
          <button
            type="button"
            className="btn-cream"
            onClick={() => {
              soundEngine.play('click');
              onClose();
            }}
          >
            先逛地图
          </button>
        </div>

        {/* Section 1: Core Definition */}
        <div className="study-block">
          <div className="study-block-title">1. 核心概念定义</div>
          <p className="study-block-text">{node.definition}</p>
        </div>

        {/* Section 2: Key Principles */}
        {node.principles && node.principles.length > 0 && (
          <div className="study-block">
            <div className="study-block-title">2. 必掌握的设计原则</div>
            <ul className="study-list">
              {node.principles.map((p, idx) => (
                <li key={idx}>{p}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Section 3: Common Pitfalls */}
        <div className="study-block study-block--warn">
          <div className="study-block-title">3. 高频误区与避坑提示（AI 追问常考）</div>
          <p className="study-block-text">{node.pitfalls}</p>
        </div>

        {/* Section 4: Keywords */}
        <div className="keyword-row" style={{ marginBottom: 14 }}>
          {node.keywords.map((kw) => (
            <span key={kw} className="keyword-pill">
              #{kw}
            </span>
          ))}
        </div>

        {/* Section 5: Verified External Reading */}
        {relatedSources.length > 0 && (
          <div className="study-block">
            <div className="study-block-title">4. 延伸精读（已验证权威原文）</div>
            {relatedSources.map((src) => (
              <div key={src.id} className="study-source-row">
                <div>
                  <strong style={{ fontSize: 13.5, color: '#3B2818' }}>
                    [{src.id}] {src.title}
                  </strong>
                  <span style={{ fontSize: 12, color: '#785A3C', marginLeft: 6 }}>
                    · {src.platform}
                  </span>
                  <div style={{ fontSize: 12, color: '#5C4028', marginTop: 2 }}>{src.summary}</div>
                </div>
                <a
                  className="btn-cream"
                  style={{ textDecoration: 'none', whiteSpace: 'nowrap', fontSize: 12 }}
                  href={src.url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  阅读原文 ↗
                </a>
              </div>
            ))}
          </div>
        )}

        <div className="modal-footer-actions">
          <button
            type="button"
            className="btn-cream"
            onClick={() => {
              soundEngine.play('click');
              onClose();
            }}
          >
            稍后再挑战
          </button>
          <button
            type="button"
            className="btn-gold-play"
            onClick={() => {
              soundEngine.play('step');
              const chosen = node;
              onClose();
              onStartChallenge(chosen);
            }}
          >
            学完了 · 踏上平台挑战 ▶
          </button>
        </div>
      </div>
    </div>
  );
};
