/* THE SHAMISTRY — Official Chemistry Tutor Platform SPA */

const state = {
  user: null,
  activeCodes: [],
  remainingCredits: 0,
  lessons: [],
  selectedTrack: "sec3",
  selectedChapter: null, // null = 5 chapter folders; "Chapter 5" = 2 organic courses
  selectedSubcourse: null, // "Chapter 5 — Hydrocarbon Derivatives" = open course lectures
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
    locked: true,
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="2"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(30 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-30 12 12)"/></svg>`,
  },
  {
    key: "Chapter 2",
    num: "CHAPTER 02",
    title: "Chapter 2",
    topic: "Chemical Analysis",
    locked: true,
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 3h6m-5 0v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/><path d="M7.5 15h9"/></svg>`,
  },
  {
    key: "Chapter 3",
    num: "CHAPTER 03",
    title: "Chapter 3",
    topic: "Chemical Equilibrium",
    locked: true,
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3v18m-7-7 3-6 3 6a3 3 0 0 1-6 0Zm11 0 3-6 3 6a3 3 0 0 1-6 0ZM5 8h14"/></svg>`,
  },
  {
    key: "Chapter 4",
    num: "CHAPTER 04",
    title: "Chapter 4",
    topic: "Electrochemistry",
    locked: true,
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`,
  },
  {
    key: "Chapter 5",
    num: "CHAPTER 05",
    title: "Chapter 5",
    topic: "Organic Chemistry",
    locked: false,
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="12 2 20.5 7 20.5 17 12 22 3.5 17 3.5 7 12 2"/><circle cx="12" cy="12" r="4"/></svg>`,
  },
];

const ORGANIC_COURSES = [
  {
    key: "Chapter 5 — Hydrocarbons",
    part: "COURSE 01 • ORGANIC CHEMISTRY",
    title: "Hydrocarbons",
    topic: "Alkanes, Alkenes, Alkynes, Cyclic Hydrocarbons & Aromatic Benzene",
    locked: true,
    icon: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="12 2 20.5 7 20.5 17 12 22 3.5 17 3.5 7 12 2"/></svg>`,
  },
  {
    key: "Chapter 5 — Hydrocarbon Derivatives",
    part: "COURSE 02 • ORGANIC CHEMISTRY",
    title: "Hydrocarbon Derivatives",
    topic: "Functional Groups, Alcohols, Phenols, Carboxylic Acids & Esters",
    locked: false,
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
  state.remainingCredits = Number(data.remaining_credits || 0);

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
    } else if (state.remainingCredits > 0) {
      summary.innerHTML = `عندك رصيد <strong style="color:var(--good)">${state.remainingCredits} ${state.remainingCredits === 1 ? "حصة" : "حصص"}</strong> متاحين على حسابك — اضغط على أي حصة تحت لفتحها فوراً!`;
    } else {
      summary.innerHTML =
        state.activeCodes.length > 0
          ? `عندك <strong style="color:var(--good)">${state.activeCodes.length}</strong> كود مفعّل على حسابك حالياً.`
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
  if (track !== "sec3") return;
  state.selectedTrack = track;
  state.selectedChapter = null;
  state.selectedSubcourse = null;
  document.querySelectorAll("#trackGrid .track-card").forEach((c) => c.classList.remove("active"));
  if (btn) btn.classList.add("active");
  renderCurriculum();
}

function openChapterFolder(chapterKey) {
  const ch = SEC3_CHAPTERS.find((c) => c.key === chapterKey);
  if (ch && ch.locked) return;
  state.selectedChapter = chapterKey;
  state.selectedSubcourse = null;
  renderCurriculum();
}

function openOrganicCourse(courseKey) {
  const course = ORGANIC_COURSES.find((c) => c.key === courseKey);
  if (course && course.locked) return;
  state.selectedChapter = "Chapter 5";
  state.selectedSubcourse = courseKey;
  renderCurriculum();
}

function backToOrganicCourses() {
  state.selectedChapter = "Chapter 5";
  state.selectedSubcourse = null;
  renderCurriculum();
}

function backToChapters() {
  state.selectedChapter = null;
  state.selectedSubcourse = null;
  renderCurriculum();
}

async function loadLessons() {
  const data = await api("/api/lessons");
  state.lessons = data.lessons || [];
  if (data.remaining_credits !== undefined) {
    state.remainingCredits = Number(data.remaining_credits || 0);
  }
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
          <div class="icon-badge">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 3h6m-5 0v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/></svg>
          </div>
          <h3>${escapeHtml(label)} — Coming Soon</h3>
          <p>
            Dedicated chapters and lectures for <strong>${escapeHtml(label)}</strong> are being prepared and will appear here soon.
          </p>
        </div>`;
      return;
    }
    mount.innerHTML = `<div class="grid">${trackLessons.map(renderLessonCard).join("")}</div>`;
    return;
  }

  // Sec 3 General Secondary — Level 1: Show 5 English Chapter Folders (Ch 1–4 Locked, Ch 5 Open)
  if (!state.selectedChapter) {
    countEl.textContent = `5 Chapters • Chapter 5 (Hydrocarbon Derivatives) Open`;
    mount.innerHTML = `
      <div class="chapters-grid">
        ${SEC3_CHAPTERS.map((ch) => {
          const chLessons = trackLessons.filter((l) => (l.chapter || "").startsWith(ch.key));
          const isLocked = Boolean(ch.locked);
          return `
          <button class="folder-card ${isLocked ? "locked" : "featured"}" ${
            isLocked ? 'disabled aria-disabled="true"' : `onclick="openChapterFolder('${ch.key}')"`
          }>
            <div class="folder-top">
              <div class="icon-badge">${isLocked ? LOCK_ICON : ch.icon}</div>
              <span class="badge ${isLocked ? "badge-neutral" : "badge-orange"}">
                ${isLocked ? "LOCKED" : `2 Courses • ${chLessons.length} Lectures`}
              </span>
            </div>
            <h3 class="folder-name">${ch.title}</h3>
            <div class="folder-topic">${ch.topic}</div>
            <div class="folder-foot">
              <span>${isLocked ? "Locked • Coming Soon" : "Open Organic Chemistry"}</span>
              <span>${isLocked ? "" : "→"}</span>
            </div>
          </button>`;
        }).join("")}
      </div>`;
    return;
  }

  // Sec 3 General Secondary — Level 2 (Chapter 5): Split into 2 Courses (Hydrocarbons [LOCKED] vs Hydrocarbon Derivatives [OPEN])
  if (state.selectedChapter === "Chapter 5" && !state.selectedSubcourse) {
    countEl.textContent = `Chapter 5 • 2 Organic Courses`;
    const breadcrumb = `
      <div class="breadcrumb-bar">
        <div>
          <div class="eyebrow">Sec 3 — General Secondary / Chapter 5</div>
          <div class="breadcrumb-title">Chapter 5 — Organic Chemistry (2 Courses)</div>
        </div>
        <button class="btn btn-dark btn-sm" onclick="backToChapters()">← Back to All 5 Chapters</button>
      </div>`;

    mount.innerHTML =
      breadcrumb +
      `
      <div class="subcourses-grid">
        ${ORGANIC_COURSES.map((course) => {
          const courseLessons = trackLessons.filter((l) => {
            const chName = (l.chapter || "").toLowerCase();
            if (course.key.includes("Derivatives")) {
              return chName.includes("derivative") || chName === "chapter 5";
            }
            return chName.includes("hydrocarbons") && !chName.includes("derivative");
          });
          const isLocked = Boolean(course.locked);
          return `
          <button class="folder-card ${isLocked ? "locked" : "featured"}" style="padding:26px;" ${
            isLocked ? 'disabled aria-disabled="true"' : `onclick="openOrganicCourse('${course.key}')"`
          }>
            <div class="folder-top">
              <div class="icon-badge">${isLocked ? LOCK_ICON : course.icon}</div>
              <span class="badge ${isLocked ? "badge-neutral" : "badge-orange"}">
                ${isLocked ? "LOCKED" : `OPEN • ${courseLessons.length} ${courseLessons.length === 1 ? "Lecture" : "Lectures"}`}
              </span>
            </div>
            <div class="eyebrow" style="margin-bottom:4px;">${course.part}</div>
            <h3 class="folder-name" style="font-size:1.45rem;">${course.title}</h3>
            <div class="folder-topic">${course.topic}</div>
            <div class="folder-foot">
              <span>${isLocked ? "Locked • Coming Soon" : "Open Course Lectures"}</span>
              <span>${isLocked ? "" : "→"}</span>
            </div>
          </button>`;
        }).join("")}
      </div>`;
    return;
  }

  // Sec 3 General Secondary — Level 3: Inside Hydrocarbon Derivatives Course
  const courseMeta = ORGANIC_COURSES.find((c) => c.key === state.selectedSubcourse) || ORGANIC_COURSES[1];
  const chLessons = trackLessons.filter((l) => {
    const chName = (l.chapter || "").toLowerCase();
    return chName.includes("derivative") || chName === "chapter 5";
  });
  countEl.textContent = `${courseMeta.title} • ${chLessons.length} Lectures`;

  const breadcrumb = `
    <div class="breadcrumb-bar">
      <div>
        <div class="eyebrow">
          Sec 3 — General Secondary / Chapter 5 — Organic Chemistry / ${escapeHtml(courseMeta.title)}
        </div>
        <div class="breadcrumb-title">
          ${escapeHtml(courseMeta.title)} — ${escapeHtml(courseMeta.topic)}
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn btn-dark btn-sm" onclick="backToOrganicCourses()">← Back to Chapter 5 Courses</button>
        <button class="btn btn-outline btn-sm" onclick="backToChapters()">All 5 Chapters</button>
      </div>
    </div>`;

  mount.innerHTML = breadcrumb + `<div class="grid">${chLessons.map(renderLessonCard).join("")}</div>`;
}

const PLAY_ICON = `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>`;
const LOCK_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2.5"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>`;

// The number in the title ("Lecture 2 — …") wins; otherwise use the teacher's display order.
function lectureNumber(l) {
  const inTitle = /lecture\s*(\d+)/i.exec(l.title || "");
  return String(inTitle ? Number(inTitle[1]) : Number(l.order_index) || 0).padStart(2, "0");
}

function renderLessonCard(l) {
  const isOpen = l.unlocked || l.is_free;
  const hasCredit = !isOpen && state.remainingCredits > 0;
  const statusBadge = l.is_free
    ? `<span class="badge badge-emerald">FREE PREVIEW</span>`
    : l.unlocked
    ? `<span class="badge badge-emerald">UNLOCKED${
        l.remaining_views !== null ? ` • ${l.remaining_views} views left` : ""
      }</span>`
    : hasCredit
    ? `<span class="badge badge-orange-soft">1 CREDIT AVAILABLE</span>`
    : `<span class="badge badge-orange">CODE REQUIRED</span>`;

  const actionBtn = isOpen
    ? `<button class="btn btn-dark" onclick="openLesson(${l.id})">Watch Lecture Now →</button>`
    : hasCredit
    ? `<button class="btn btn-orange" onclick="unlockWithCredit(${l.id})">Unlock Lecture (Use 1 of ${state.remainingCredits} ${state.remainingCredits === 1 ? "Credit" : "Credits"}) →</button>`
    : `<button class="btn btn-orange" onclick="promptUnlock()">Redeem Activation Code</button>`;

  return `
  <article class="lesson-card ${isOpen ? "open" : "locked"}">
    <div class="lesson-top">
      <div class="lesson-top-row">
        <span class="lesson-chapter">${escapeHtml(l.chapter)}</span>
        ${statusBadge}
      </div>
      <div class="lesson-top-main">
        <span class="lesson-num">${lectureNumber(l)}</span>
        <span class="lesson-icon">${isOpen ? PLAY_ICON : LOCK_ICON}</span>
      </div>
    </div>
    <div class="lesson-body">
      <div class="eyebrow">${escapeHtml(GRADE_LABELS[l.grade] || l.grade)}</div>
      <h3>${escapeHtml(l.title)}</h3>
      <p class="lesson-desc">${escapeHtml(l.description || "Complete chemistry explanation and exam practice with Mr. Abdelrahman El-Shamy.")}</p>
      <div class="lesson-meta">
        ${l.duration ? `<span>Duration: ${escapeHtml(l.duration)}</span>` : ""}
        ${l.quiz_count ? `<span>${l.quiz_count} Quiz Questions</span>` : ""}
        ${l.has_pdf ? `<span>PDF Booklet</span>` : ""}
      </div>
      ${actionBtn}
    </div>
  </article>`;
}

async function unlockWithCredit(lessonId) {
  try {
    const res = await api(`/api/lessons/${lessonId}/unlock`, { method: "POST" });
    showToast(res.message || "تم فتح الحصة من رصيدك", "ok");
    await refreshMe();
    await loadLessons();
    await openLesson(lessonId);
  } catch (e) {
    showToast(e.message, "err");
  }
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
    if (l.duration) badges.push(`<span class="badge badge-dark">المدة: ${escapeHtml(l.duration)}</span>`);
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
      const colorMap = { EXAM: "badge-orange", TRAP: "badge-orange-soft", TIP: "badge-neutral", FUN: "badge-dark" };
      hlWrap.innerHTML = l.highlights
        .map(
          (h) => `
          <button class="highlight-item" onclick="seekVideo(${Number(h.time) || 0})">
            <span>${escapeHtml(h.label)}</span>
            <span class="badge ${colorMap[h.type] || "badge-neutral"}">${escapeHtml(h.type || "TIP")}</span>
          </button>`
        )
        .join("");
    } else {
      hlWrap.innerHTML = `<div style="color:var(--m);font-size:0.9rem;">استمتع بالشرح المركز بدون أي تقطيع.</div>`;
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
            <div class="quiz-exp hidden" id="quizExp_${qi}"></div>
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
