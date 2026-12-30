# 启思 · F35 费曼讲解挑战（游戏策划全栈与 AI 协同）

本项目为「启思」学习系统扩展模块 **F35 费曼讲解挑战**，面向游戏策划初学者，以 **内容 Pack 与引擎解耦** 的架构实现「课前导学 → 热身快测 → 3 轮 AI 新人费曼追问 → 四维 Rubric 诊断雷达图 → 权威资料溯源」的完整主动输出学习闭环。

## 核心特性

- **内容与引擎解耦（JSON Schema 强校验）**：内置 `game_design_v1` 课程 Pack（7 大难度递进生态章节、18 个核心关卡、6 枚成就徽章、7 条行业权威溯源文献），可通过 `pack.schema.json` 无缝扩展其他学科。
- **3 轮 ZPD 递进追问状态机**：AI 扮演刚入行的游戏策划新人（`FeynmanStudent`），依次进行「R1 补前提 → R2 问边界与反例 → R3 通俗类比检验」，强制暴露「看懂了但讲不清」的认知盲区。
- **服务端四维分级 Rubric 诊断**：覆盖 `accuracy`（概念与因果）、`causality_and_boundary`（前提与边界）、`player_grounding`（玩家体验落地）、`clarity`（通俗与类比）四个维度（每项 0–25 分），输出核心漏洞（`top_flaw`）、学习者原话证据引用（`evidence_quote`）与可执行改进建议（`next_action`）。
- **容灾与离线兜底**：统一模型网关（`llm_gateway.py`）支持 OpenAI 兼容接口、自动重试（含推理模型 HTTP 200 空内容重试）、Token/延迟记账与本地规则兜底，显式标记 `fallback_used`。
- **2.5D 浮岛冒险前端与复古音效**：基于 React 18 + TypeScript + Vite 构建，包含 7 座手绘 2.5D 生态浮岛地图（晨光草原 → 密语森林 → 迷雾沼泽 → 晶石冰原 → 黄昏遗迹 → 熔岩峡谷 → 星穹浮岛）、课前「去学习」导学卡片、7 种地貌进关转场动画、纯 SVG 四维雷达图与零依赖 Web Audio 复古卡通音效引擎。

## 目录结构

```text
qisi-f35-feynman/
├── docs/final/
│   ├── F35_选题卡.md                  # D1 选题卡与改动边界
│   └── F35_设计与实现.md              # 系统架构、状态机与工程设计文档
├── prototype/
│   ├── backend/
│   │   ├── main.py                    # FastAPI 入口（保留基线路由 + 6 个 /api/feynman/* 路由）
│   │   ├── llm_gateway.py             # 统一 OpenAI 兼容网关（重试、记账、降级）
│   │   ├── feynman_agent.py           # 3 轮状态机、四维 Rubric 校验、规则兜底、连胜与徽章
│   │   ├── storage.py                 # 独立 SQLite 表（feynman_sessions / feynman_progress）
│   │   ├── final_F35.py               # 自动化对照评测与消融实验脚本
│   │   ├── .env.example               # 云端 LLM 凭据模板（真实 .env 已 gitignore）
│   │   ├── data/
│   │   │   ├── packs/                 # pack.schema.json + game_design_pack.json
│   │   │   └── eval/                  # f35_eval_dataset.json (30 题: dev=6, test=24)
│   │   ├── scripts/                   # validate_pack.py / blind_review_eval.py / generate_d5_charts.py
│   │   ├── tests/                     # test_feynman.py + test_eval_harness.py (10 项单测)
│   │   └── final_results/F35/         # 基线、D5 正式评测数据、SVG 图表与回归日志
│   ├── frontend-react/                # React 18 + TS + Vite 源码（build 输出至 ../frontend）
│   └── frontend/                      # 编译后的生产静态资源（由后端 /app/ 托管）
└── scripts/
    └── test_offline_queue.mjs         # 基线离线队列回归测试（5/5）
```

## 快速启动

### 1. 配置云端模型（可选；不配置时自动走本地规则兜底）

```bash
cp prototype/backend/.env.example prototype/backend/.env
# 编辑 prototype/backend/.env 填入 LLM_BASE_URL、LLM_API_KEY、LLM_MODEL
```

### 2. 启动后端服务

```bash
python -m uvicorn prototype.backend.main:app --reload --port 8000
```

- 健康检查：`http://127.0.0.1:8000/api/health`
- API 文档：`http://127.0.0.1:8000/docs`
- 编译后前端入口：`http://127.0.0.1:8000/app/`

### 3. 启动前端开发预览或编译生产包

```bash
cd prototype/frontend-react
npm install
npm run dev      # 开发预览（自动代理 /api 至 8000 端口）
npm run build    # 编译至 prototype/frontend/，供 FastAPI /app/ 直接托管
```

## 回归测试与实验复现

```bash
# 1. 后端单元测试（10 项，严格零 ResourceWarning 模式）
python -W error::ResourceWarning -m unittest discover -s prototype/backend/tests -v

# 2. Pack JSON Schema 与 30 题评测集校验
python prototype/backend/scripts/validate_pack.py

# 3. 基线离线队列回归测试（5/5）
node scripts/test_offline_queue.mjs

# 4. 云端 API 连通性检查
python prototype/backend/final_F35.py --check-api

# 5. 正式对照与消融实验（test 切分 24 题 × 4 模式 × 3 种子 + 5 次延迟测速）
python prototype/backend/final_F35.py --mode all --split test --seeds 42,137,2026 --latency-runs 5 --workers 6

# 6. 导出 3 张 SVG 图表与报告汇总表
python prototype/backend/scripts/generate_d5_charts.py
```

## 核心实验结果（test 切分，24 题 × 3 种子，模型 `deepseek-v4-flash`）

| 实验组别 | 核心漏洞检出率 | 四维评分 MAE | 相关系数 r | P50 / P95 耗时 (s) | 平均 Token | 降级率 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline（单轮通用点评） | 30.6% | 21.72 | 0.146 | 117.42 / 120.34 | 379.8 | 54.2% |
| **F35 完整方案（3 轮 + Rubric）** | **61.1%** | 28.88 | **0.893** | 35.60 / 435.54 | 2872.3 | 8.3% |
| 消融 1：去掉 3 轮递进追问 | 65.3% | 18.83 | 0.925 | 11.92 / 13.87 | 1227.8 | 0.0% |
| 消融 2：去掉四维分级 Rubric | 16.7% | 17.14 | 0.208 | 37.45 / 45.46 | 3094.9 | 19.4% |

## 开源参考与许可说明

- 教学交互与评测设计参考：`14c4/feynman`、`koukekoukej-glitch/feynman-tutor`、`GiovanniGatti/socratic-bench`、`sanidhyy/duolingo-clone`（MIT）、`NirajDN/Duolingo-Clone`。
- 前端音频规范参考：Kenney Audio Packs（CC0 1.0）、OpenGameArt（CC0 1.0）。
