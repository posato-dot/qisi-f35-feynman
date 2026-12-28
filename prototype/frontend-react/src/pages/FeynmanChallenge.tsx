import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { FeynmanNode, KnowledgeSource } from '../types/feynman';
import { RadarChartSVG, type RubricReport } from '../components/RadarChartSVG';
import { StudyGuideModal } from '../components/StudyGuideModal';
import { BookGlyph, StarGlyph } from '../components/GameIcons';
import { chapterToBiome, soundEngine } from '../utils/soundEngine';

interface FeynmanChallengeProps {
  learnerId: string;
  packId: string;
  node: FeynmanNode;
  sources: KnowledgeSource[];
  onBackToMap: (completed: boolean) => void;
}

interface ChatMsg {
  role: 'assistant' | 'user';
  content: string;
  round: number;
}

const ROUND_LABELS = [
  { round: 1, title: 'R1 概念直觉' },
  { round: 2, title: 'R2 边界反例' },
  { round: 3, title: 'R3 通俗类比' },
];

export const FeynmanChallenge: React.FC<FeynmanChallengeProps> = ({
  learnerId,
  packId,
  node,
  sources,
  onBackToMap,
}) => {
  const biome = chapterToBiome(node.chapter_id);
  const [stage, setStage] = useState<'warmup' | 'chat' | 'report'>(
    node.warmup_questions.length > 0 ? 'warmup' : 'chat'
  );
  const [studyOpen, setStudyOpen] = useState(false);

  // Warmup state
  const [qIdx, setQIdx] = useState(0);
  const [selectedOpt, setSelectedOpt] = useState<number | null>(null);
  const [warmupCorrect, setWarmupCorrect] = useState(0);

  // 3-round chat state
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [currentRound, setCurrentRound] = useState<number>(1);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [inputText, setInputText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fallbackUsed, setFallbackUsed] = useState(false);

  // Report state
  const [report, setReport] = useState<RubricReport | null>(null);
  const [newBadges, setNewBadges] = useState<string[]>([]);

  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const relatedSources = useMemo(
    () => sources.filter((s) => node.source_ids.includes(s.id)),
    [sources, node.source_ids]
  );

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  useEffect(() => {
    if (stage !== 'chat' || sessionId) return;
    let cancelled = false;
    async function startSession() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch('/api/feynman/start', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            learner_id: learnerId,
            node_id: node.node_id,
            pack_id: packId,
          }),
        });
        if (!res.ok) throw new Error(`启动挑战失败 (${res.status})`);
        const data = await res.json();
        if (!cancelled) {
          setSessionId(data.session_id);
          setCurrentRound(data.current_round || 1);
          setMessages([{ role: 'assistant', content: data.opening_prompt, round: 1 }]);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : '无法连接后端 /api/feynman/start');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    startSession();
    return () => {
      cancelled = true;
    };
  }, [stage, sessionId, learnerId, node.node_id, packId]);

  const handleSelectWarmup = (optIdx: number) => {
    if (selectedOpt !== null) return;
    setSelectedOpt(optIdx);
    const q = node.warmup_questions[qIdx];
    if (optIdx === q.answer_index) {
      soundEngine.play('correct');
      setWarmupCorrect((c) => c + 1);
    } else {
      soundEngine.play('wrong');
    }
  };

  const handleNextWarmup = () => {
    soundEngine.play('click');
    if (qIdx + 1 < node.warmup_questions.length) {
      setQIdx((i) => i + 1);
      setSelectedOpt(null);
    } else {
      setStage('chat');
    }
  };

  const handleSendTurn = async () => {
    const trimmed = inputText.trim();
    if (!trimmed || !sessionId || loading) return;
    soundEngine.play('send');
    setLoading(true);
    setError(null);
    const roundAtSend = currentRound;
    setMessages((prev) => [...prev, { role: 'user', content: trimmed, round: roundAtSend }]);
    setInputText('');

    try {
      const res = await fetch('/api/feynman/turn', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId,
          user_message: trimmed,
        }),
      });
      if (!res.ok) throw new Error(`提交讲解失败 (${res.status})`);
      const data = await res.json();
      if (data.meta?.fallback_used) {
        setFallbackUsed(true);
      }
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: data.ai_reply, round: data.current_round },
      ]);
      setCurrentRound(data.current_round);

      if (data.status === 'completed' && data.report) {
        setReport(data.report);
        setNewBadges(data.newly_unlocked_badges || []);
        setStage('report');
        soundEngine.play('victory');
      } else {
        soundEngine.play('open');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : '发送失败，请检查后端连接');
    } finally {
      setLoading(false);
    }
  };

  const earnedStars = report
    ? report.total_score >= 85
      ? 3
      : report.total_score >= 70
      ? 2
      : report.total_score >= 60
      ? 1
      : 0
    : 0;

  return (
    <div>
      <header className="hud-bar">
        <div className="hud-inner">
          <div className="player-badge">
            <div className="player-avatar-frame">
              <img src="/app/assets/mascot.png" alt="小冒险家" />
            </div>
            <div>
              <h1 className="brand-title">
                {biome.label} · LV.{node.level} {node.title}
              </h1>
              <p className="brand-sub">{biome.difficultyLabel} · 节点 {node.node_id}</p>
            </div>
          </div>

          <div className="hud-pills">
            <button
              type="button"
              className="btn-study"
              style={{ padding: '6px 13px', fontSize: 12.5 }}
              onClick={() => {
                soundEngine.play('open');
                setStudyOpen(true);
              }}
            >
              📖 去学习
            </button>
            <button
              type="button"
              className="btn-cream"
              onClick={() => {
                soundEngine.play('click');
                onBackToMap(stage === 'report');
              }}
            >
              ← 返回浮岛地图
            </button>
          </div>
        </div>
      </header>

      <main className="world-shell" style={{ maxWidth: 820, paddingBottom: 48 }}>
        {/* STAGE 1: WARMUP */}
        {stage === 'warmup' && node.warmup_questions[qIdx] && (
          <section className="arena-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12, gap: 8, flexWrap: 'wrap' }}>
              <span className="gold-pill">
                热身快测 {qIdx + 1} / {node.warmup_questions.length}
              </span>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  type="button"
                  className="btn-cream"
                  onClick={() => {
                    soundEngine.play('open');
                    setStudyOpen(true);
                  }}
                >
                  📖 先看知识卡片
                </button>
                <button
                  type="button"
                  className="btn-cream"
                  onClick={() => {
                    soundEngine.play('click');
                    setStage('chat');
                  }}
                >
                  跳过热身 →
                </button>
              </div>
            </div>

            <h2 style={{ marginTop: 4, fontSize: 18, color: '#3B2818' }}>{node.warmup_questions[qIdx].prompt}</h2>

            <div>
              {node.warmup_questions[qIdx].options.map((opt, idx) => {
                const isSelected = selectedOpt === idx;
                const isAnswer = idx === node.warmup_questions[qIdx].answer_index;
                let cls = 'quiz-option';
                if (selectedOpt !== null) {
                  if (isAnswer) cls += ' quiz-option--correct';
                  else if (isSelected) cls += ' quiz-option--wrong';
                }
                return (
                  <button
                    key={idx}
                    type="button"
                    className={cls}
                    disabled={selectedOpt !== null}
                    onClick={() => handleSelectWarmup(idx)}
                  >
                    {String.fromCharCode(65 + idx)}. {opt}
                  </button>
                );
              })}
            </div>

            {selectedOpt !== null && (
              <div className="quote-box">
                <strong>
                  {selectedOpt === node.warmup_questions[qIdx].answer_index ? '✅ 回答正确！' : '💡 解析提示：'}
                </strong>{' '}
                {node.warmup_questions[qIdx].explanation}
              </div>
            )}

            {selectedOpt !== null && (
              <div style={{ textAlign: 'right', marginTop: 12 }}>
                <button type="button" className="btn-gold-play" onClick={handleNextWarmup}>
                  {qIdx + 1 < node.warmup_questions.length ? '下一题 →' : '进入 3 轮费曼讲解 ▶'}
                </button>
              </div>
            )}
          </section>
        )}

        {/* STAGE 2: 3-ROUND FEYNMAN CHAT */}
        {stage === 'chat' && (
          <section className="arena-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
              <div className="round-stepper">
                {ROUND_LABELS.map((r) => {
                  const isDone = currentRound > r.round;
                  const isActive = currentRound === r.round;
                  return (
                    <span
                      key={r.round}
                      className={`round-pill ${isDone ? 'round-pill--done' : isActive ? 'round-pill--active' : ''}`}
                    >
                      {isDone ? '✓ ' : ''}
                      {r.title}
                    </span>
                  );
                })}
              </div>
              {fallbackUsed && (
                <span className="priority-tag" title="当前未配置云端 API Key 或触发超时兜底，已切换本地规则引擎">
                  离线规则兜底模式
                </span>
              )}
            </div>

            {error && (
              <div className="quote-box" style={{ background: '#FEE2E2' }}>
                <strong>出错了：</strong> {error}
              </div>
            )}

            <div className="chat-feed">
              {messages.map((m, i) => (
                <div key={i} className={`bubble ${m.role === 'assistant' ? 'bubble--ai' : 'bubble--user'}`}>
                  <div className="bubble-role">
                    {m.role === 'assistant' ? (
                      <>
                        <img src="/app/assets/mascot.png" alt="" style={{ width: 20, height: 20 }} />
                        AI 策划萌新（FeynmanStudent）
                      </>
                    ) : (
                      '🧑‍🏫 你的讲解'
                    )}
                  </div>
                  {m.content}
                </div>
              ))}
              {loading && (
                <div className="bubble bubble--ai">
                  <div className="bubble-role">
                    <img src="/app/assets/mascot.png" alt="" style={{ width: 20, height: 20 }} />
                    AI 策划萌新
                  </div>
                  正在认真听你讲解并准备追问…
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            <textarea
              className="chat-textarea"
              placeholder={
                currentRound === 1
                  ? '第 1 轮：用你自己的话讲清核心概念与机制（Ctrl+Enter 发送）...'
                  : currentRound === 2
                  ? '第 2 轮：回应 AI 萌新的边界/反例追问，说明前提条件与副作用...'
                  : '第 3 轮：抛开专业黑话，举一个生活里的通俗类比收尾...'
              }
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                  e.preventDefault();
                  handleSendTurn();
                }
              }}
              disabled={loading || !sessionId}
            />

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10, gap: 10, flexWrap: 'wrap' }}>
              <span style={{ fontSize: 12, color: '#6B4E34', fontWeight: 700 }}>
                热身答对 {warmupCorrect}/{node.warmup_questions.length} · 完成第 3 轮后自动生成四维雷达报告
              </span>
              <button
                type="button"
                className="btn-gold-play"
                disabled={loading || !inputText.trim() || !sessionId}
                onClick={handleSendTurn}
              >
                {loading ? '评阅中…' : `发送第 ${currentRound} 轮讲解 ▶`}
              </button>
            </div>
          </section>
        )}

        {/* STAGE 3: 4-DIM RUBRIC REPORT */}
        {stage === 'report' && report && (
          <section className="arena-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10, marginBottom: 14 }}>
              <div>
                <span className="gold-pill">
                  {report.total_score >= 60 ? '🎉 浮岛平台通关！' : '📝 建议复盘后再战'}
                </span>
                <h2 style={{ margin: '8px 0 0', fontSize: 22, fontWeight: 900, color: '#3B2818' }}>
                  四维费曼诊断报告 · {report.total_score} / 100 分
                </h2>
              </div>
              <div className="island-node-stars" style={{ padding: '6px 14px' }}>
                {[1, 2, 3].map((s) => (
                  <StarGlyph key={s} size={22} filled={earnedStars >= s} />
                ))}
              </div>
            </div>

            {newBadges.length > 0 && (
              <div className="quote-box" style={{ background: '#DCFCE7' }}>
                <strong>🏅 解锁新冒险徽章：</strong> {newBadges.join('、')}
              </div>
            )}

            <div className="report-grid">
              <div>
                <RadarChartSVG report={report} />
              </div>

              <div>
                <div className="source-card" style={{ background: '#FFF1F2' }}>
                  <strong style={{ fontSize: 13 }}>🎯 最值得补强的 1 个核心漏洞</strong>
                  <p style={{ margin: '6px 0 0', fontSize: 14 }}>{report.top_flaw}</p>
                </div>

                <div className="quote-box">
                  <strong style={{ fontSize: 12 }}>💬 引用你的原话证据：</strong>
                  <div style={{ marginTop: 4 }}>「{report.evidence_quote}」</div>
                </div>

                <div className="source-card" style={{ background: '#F0FDF4' }}>
                  <strong style={{ fontSize: 13 }}>🚀 下一步可执行改进建议</strong>
                  <p style={{ margin: '6px 0 0', fontSize: 14 }}>{report.next_action}</p>
                </div>
              </div>
            </div>

            {relatedSources.length > 0 && (
              <div style={{ marginTop: 18 }}>
                <h3 style={{ fontSize: 15, display: 'flex', alignItems: 'center', gap: 6, color: '#3B2818' }}>
                  <BookGlyph size={16} /> 本关延伸学习原文
                </h3>
                {relatedSources.map((src) => (
                  <div key={src.id} className="source-card">
                    <div className="source-card-head">
                      <strong>
                        [{src.id}] {src.title}（{src.platform}）
                      </strong>
                      <a className="source-link" href={src.url} target="_blank" rel="noopener noreferrer">
                        打开原文 ↗
                      </a>
                    </div>
                    <p style={{ margin: 0, fontSize: 12.5, color: '#5C4028' }}>{src.summary}</p>
                  </div>
                ))}
              </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 18 }}>
              <button
                type="button"
                className="btn-gold-play"
                onClick={() => {
                  soundEngine.play('step');
                  onBackToMap(true);
                }}
              >
                收下星级 · 返回浮岛地图 ▶
              </button>
            </div>
          </section>
        )}
      </main>

      <StudyGuideModal
        node={studyOpen ? node : null}
        sources={sources}
        onClose={() => setStudyOpen(false)}
        onStartChallenge={() => setStudyOpen(false)}
      />
    </div>
  );
};
