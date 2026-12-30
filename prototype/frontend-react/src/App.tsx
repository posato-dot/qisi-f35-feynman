import React, { useCallback, useEffect, useState } from 'react';
import type { FeynmanNode, PackResponse, ProgressResponse } from './types/feynman';
import { FeynmanMap } from './pages/FeynmanMap';
import { FeynmanChallenge } from './pages/FeynmanChallenge';
import { BiomeTransition } from './components/BiomeTransition';
import './styles/adventure-world.css';

const DEFAULT_LEARNER_ID = 'learner_demo';

export const App: React.FC = () => {
  const [pack, setPack] = useState<PackResponse | null>(null);
  const [progress, setProgress] = useState<ProgressResponse | null>(null);
  const [transitionNode, setTransitionNode] = useState<FeynmanNode | null>(null);
  const [activeNode, setActiveNode] = useState<FeynmanNode | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [packRes, progRes] = await Promise.all([
        fetch('/api/feynman/packs?pack_id=game_design_v1'),
        fetch(`/api/feynman/progress/${DEFAULT_LEARNER_ID}`),
      ]);
      if (!packRes.ok) throw new Error(`加载知识包失败 (${packRes.status})`);
      if (!progRes.ok) throw new Error(`加载学习进度失败 (${progRes.status})`);
      const [packJson, progJson] = await Promise.all([packRes.json(), progRes.json()]);
      setPack(packJson);
      setProgress(progJson);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : '无法连接后端 API，请确认 uvicorn 已启动在 8000 端口。');
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleStartNode = useCallback((node: FeynmanNode) => {
    setTransitionNode(node);
  }, []);

  const handleTransitionDone = useCallback(() => {
    setActiveNode((prev) => transitionNode || prev);
    setTransitionNode(null);
  }, [transitionNode]);

  const handleBackToMap = useCallback(
    (completed: boolean) => {
      setActiveNode(null);
      if (completed) {
        loadData();
      }
    },
    [loadData]
  );

  if (error) {
    return (
      <div className="world-shell">
        <div className="arena-card" style={{ maxWidth: 560, margin: '48px auto' }}>
          <h2 style={{ marginTop: 0 }}>无法连接启思 F35 后端</h2>
          <p style={{ color: 'var(--ink-soft)' }}>{error}</p>
        </div>
      </div>
    );
  }

  if (!pack || !progress) {
    return (
      <div className="world-shell" style={{ textAlign: 'center', paddingTop: 72 }}>
        <strong>正在展开游戏策划冒险地图...</strong>
      </div>
    );
  }

  return (
    <>
      {activeNode ? (
        <FeynmanChallenge
          learnerId={DEFAULT_LEARNER_ID}
          packId={pack.pack_id}
          node={activeNode}
          sources={pack.sources}
          onBackToMap={handleBackToMap}
        />
      ) : (
        <FeynmanMap pack={pack} progress={progress} onStartNode={handleStartNode} />
      )}

      <BiomeTransition node={transitionNode} onComplete={handleTransitionDone} />
    </>
  );
};

export default App;
