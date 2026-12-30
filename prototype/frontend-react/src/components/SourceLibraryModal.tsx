import React, { useMemo, useState } from 'react';
import type { KnowledgeSource } from '../types/feynman';
import { BookGlyph } from './GameIcons';

interface SourceLibraryModalProps {
  open: boolean;
  sources: KnowledgeSource[];
  initialModule?: string;
  onClose: () => void;
}

const MODULE_FILTERS = ['ALL', 'M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'AI'];

export const SourceLibraryModal: React.FC<SourceLibraryModalProps> = ({
  open,
  sources,
  initialModule = 'ALL',
  onClose,
}) => {
  const [activeModule, setActiveModule] = useState<string>(initialModule);
  const [keyword, setKeyword] = useState<string>('');

  const filtered = useMemo(() => {
    const q = keyword.trim().toLowerCase();
    return sources.filter((src) => {
      const moduleMatch = activeModule === 'ALL' || src.modules.includes(activeModule);
      if (!moduleMatch) return false;
      if (!q) return true;
      return (
        src.title.toLowerCase().includes(q) ||
        src.platform.toLowerCase().includes(q) ||
        src.summary.toLowerCase().includes(q) ||
        src.id.toLowerCase().includes(q)
      );
    });
  }, [sources, activeModule, keyword]);

  if (!open) return null;

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="知识溯源图鉴" onClick={onClose}>
      <div className="parchment-modal" style={{ maxWidth: 740 }} onClick={(e) => e.stopPropagation()}>
        <div className="parchment-pin parchment-pin--left" />
        <div className="parchment-pin parchment-pin--right" />

        <div className="modal-header">
          <div>
            <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8, fontSize: 19, color: '#3B2818' }}>
              <BookGlyph size={20} />
              知识溯源图鉴（已实测可用权威外链）
            </h2>
            <p style={{ margin: '4px 0 0', fontSize: 12.5, color: '#6B4E34' }}>
              所有 18 关知识点均绑定行业权威来源（SRC-01 ~ SRC-07），支持按模块筛选与关键词检索。
            </p>
          </div>
          <button type="button" className="btn-cream" onClick={onClose}>
            关闭
          </button>
        </div>

        <input
          type="search"
          className="search-input"
          placeholder="搜索文章标题、来源平台或核心概念（例如：MDA、经济系统、巴图模型）..."
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
        />

        <div className="filter-row" role="tablist" aria-label="按模块筛选">
          {MODULE_FILTERS.map((mod) => (
            <button
              key={mod}
              type="button"
              className={`filter-btn ${activeModule === mod ? 'filter-btn--active' : ''}`}
              onClick={() => setActiveModule(mod)}
            >
              {mod === 'ALL' ? `全部 (${sources.length})` : mod}
            </button>
          ))}
        </div>

        {filtered.length === 0 ? (
          <p style={{ textAlign: 'center', color: '#6B4E34', padding: '24px 0' }}>
            当前筛选条件下暂无匹配的参考资料。
          </p>
        ) : (
          filtered.map((src) => (
            <article key={src.id} className="source-card">
              <div className="source-card-head">
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <span className="level-badge">{src.id}</span>
                  <strong style={{ fontSize: 15 }}>{src.title}</strong>
                  <span className="priority-tag">{src.platform}</span>
                </div>
                <a className="source-link" href={src.url} target="_blank" rel="noopener noreferrer">
                  打开原文 ↗
                </a>
              </div>
              <p style={{ margin: '6px 0 8px', fontSize: 13, color: '#5C4028' }}>{src.summary}</p>
              <div className="keyword-row">
                {src.modules.map((m) => (
                  <span key={m} className="keyword-pill">
                    模块 {m}
                  </span>
                ))}
              </div>
            </article>
          ))
        )}
      </div>
    </div>
  );
};
