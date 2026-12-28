export interface WarmupQuestion {
  q_id: string;
  prompt: string;
  options: string[];
  answer_index: number;
  explanation: string;
}

export interface FeynmanNode {
  node_id: string;
  level: number;
  chapter_id: string;
  title: string;
  knowledge_ids: string[];
  priority: 'P0' | 'P1' | 'P2' | string;
  estimated_minutes: number;
  definition: string;
  principles: string[];
  pitfalls: string;
  probes: string[];
  warmup_questions: WarmupQuestion[];
  source_ids: string[];
  keywords: string[];
}

export interface FeynmanChapter {
  chapter_id: string;
  title: string;
  priority: string;
  node_ids: string[];
}

export interface FeynmanBadge {
  badge_id: string;
  title: string;
  description: string;
  condition: Record<string, unknown>;
  icon_name: string;
}

export interface KnowledgeSource {
  id: string;
  platform: string;
  title: string;
  modules: string[];
  url: string;
  summary: string;
}

export interface PackResponse {
  pack_id: string;
  title: string;
  version: string;
  chapters: FeynmanChapter[];
  nodes: FeynmanNode[];
  badges: FeynmanBadge[];
  sources: KnowledgeSource[];
}

export interface ProgressResponse {
  learner_id: string;
  completed_nodes: string[];
  node_stars: Record<string, number>;
  streak_days: number;
  last_checkin_date: string | null;
  daily_quota: number;
  daily_completed_count: number;
  unlocked_badges: string[];
}
