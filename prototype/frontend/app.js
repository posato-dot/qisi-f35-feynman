(() => {
  const state = {
    learnerId: "u_demo_f31",
    filter: "all",
    soundEnabled: true,
    wrongsData: null,
    run: null,
    activeStageIndex: 0,
    itemCursor: 0,
    streak: 0,
    lockedInput: false,
    pendingNextAction: null,
  };

  let audioCtx = null;
  function playTone(type, streak = 1) {
    if (!state.soundEnabled) return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!audioCtx) audioCtx = new Ctx();
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      const now = audioCtx.currentTime;
      if (type === "correct") {
        const baseFreq = 440 + Math.min(streak, 3) * 110;
        osc.type = "triangle";
        osc.frequency.setValueAtTime(baseFreq, now);
        osc.frequency.exponentialRampToValueAtTime(baseFreq * 1.25, now + 0.14);
        gain.gain.setValueAtTime(0.12, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
        osc.start(now);
        osc.stop(now + 0.18);
      } else if (type === "clear") {
        osc.type = "sine";
        osc.frequency.setValueAtTime(523.25, now);
        osc.frequency.setValueAtTime(659.25, now + 0.09);
        osc.frequency.setValueAtTime(783.99, now + 0.18);
        gain.gain.setValueAtTime(0.15, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.36);
        osc.start(now);
        osc.stop(now + 0.36);
      } else {
        osc.type = "sine";
        osc.frequency.setValueAtTime(240, now);
        osc.frequency.exponentialRampToValueAtTime(185, now + 0.18);
        gain.gain.setValueAtTime(0.09, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.2);
        osc.start(now);
        osc.stop(now + 0.2);
      }
    } catch (_) {
      // Ignore audio errors when autoplay policy blocks before gesture
    }
  }

  const $ = (id) => document.getElementById(id);

  function showView(name) {
    $("wrongBookView").classList.toggle("hidden", name !== "book");
    $("rushView").classList.toggle("hidden", name !== "rush");
    $("summaryView").classList.toggle("hidden", name !== "summary");
  }

  async function apiFetch(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    if (!res.ok) {
      const errText = await res.text();
      throw new Error(`HTTP ${res.status}: ${errText}`);
    }
    return res.json();
  }

  function categoryBadge(cat) {
    if (cat === "trap") return '<span class="pill pill-danger">陷阱题</span>';
    if (cat === "boundary") return '<span class="pill pill-warn">边界题</span>';
    return '<span class="pill pill-blue">常规题</span>';
  }

  async function loadWrongBook() {
    state.learnerId = $("learnerInput").value.trim() || "u_demo_f31";
    const data = await apiFetch(
      `/api/wrong/${encodeURIComponent(state.learnerId)}?status=all&auto_seed=true&seed_limit=12`
    );
    state.wrongsData = data;
    renderWrongBook();
  }

  function renderWrongBook() {
    const data = state.wrongsData;
    if (!data) return;
    $("kpiUnmastered").textContent = String(data.unmastered_count);
    $("kpiMastered").textContent = String(data.mastered_count);
    $("kpiTotal").textContent = String(data.total);
    const pct = data.total > 0 ? Math.round((data.mastered_count / data.total) * 100) : 0;
    $("kpiProgressPct").textContent = `${pct}%`;
    $("masteryProgressBar").style.width = `${pct}%`;

    const startBtn = $("startRushBtn");
    if (data.unmastered_count === 0) {
      startBtn.disabled = true;
      startBtn.textContent = "✅ 全部错题已掌握（可点右上角重置演示）";
    } else {
      startBtn.disabled = false;
      startBtn.textContent = `⚡ 开始闯关（${data.unmastered_count} 道未掌握）`;
    }

    const items = data.items.filter((it) => {
      if (state.filter === "all") return true;
      return it.status === state.filter;
    });
    $("listCountHint").textContent = `共展示 ${items.length} 道（按高危风险分降序）`;

    const container = $("wrongList");
    if (items.length === 0) {
      container.innerHTML = `<div class="wrong-card"><p class="muted-text">当前筛选条件下暂无错题。</p></div>`;
      return;
    }

    container.innerHTML = items
      .map(
        (it) => `
      <article class="wrong-card ${it.status === "mastered" ? "mastered" : ""}">
        <div class="wrong-card-head">
          <div>
            <span class="pill pill-blue">${it.item_id}</span>
            <span class="pill">${it.topic}</span>
            ${categoryBadge(it.category)}
          </div>
          ${
            it.status === "mastered"
              ? '<span class="pill pill-ok">✅ 已掌握</span>'
              : `<span class="pill pill-danger">风险分 ${Number(it.risk_score).toFixed(1)}</span>`
          }
        </div>
        <p class="wrong-stem">${it.stem}</p>
        <div class="wrong-foot">
          <span>累计错 ${it.wrong_count} 次 · 距上次 ${it.days_since_wrong} 天</span>
          <span>难度 ★${it.difficulty}</span>
        </div>
      </article>`
      )
      .join("");
  }

  async function startQuizRush() {
    state.learnerId = $("learnerInput").value.trim() || "u_demo_f31";
    const run = await apiFetch(
      `/api/game/from-wrongs/${encodeURIComponent(state.learnerId)}?stage_size=3&streak_target=3&sort_by_risk=true`
    );
    if (run.all_mastered || !run.stages.length) {
      await loadWrongBook();
      return;
    }
    state.run = run;
    state.activeStageIndex = 0;
    state.itemCursor = 0;
    state.streak = 0;
    state.lockedInput = false;
    state.pendingNextAction = null;
    showView("rush");
    renderRushStage();
  }

  function renderStageRail() {
    const run = state.run;
    $("stageRail").innerHTML = run.stages
      .map((st) => {
        const idx = st.stage_index;
        const isCleared = run.cleared_stages.includes(idx);
        const isUnlocked = run.unlocked_stages.includes(idx);
        const isActive = idx === state.activeStageIndex;
        const cls = [
          "stage-chip",
          isCleared ? "cleared" : "",
          isActive ? "active" : "",
          !isUnlocked ? "locked" : "",
        ]
          .filter(Boolean)
          .join(" ");
        const icon = isCleared ? "✅" : isUnlocked ? "⚡" : "🔒";
        return `<button class="${cls}" data-stage="${idx}" ${!isUnlocked ? "disabled" : ""} type="button">${icon} 第${
          idx + 1
        }关${st.mini_stage ? "·迷你" : ""}</button>`;
      })
      .join("");

    $("stageRail")
      .querySelectorAll(".stage-chip")
      .forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.dataset.stage);
          if (!state.run.unlocked_stages.includes(idx)) return;
          state.activeStageIndex = idx;
          state.itemCursor = 0;
          state.streak = 0;
          state.lockedInput = false;
          renderRushStage();
        });
      });
  }

  function renderStreak(unlockTarget) {
    const dots = [];
    for (let i = 0; i < unlockTarget; i++) {
      dots.push(`<span class="streak-dot ${i < state.streak ? "lit" : ""}"></span>`);
    }
    $("streakDots").innerHTML = dots.join("");
    $("streakText").textContent = `${state.streak} / ${unlockTarget}`;
  }

  function renderRushStage() {
    const run = state.run;
    const stage = run.stages[state.activeStageIndex];
    const item = stage.items[state.itemCursor % stage.items.length];

    renderStageRail();
    renderStreak(stage.unlock_streak);

    $("rushStageTitle").textContent = stage.title;
    $("rushStageSubtitle").textContent = `${stage.subtitle}（本关平均风险分 ${stage.avg_risk_score}）`;
    $("qItemBadge").textContent = item.item_id;
    $("qTopicBadge").textContent = item.topic;
    $("qRiskBadge").textContent = `风险分 ${Number(item.risk_score).toFixed(1)}`;
    $("qProgressBadge").textContent = `本关第 ${(state.itemCursor % stage.items.length) + 1} / ${stage.items.length} 题`;
    $("qStem").textContent = item.stem;

    $("feedbackBox").classList.add("hidden");
    $("feedbackBox").classList.remove("ok", "err");
    state.lockedInput = false;

    const optsEl = $("qOptions");
    optsEl.innerHTML = item.options
      .map((optText) => {
        const letter = optText.trim().charAt(0).toUpperCase();
        return `<button class="option-btn" data-ans="${letter}" type="button">${optText}</button>`;
      })
      .join("");

    optsEl.querySelectorAll(".option-btn").forEach((btn) => {
      btn.addEventListener("click", () => handleSelectOption(btn, item));
    });
  }

  async function handleSelectOption(btn, item) {
    if (state.lockedInput) return;
    state.lockedInput = true;
    const selected = btn.dataset.ans;
    const clientId = `rush_${state.run.run_id}_${state.activeStageIndex}_${item.item_id}_${Date.now()}_${Math.random()
      .toString(36)
      .slice(2, 7)}`;

    const res = await apiFetch("/api/game/rush/answer", {
      method: "POST",
      body: JSON.stringify({
        client_id: clientId,
        run_id: state.run.run_id,
        stage_index: state.activeStageIndex,
        item_id: item.item_id,
        selected_answer: selected,
      }),
    });

    state.run.unlocked_stages = res.unlocked_stages;
    state.run.cleared_stages = res.cleared_stages;
    state.streak = res.stage_cleared ? res.unlock_streak : res.streak_after;

    const stage = state.run.stages[state.activeStageIndex];
    renderStreak(stage.unlock_streak);
    renderStageRail();

    $("qOptions")
      .querySelectorAll(".option-btn")
      .forEach((b) => {
        b.disabled = true;
        if (b.dataset.ans === res.correct_answer) b.classList.add("correct");
        if (b === btn && !res.is_correct) b.classList.add("wrong");
      });

    const fb = $("feedbackBox");
    fb.classList.remove("hidden", "ok", "err");
    if (res.stage_cleared) {
      playTone("clear");
      fb.classList.add("ok");
      $("feedbackHeading").textContent = res.all_cleared
        ? `🎉 达成 ${res.unlock_streak} 连击！全部关卡已通关，${res.mastered_item_ids.length} 道错题已回写为「已掌握」`
        : `🔥 达成 ${res.unlock_streak} 连击！本关 ${res.mastered_item_ids.length} 道错题已回写掌握，已解锁第 ${
            res.next_stage_unlocked + 1
          } 关`;
      $("feedbackBody").textContent = `解析：${res.explanation}`;
      $("nextQuestionBtn").textContent = res.all_cleared ? "查看通关对账报告 →" : `进入第 ${res.next_stage_unlocked + 1} 关 →`;
      state.pendingNextAction = async () => {
        if (res.all_cleared) {
          await showRunSummary();
        } else {
          state.activeStageIndex = res.next_stage_unlocked;
          state.itemCursor = 0;
          state.streak = 0;
          renderRushStage();
        }
      };
    } else if (res.is_correct) {
      playTone("correct", res.streak_after);
      fb.classList.add("ok");
      $("feedbackHeading").textContent = `✅ 回答正确！当前 ${res.streak_after} / ${res.unlock_streak} 连击`;
      $("feedbackBody").textContent = `解析：${res.explanation}`;
      $("nextQuestionBtn").textContent = "继续下一题 →";
      state.pendingNextAction = () => {
        state.itemCursor += 1;
        renderRushStage();
      };
    } else {
      playTone("wrong");
      fb.classList.add("err");
      $("feedbackHeading").textContent = `❌ 答错了（正确答案 ${res.correct_answer}），连击归零，稳住再冲！`;
      $("feedbackBody").textContent = `解析：${res.explanation}`;
      $("nextQuestionBtn").textContent = "重整状态，继续闯关 →";
      state.pendingNextAction = () => {
        state.itemCursor += 1;
        renderRushStage();
      };
    }
  }

  async function showRunSummary() {
    const comp = await apiFetch("/api/game/rush/complete", {
      method: "POST",
      body: JSON.stringify({ run_id: state.run.run_id }),
    });
    $("summaryHeadline").textContent = `已完成 ${comp.cleared_stages.length} / ${comp.total_stages} 关错题闯关`;
    $("summarySub").textContent = `本次共作答 ${comp.total_answered} 题、答对 ${comp.total_correct} 题；当前累计已掌握 ${comp.mastered_count} 题，剩余未掌握 ${comp.unmastered_count} 题。`;
    $("sumCleared").textContent = `${comp.cleared_stages.length} / ${comp.total_stages}`;
    $("sumMaxStreak").textContent = `${comp.max_streak} 连击`;
    $("sumAccuracy").textContent = `${Math.round(comp.accuracy * 100)}%`;
    $("sumReconciled").textContent = comp.db_reconciled ? "✅ 100% 一致" : "⚠️ 待核查";
    showView("summary");
  }

  function bindEvents() {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.filter = btn.dataset.filter;
        renderWrongBook();
      });
    });

    $("startRushBtn").addEventListener("click", startQuizRush);
    $("nextQuestionBtn").addEventListener("click", () => {
      if (state.pendingNextAction) state.pendingNextAction();
    });
    $("backToBookBtn").addEventListener("click", async () => {
      showView("book");
      await loadWrongBook();
    });
    $("summaryBackBtn").addEventListener("click", async () => {
      showView("book");
      await loadWrongBook();
    });
    $("learnerInput").addEventListener("change", loadWrongBook);
    $("resetDemoBtn").addEventListener("click", async () => {
      state.learnerId = $("learnerInput").value.trim() || "u_demo_f31";
      await apiFetch(`/api/wrong/${encodeURIComponent(state.learnerId)}/reset`, {
        method: "POST",
        body: JSON.stringify({ limit: 12 }),
      });
      showView("book");
      await loadWrongBook();
    });
    $("soundToggleBtn").addEventListener("click", () => {
      state.soundEnabled = !state.soundEnabled;
      $("soundToggleBtn").textContent = state.soundEnabled ? "🔊 音效开" : "🔇 音效关";
      $("soundToggleBtn").setAttribute("aria-pressed", String(state.soundEnabled));
    });
  }

  bindEvents();
  loadWrongBook();
})();
