import React, { useEffect, useState } from 'react';
import type { FeynmanNode, PackResponse, ProgressResponse } from './types/feynman';
import { FeynmanMap } from './pages/FeynmanMap';
import './styles/indie-notebook.css';

const DEFAULT_LEARNER_ID = 'learner_demo';

export const App: React.FC = () => {
  const [pack, setPack] = useState<PackResponse | null>(null);
  const [progress, setProgress] = useState<ProgressResponse | null>(null);
  const [activeNode, setActiveNode] = useState<FeynmanNode | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function loadInitial() {
      try {
        const [packRes, progRes] = await Promise.all([
          fetch('/api/feynman/packs?pack_id=game_design_v1'),
          fetch(`/api/feynman/progress/${DEFAULT_LEARNER_ID}`),
        ]);
        if (!packRes.ok) throw new Error(`加载知识包失败 (${packRes.status})`);
        if (!progRes.ok) throw new Error(`加载学习进度失败 (${progRes.status})`);
        const [packJson, progJson] = await Promise.all([packRes.json(), progRes.json()]);
        if (!cancelled) {
          setPack(packJson);
          setProgress(progJson);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : '无法连接后端 API，请确认 uvicorn 已启动在 8000 端口。');
        }
      }
    }
    loadInitial();
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) {
    return (
      <div className="map-shell">
        <div className="source-card" style={{ maxWidth: 560, margin: '48px auto' }}>
          <h2 style={{ marginTop: 0 }}>无法加载启思 F35 知识包</h2>
          <p style={{ color: 'var(--ink-soft)' }}>{error}</p>
        </div>
      </div>
    );
  }

  if (!pack || !progress) {
    return (
      <div className="map-shell" style={{ textAlign: 'center', paddingTop: 64 }}>
        <strong>正在加载游戏策划 18 关知识地图...</strong>
      </div>
    );
  }

  if (activeNode) {
    // D4 will replace this view with FeynmanChallenge.tsx (warmup + 3-round chat + SVG 4-dim radar report)
    return (
      <div className="map-shell">
        <div className="source-card" style={{ maxWidth: 680, margin: '32px auto' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="level-badge">
              LV.{activeNode.level} · {activeNode.node_id}
            </span>
            <button type="button" className="btn-paper" onClick={() => setActiveNode(null)}>
              ← 返回闯关地图
            </button>
          </div>
          <h2 style={{ marginBottom: 8 }}>{activeNode.title}</h2>
          <p style={{ color: 'var(--ink-soft)' }}>
            后端 3 轮费曼状态机接口（<code>POST /api/feynman/start</code> &amp; <code>/turn</code>）已就绪，D4 将在此接入完整的「热身快测 → 3 轮对话 → 四维 SVG 雷达报告」交互页。
          </p>
        </div>
      </div>
    );
  }

  return <FeynmanMap pack={pack} progress={progress} onStartNode={setActiveNode} />;
};

export default App;
