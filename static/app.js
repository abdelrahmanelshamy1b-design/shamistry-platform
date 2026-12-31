/* THE SHAMISTRY — Official Chemistry Tutor Platform SPA */

const state = {
  user: null,
  activeCodes: [],
  lessons: [],
  selectedTrack: "sec3",
  selectedChapter: null, // null = show 5 chapter folders for Sec 3; "Chapter 5" = open folder
  currentLesson: null,
  authMode: "login",
  ytPlayer: null,
  watermarkTimer: null,
  adminCodes: [],
};

const GRADE_LABELS = {
  sec3: "Sec 3 — General Secondary",
  sec2_gen: "Sec 2 — General Secondary",
  sec2_bac: "Sec 2 — Baccalaureate",
  sec1: "Sec 1 Chemistry",
};

const SEC3_CHAPTERS = [
  {
    key: "Chapter 1",
    num: "CHAPTER 01",
    title: "Chapter 1",
    topic: "Transition Elements",
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="2"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(30 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-30 12 12)"/></svg>`,
  },
  {
    key: "Chapter 2",
    num: "CHAPTER 02",
    title: "Chapter 2",
    topic: "Chemical Analysis",
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 3h6m-5 0v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/><path d="M7.5 15h9"/></svg>`,
  },
  {
    key: "Chapter 3",
    num: "CHAPTER 03",
    title: "Chapter 3",
    topic: "Chemical Equilibrium",
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3v18m-7-7 3-6 3 6a3 3 0 0 1-6 0Zm11 0 3-6 3 6a3 3 0 0 1-6 0ZM5 8h14"/></svg>`,
  },
  {
    key: "Chapter 4",
    num: "CHAPTER 04",
    title: "Chapter 4",
    topic: "Electrochemistry",
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`,
  },
  {
    key: "Chapter 5",
    num: "CHAPTER 05",
    title: "Chapter 5",
    topic: "Organic Chemistry",
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="12 2 20.5 7 20.5 17 12 22 3.5 17 3.5 7 12 2"/><circle cx="12" cy="12" r="4"/></svg>`,
  },
];

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    credentials: "same-origin",
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "حدث خطأ غير متوقع");
  return data;
}

let toastTimeout = null;
function showToast(msg, type = "ok") {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = `toast ${type}`;
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => el.classList.add("hidden"), 4000);
}

// ---------------------------------------------------------------------------
// Init & Navigation
// ---------------------------------------------------------------------------

async function init() {
  await refreshMe();
  await loadLessons();
}

async function refreshMe() {
  const data = await api("/api/auth/me");
  state.user = data.user;
  state.activeCodes = data.active_codes || [];

  const navAuthBtn = document.getElementById("navAuthBtn");
  const navUserBox = document.getElementById("navUserBox");
  const heroRegisterBtn = document.getElementById("heroRegisterBtn");
  const summary = document.getElementById("myCodesSummary");

  if (state.user) {
    navAuthBtn.classList.add("hidden");
    navUserBox.classList.remove("hidden");
    document.getElementById("navUserName").textContent = state.user.name;
    if (heroRegisterBtn) heroRegisterBtn.classList.add("hidden");

    if (state.user.role === "admin") {
      summary.textContent = "كل الحصص مفتوحة لك للمعاينة.";
    } else {
      summary.innerHTML =
        state.activeCodes.length > 0
          ? `عندك <strong style="color:var(--success)">${state.activeCodes.length}</strong> كود مفعّل على حسابك حالياً.`
          : "اكتب الكود هنا عشان تفتح الحصة أو الباقة فوراً على حسابك.";
    }
  } else {
    navAuthBtn.classList.remove("hidden");
    navUserBox.classList.add("hidden");
    if (heroRegisterBtn) heroRegisterBtn.classList.remove("hidden");
    summary.textContent = "سجّل دخولك واكتب الكود هنا عشان تفتح الحصة أو الباقة فوراً على حسابك.";
  }
}

function navigate(view) {
  document.getElementById("viewHome").classList.add("hidden");
  document.getElementById("viewWatch").classList.add("hidden");

  if (view !== "watch") destroyPlayer();

  if (view === "home") {
    document.getElementById("viewHome").classList.remove("hidden");
    loadLessons();
  } else if (view === "watch") {
    document.getElementById("viewWatch").classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

function scrollToLessons() {
  document.getElementById("lessonsSection").scrollIntoView({ behavior: "smooth" });
}

function openRedeemFocus() {
  navigate("home");
  setTimeout(() => {
    const inp = document.getElementById("redeemInput");
    inp.scrollIntoView({ behavior: "smooth", block: "center" });
    inp.focus();
  }, 100);
}

// ---------------------------------------------------------------------------
// Auth Modal (clean active tab toggling)
// ---------------------------------------------------------------------------

function openAuthModal(mode = "login") {
  setAuthMode(mode);
  document.getElementById("authModal").classList.remove("hidden");
}

function closeAuthModal() {
  document.getElementById("authModal").classList.add("hidden");
}

function setAuthMode(mode) {
  state.authMode = mode === "register" ? "register" : "login";
  document.querySelectorAll("#authTabs .tab").forEach((t) => t.classList.remove("active"));
  const activeId = state.authMode === "register" ? "authTabRegister" : "authTabLogin";
  document.getElementById(activeId).classList.add("active");

  document.getElementById("authNameWrap").classList.toggle("hidden", state.authMode !== "register");
  document.getElementById("authGradeWrap").classList.toggle("hidden", state.authMode !== "register");

  const title = document.getElementById("authTitle");
  const btn = document.getElementById("authSubmitBtn");

  if (state.authMode === "register") {
    title.textContent = "إنشاء حساب طالب جديد";
    btn.textContent = "إنشاء الحساب";
  } else {
    title.textContent = "تسجيل دخول الطالب";
    btn.textContent = "دخول";
  }
}

async function submitAuth() {
  const phone = document.getElementById("authPhone").value.trim();
  const password = document.getElementById("authPassword").value;
  try {
    if (state.authMode === "register") {
      const name = document.getElementById("authName").value.trim();
      const grade = document.getElementById("authGrade").value;
      await api("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ name, phone, grade, password }),
      });
      showToast("تم إنشاء حسابك بنجاح — أهلاً بك في THE SHAMISTRY");
    } else {
      await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ phone, password }),
      });
      showToast("تم تسجيل الدخول بنجاح");
    }
    closeAuthModal();
    document.getElementById("authPassword").value = "";
    await refreshMe();
    await loadLessons();
  } catch (e) {
    showToast(e.message, "err");
  }
}

async function doLogout() {
  await api("/api/auth/logout", { method: "POST" });
  showToast("تم تسجيل الخروج");
  await refreshMe();
  navigate("home");
}

// ---------------------------------------------------------------------------
// 3-Track Selector, 5 English Chapter Folders & Lessons View
// ---------------------------------------------------------------------------

function selectTrack(track, btn) {
  state.selectedTrack = track;
  state.selectedChapter = null;
  document.querySelectorAll("#trackGrid .track-card").forEach((c) => c.classList.remove("active"));
  if (btn) btn.classList.add("active");
  renderCurriculum();
}

function openChapterFolder(chapterKey) {
  state.selectedChapter = chapterKey;
  renderCurriculum();
}

function backToChapters() {
  state.selectedChapter = null;
  renderCurriculum();
}

async function loadLessons() {
  const data = await api("/api/lessons");
  state.lessons = data.lessons || [];
  renderCurriculum();
}

function renderCurriculum() {
  const mount = document.getElementById("curriculumContent");
  const countEl = document.getElementById("lessonsCountLabel");
  const track = state.selectedTrack;
  const trackLessons = state.lessons.filter((l) => l.grade === track);

  // Sec 2 General Secondary or Sec 2 Baccalaureate (separate clean tracks)
  if (track !== "sec3") {
    const label = GRADE_LABELS[track] || track;
    countEl.textContent = `${trackLessons.length} Lectures`;
    if (!trackLessons.length) {
      mount.innerHTML = `
        <div class="empty-state">
          <div style="display:inline-flex;width:56px;height:56px;border-radius:14px;background:var(--off-white);border:1.5px solid var(--beige-border);align-items:center;justify-content:center;color:var(--navy);">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 3h6m-5 0v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/></svg>
          </div>
          <h3>${escapeHtml(label)} — Coming Soon</h3>
          <p style="margin:0 auto;max-width:460px;font-size:0.9rem;line-height:1.6;">
            Dedicated chapters and lectures for <strong>${escapeHtml(label)}</strong> are being prepared and will appear here soon.
          </p>
        </div>`;
      return;
    }
    mount.innerHTML = `<div class="grid">${trackLessons.map(renderLessonCard).join("")}</div>`;
    return;
  }

  // Sec 3 General Secondary — Level 1: Show 5 Stylish English Chapter Folders
  if (!state.selectedChapter) {
    countEl.textContent = `5 Chapters • ${trackLessons.length} Lectures Available`;
    mount.innerHTML = `
      <div class="chapters-grid">
        ${SEC3_CHAPTERS.map((ch) => {
          const chLessons = trackLessons.filter((l) => (l.chapter || "").startsWith(ch.key));
          const hasContent = chLessons.length > 0;
          return `
          <button class="folder-card ${hasContent ? "featured" : ""}" onclick="openChapterFolder('${ch.key}')">
            <div class="folder-top">
              <div class="folder-icon">${ch.icon}</div>
              <span class="badge ${hasContent ? "badge-orange" : "badge-lightblue"}">
                ${hasContent ? `${chLessons.length} ${chLessons.length === 1 ? "Lecture" : "Lectures"}` : "Coming Soon"}
              </span>
            </div>
            <div class="folder-num">${ch.num}</div>
            <h3 class="folder-name">${ch.title}</h3>
            <div class="folder-topic">${ch.topic}</div>
            <div class="folder-foot">
              <span>${hasContent ? "Open Folder" : "Empty Folder"}</span>
              <span style="color:${hasContent ? "var(--orange)" : "var(--muted)"};">→</span>
            </div>
          </button>`;
        }).join("")}
      </div>`;
    return;
  }

  // Sec 3 General Secondary — Level 2: Inside Selected Chapter Folder
  const chMeta = SEC3_CHAPTERS.find((c) => c.key === state.selectedChapter) || {
    title: state.selectedChapter,
    topic: "Sec 3 Chemistry",
  };
  const chLessons = trackLessons.filter((l) => (l.chapter || "").startsWith(state.selectedChapter));
  countEl.textContent = `${chMeta.title} • ${chLessons.length} Lectures`;

  const breadcrumb = `
    <div class="breadcrumb-bar">
      <div>
        <div style="font-size:0.75rem;font-weight:800;color:var(--orange);letter-spacing:0.06em;text-transform:uppercase;">
          Sec 3 — General Secondary  /  ${escapeHtml(chMeta.title)}
        </div>
        <div style="font-size:1.15rem;font-weight:800;color:var(--navy);margin-top:2px;">
          ${escapeHtml(chMeta.title)} — ${escapeHtml(chMeta.topic)}
        </div>
      </div>
      <button class="btn btn-outline-navy btn-sm" onclick="backToChapters()">← Back to All 5 Chapters</button>
    </div>`;

  if (!chLessons.length) {
    mount.innerHTML =
      breadcrumb +
      `
      <div class="empty-state">
        <div style="display:inline-flex;width:54px;height:54px;border-radius:14px;background:var(--off-white);border:1.5px solid var(--beige-border);align-items:center;justify-content:center;color:var(--navy);">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>
        </div>
        <h3>${escapeHtml(chMeta.title)} (${escapeHtml(chMeta.topic)}) — Coming Soon</h3>
        <p style="margin:0 auto 16px;max-width:460px;font-size:0.9rem;">
          Lectures for <strong>${escapeHtml(chMeta.title)}</strong> haven't been uploaded yet. Explore <strong>Chapter 5 — Organic Chemistry</strong> for available lectures!
        </p>
        <button class="btn btn-orange btn-sm" onclick="openChapterFolder('Chapter 5')">Go to Chapter 5 (Organic Chemistry) →</button>
      </div>`;
    return;
  }

  mount.innerHTML = breadcrumb + `<div class="grid">${chLessons.map(renderLessonCard).join("")}</div>`;
}

function renderLessonCard(l) {
  const statusBadge = l.is_free
    ? `<span class="badge badge-emerald">FREE PREVIEW</span>`
    : l.unlocked
    ? `<span class="badge badge-emerald">UNLOCKED${
        l.remaining_views !== null ? ` • ${l.remaining_views} views left` : ""
      }</span>`
    : `<span class="badge badge-orange">CODE REQUIRED</span>`;

  const actionBtn = l.unlocked
    ? `<button class="btn btn-navy" style="width:100%;" onclick="openLesson(${l.id})">Watch Lecture Now →</button>`
    : `<button class="btn btn-orange" style="width:100%;" onclick="promptUnlock()">Redeem Activation Code</button>`;

  return `
  <article class="card">
    <div class="card-thumb">
      <img src="/static/thumb-alcohols.jpg" alt="${escapeHtml(l.title)}" />
      <div class="card-thumb-overlay">
        <span class="badge badge-navy">${escapeHtml(l.chapter)}</span>
        ${statusBadge}
      </div>
    </div>
    <div class="card-body">
      <div style="font-size:0.76rem;color:var(--orange);font-weight:800;letter-spacing:0.04em;text-transform:uppercase;">${GRADE_LABELS[l.grade] || l.grade}</div>
      <h3>${escapeHtml(l.title)}</h3>
      <p class="card-desc">${escapeHtml(l.description || "Complete chemistry explanation and exam practice with Mr. Abdelrahman El-Shamy.")}</p>
      <div class="card-meta">
        ${l.duration ? `<span>Duration: ${escapeHtml(l.duration)}</span>` : ""}
        ${l.quiz_count ? `<span>• ${l.quiz_count} Quiz Questions</span>` : ""}
        ${l.has_pdf ? `<span>• PDF Booklet</span>` : ""}
      </div>
      ${actionBtn}
    </div>
  </article>`;
}

function promptUnlock() {
  if (!state.user) {
    showToast("سجّل دخولك أو اعمل حساب طالب الأول عشان تفعّل الكود", "err");
    openAuthModal("register");
    return;
  }
  openRedeemFocus();
}

async function doRedeemCode() {
  const inp = document.getElementById("redeemInput");
  const code = inp.value.trim();
  if (!code) {
    showToast("اكتب كود التفعيل أولاً", "err");
    return;
  }
  if (!state.user) {
    showToast("سجّل دخولك أو اعمل حساب طالب الأول لتفعيل الكود", "err");
    openAuthModal("register");
    return;
  }
  try {
    const res = await api("/api/codes/redeem", {
      method: "POST",
      body: JSON.stringify({ code }),
    });
    inp.value = "";
    showToast(res.message, "ok");
    await refreshMe();
    await loadLessons();
  } catch (e) {
    showToast(e.message, "err");
  }
}

// ---------------------------------------------------------------------------
// Watch Room + YouTube IFrame Player + Watermark + Quiz
// ---------------------------------------------------------------------------

function destroyPlayer() {
  clearInterval(state.watermarkTimer);
  if (state.ytPlayer && typeof state.ytPlayer.destroy === "function") {
    try { state.ytPlayer.destroy(); } catch {}
  }
  state.ytPlayer = null;
  const mount = document.getElementById("ytPlayerMount");
  if (mount) mount.innerHTML = "";
}

async function openLesson(lessonId) {
  try {
    const data = await api(`/api/lessons/${lessonId}/watch`);
    const l = data.lesson;
    state.currentLesson = l;
    navigate("watch");

    document.getElementById("watchChapter").textContent = `${GRADE_LABELS[l.grade] || l.grade} • ${l.chapter}`;
    document.getElementById("watchTitle").textContent = l.title;
    document.getElementById("watchDesc").textContent = l.description || "";

    const badges = [];
    if (l.duration) badges.push(`<span class="badge badge-navy">المدة: ${escapeHtml(l.duration)}</span>`);
    if (l.remaining_views !== null && l.remaining_views !== undefined) {
      badges.push(`<span class="badge badge-orange-soft">متبقي ${l.remaining_views} مشاهدة</span>`);
    }
    document.getElementById("watchBadges").innerHTML = badges.join("");

    const pdfBtn = document.getElementById("watchPdfBtn");
    if (l.pdf_url) {
      pdfBtn.href = l.pdf_url;
      pdfBtn.classList.remove("hidden");
    } else {
      pdfBtn.classList.add("hidden");
    }

    const wm = document.getElementById("playerWatermark");
    wm.textContent = data.watermark;
    const moveWatermark = () => {
      wm.style.top = `${10 + Math.floor(Math.random() * 68)}%`;
      wm.style.left = `${8 + Math.floor(Math.random() * 58)}%`;
    };
    moveWatermark();
    state.watermarkTimer = setInterval(moveWatermark, 7500);

    mountYouTubePlayer(l.youtube_id);

    const hlWrap = document.getElementById("watchHighlights");
    if (l.highlights && l.highlights.length) {
      const colorMap = { EXAM: "badge-orange", TRAP: "badge-orange-soft", TIP: "badge-lightblue", FUN: "badge-navy" };
      hlWrap.innerHTML = l.highlights
        .map(
          (h) => `
          <button class="highlight-item" onclick="seekVideo(${Number(h.time) || 0})">
            <span>${escapeHtml(h.label)}</span>
            <span class="badge ${colorMap[h.type] || "badge-lightblue"}">${escapeHtml(h.type || "TIP")}</span>
          </button>`
        )
        .join("");
    } else {
      hlWrap.innerHTML = `<div style="color:var(--muted);font-size:0.86rem;">استمتع بالشرح المركز بدون أي تقطيع.</div>`;
    }

    const qPanel = document.getElementById("watchQuizPanel");
    const qContainer = document.getElementById("quizContainer");
    const qScore = document.getElementById("quizScoreBox");
    qScore.classList.add("hidden");
    if (l.quiz && l.quiz.length) {
      qPanel.classList.remove("hidden");
      qContainer.innerHTML = l.quiz
        .map(
          (q, qi) => `
          <div class="quiz-q" id="quizQ_${qi}">
            <h4>Q${qi + 1}. ${escapeHtml(q.question)}</h4>
            ${q.options
              .map(
                (opt, oi) => `
              <label class="quiz-opt" id="quizOpt_${qi}_${oi}">
                <input type="radio" name="q_${qi}" value="${oi}" />
                <span>${escapeHtml(opt)}</span>
              </label>`
              )
              .join("")}
            <div class="hidden" id="quizExp_${qi}" style="margin-top:8px;font-size:0.84rem;color:var(--light-blue-deep);font-weight:600;direction:ltr;text-align:left;"></div>
          </div>`
        )
        .join("");
    } else {
      qPanel.classList.add("hidden");
    }
  } catch (e) {
    showToast(e.message, "err");
  }
}

function mountYouTubePlayer(videoId) {
  const mount = document.getElementById("ytPlayerMount");
  mount.innerHTML = `<div id="ytInnerPlayer"></div>`;
  if (window.YT && window.YT.Player) {
    state.ytPlayer = new window.YT.Player("ytInnerPlayer", {
      host: "https://www.youtube-nocookie.com",
      videoId,
      width: "100%",
      height: "100%",
      playerVars: { rel: 0, modestbranding: 1, playsinline: 1 },
    });
  } else {
    mount.innerHTML = `<iframe src="https://www.youtube-nocookie.com/embed/${videoId}?rel=0&modestbranding=1&enablejsapi=1" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>`;
  }
}

function seekVideo(seconds) {
  if (state.ytPlayer && typeof state.ytPlayer.seekTo === "function") {
    state.ytPlayer.seekTo(seconds, true);
    state.ytPlayer.playVideo();
    showToast(`تم الانتقال للدقيقة ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`);
  }
}

async function submitQuiz() {
  const l = state.currentLesson;
  if (!l || !l.quiz) return;
  const answers = l.quiz.map((_, qi) => {
    const checked = document.querySelector(`input[name="q_${qi}"]:checked`);
    return checked ? Number(checked.value) : -1;
  });
  try {
    const res = await api(`/api/lessons/${l.id}/quiz`, {
      method: "POST",
      body: JSON.stringify({ answers }),
    });
    res.results.forEach((r, qi) => {
      const correctEl = document.getElementById(`quizOpt_${qi}_${r.correct}`);
      if (correctEl) correctEl.classList.add("correct");
      if (!r.is_correct && r.chosen >= 0) {
        const wrongEl = document.getElementById(`quizOpt_${qi}_${r.chosen}`);
        if (wrongEl) wrongEl.classList.add("wrong");
      }
      if (r.explanation) {
        const expEl = document.getElementById(`quizExp_${qi}`);
        expEl.textContent = "Explanation: " + r.explanation;
        expEl.classList.remove("hidden");
      }
    });
    const box = document.getElementById("quizScoreBox");
    box.textContent = `درجتك: ${res.score} من ${res.total} — ${res.score === res.total ? "ممتاز يا بطل!" : "راجع الشرح تحت كل سؤال."}`;
    box.classList.remove("hidden");
  } catch (e) {
    showToast(e.message, "err");
  }
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

init();
