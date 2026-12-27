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
  const navAdminBtn = document.getElementById("navAdminBtn");
  const heroAdminBtn = document.getElementById("heroAdminBtn");
  const summary = document.getElementById("myCodesSummary");

  if (state.user) {
    navAuthBtn.classList.add("hidden");
    navUserBox.classList.remove("hidden");
    document.getElementById("navUserName").textContent =
      state.user.role === "admin" ? "المدرس • " + state.user.name : state.user.name;

    if (state.user.role === "admin") {
      navAdminBtn.classList.remove("hidden");
      heroAdminBtn.classList.remove("hidden");
      heroAdminBtn.textContent = "فتح لوحة تحكم المدرس";
      heroAdminBtn.onclick = () => navigate("admin");
      summary.textContent = "أنت داخل بحساب المدرس — كل الحصص مفتوحة لك للمعاينة.";
    } else {
      navAdminBtn.classList.add("hidden");
      heroAdminBtn.classList.add("hidden");
      summary.innerHTML =
        state.activeCodes.length > 0
          ? `عندك <strong style="color:var(--success)">${state.activeCodes.length}</strong> كود مفعّل على حسابك حالياً.`
          : "اكتب الكود هنا عشان تفتح الحصة أو الباقة فوراً على حسابك.";
    }
  } else {
    navAuthBtn.classList.remove("hidden");
    navUserBox.classList.add("hidden");
    navAdminBtn.classList.add("hidden");
    heroAdminBtn.classList.remove("hidden");
    heroAdminBtn.textContent = "دخول المدرس (Admin)";
    heroAdminBtn.onclick = () => openAuthModal("admin");
    summary.textContent = "سجّل دخولك واكتب الكود هنا عشان تفتح الحصة أو الباقة فوراً على حسابك.";
  }
}

function navigate(view) {
  document.getElementById("viewHome").classList.add("hidden");
  document.getElementById("viewWatch").classList.add("hidden");
  document.getElementById("viewAdmin").classList.add("hidden");

  if (view !== "watch") destroyPlayer();

  if (view === "home") {
    document.getElementById("viewHome").classList.remove("hidden");
    loadLessons();
  } else if (view === "watch") {
    document.getElementById("viewWatch").classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  } else if (view === "admin") {
    if (!state.user || state.user.role !== "admin") {
      openAuthModal("admin");
      return;
    }
    document.getElementById("viewAdmin").classList.remove("hidden");
    loadAdminDashboard();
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
  state.authMode = mode;
  document.querySelectorAll("#authTabs .tab").forEach((t) => t.classList.remove("active"));
  const activeId =
    mode === "login" ? "authTabLogin" : mode === "register" ? "authTabRegister" : "authTabAdmin";
  document.getElementById(activeId).classList.add("active");

  document.getElementById("authNameWrap").classList.toggle("hidden", mode !== "register");
  document.getElementById("authGradeWrap").classList.toggle("hidden", mode !== "register");

  const phoneInp = document.getElementById("authPhone");
  const phoneLbl = document.getElementById("authPhoneLabel");
  const title = document.getElementById("authTitle");
  const btn = document.getElementById("authSubmitBtn");

  if (mode === "admin") {
    title.textContent = "دخول لوحة تحكم المدرس";
    phoneLbl.textContent = "اسم المستخدم (admin)";
    phoneInp.value = "admin";
    btn.textContent = "دخول لوحة المدرس";
  } else if (mode === "register") {
    title.textContent = "إنشاء حساب طالب جديد";
    phoneLbl.textContent = "رقم تليفون الطالب";
    if (phoneInp.value === "admin") phoneInp.value = "";
    btn.textContent = "إنشاء الحساب";
  } else {
    title.textContent = "تسجيل دخول الطالب";
    phoneLbl.textContent = "رقم تليفون الطالب";
    if (phoneInp.value === "admin") phoneInp.value = "";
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
    if (state.user && state.user.role === "admin" && state.authMode === "admin") {
      navigate("admin");
    } else {
      await loadLessons();
    }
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

// ---------------------------------------------------------------------------
// Admin Dashboard
// ---------------------------------------------------------------------------

async function loadAdminDashboard() {
  const [stats, lessonsData] = await Promise.all([
    api("/api/admin/stats"),
    api("/api/lessons"),
  ]);
  state.lessons = lessonsData.lessons || [];

  document.getElementById("adminStats").innerHTML = `
    <div class="stat-card" style="border-right-color:var(--navy)"><div class="label">إجمالي الطلاب</div><div class="val">${stats.students}</div></div>
    <div class="stat-card" style="border-right-color:var(--light-blue)"><div class="label">عدد الحصص</div><div class="val">${stats.lessons}</div></div>
    <div class="stat-card" style="border-right-color:var(--success)"><div class="label">أكواد متاحة للبيع</div><div class="val" style="color:var(--success)">${stats.codes_available}</div></div>
    <div class="stat-card" style="border-right-color:var(--orange)"><div class="label">أكواد مفعّلة</div><div class="val" style="color:var(--orange)">${stats.codes_used}</div></div>
    <div class="stat-card" style="border-right-color:var(--light-blue-deep)"><div class="label">إجمالي المشاهدات</div><div class="val" style="color:var(--light-blue-deep)">${stats.total_views}</div></div>
  `;

  updateScopeValueOptions();
  renderAdminLessons();
  await loadAdminCodes("all");
  await loadAdminStudents();
}

function switchAdminTab(tab, btn) {
  document.getElementById("adminTabCodes").classList.toggle("hidden", tab !== "codes");
  document.getElementById("adminTabLessons").classList.toggle("hidden", tab !== "lessons");
  document.getElementById("adminTabStudents").classList.toggle("hidden", tab !== "students");
  document.querySelectorAll("#adminMainTabs .tab").forEach((t) => t.classList.remove("active"));
  btn.classList.add("active");
}

function updateScopeValueOptions() {
  const type = document.getElementById("genScopeType").value;
  const wrap = document.getElementById("genScopeValWrap");
  const sel = document.getElementById("genScopeValue");
  const lbl = document.getElementById("genScopeValLabel");

  if (type === "all") {
    wrap.classList.add("hidden");
    sel.innerHTML = `<option value="all">all</option>`;
  } else if (type === "chapter") {
    wrap.classList.remove("hidden");
    lbl.textContent = "اختر الشابتر (Sec 3)";
    sel.innerHTML = SEC3_CHAPTERS.map(
      (ch) => `<option value="sec3:${ch.key}" ${ch.key === "Chapter 5" ? "selected" : ""}>Sec 3 — ${ch.title} (${ch.topic})</option>`
    ).join("");
  } else if (type === "grade") {
    wrap.classList.remove("hidden");
    lbl.textContent = "اختر المسار / الصف";
    sel.innerHTML = `
      <option value="sec3">Sec 3 — General Secondary</option>
      <option value="sec2_gen">Sec 2 — General Secondary</option>
      <option value="sec2_bac">Sec 2 — Baccalaureate</option>`;
  } else {
    wrap.classList.remove("hidden");
    lbl.textContent = "اختر الحصة";
    sel.innerHTML = state.lessons
      .map((l) => `<option value="${l.id}">[${l.chapter}] ${escapeHtml(l.title)}</option>`)
      .join("");
  }
}

async function generateCodes() {
  const scope_type = document.getElementById("genScopeType").value;
  const scope_value = scope_type === "all" ? "all" : document.getElementById("genScopeValue").value;
  const count = Number(document.getElementById("genCount").value) || 10;
  const max_views = Number(document.getElementById("genMaxViews").value) || 0;
  const validity_days = Number(document.getElementById("genValidDays").value) || 0;
  const note = document.getElementById("genNote").value.trim();

  try {
    const res = await api("/api/admin/codes/generate", {
      method: "POST",
      body: JSON.stringify({ scope_type, scope_value, count, max_views, validity_days, note }),
    });
    document.getElementById("generatedCodesText").value = res.codes.join("\n");
    document.getElementById("generatedCodesBox").classList.remove("hidden");
    showToast(`تم توليد ${res.count} كود تفعيل بنجاح`);
    await loadAdminDashboard();
  } catch (e) {
    showToast(e.message, "err");
  }
}

function copyGeneratedCodes() {
  navigator.clipboard.writeText(document.getElementById("generatedCodesText").value);
  showToast("تم نسخ كل الأكواد — جاهزة للواتساب");
}

async function loadAdminCodes(status = "all", btn = null) {
  if (btn) {
    document.querySelectorAll("#codeFilterTabs .tab").forEach((t) => t.classList.remove("active"));
    btn.classList.add("active");
  }
  const data = await api(`/api/admin/codes?status=${status}`);
  state.adminCodes = data.codes || [];
  const tbody = document.getElementById("adminCodesTbody");
  if (!state.adminCodes.length) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--muted);">لا توجد أكواد هنا</td></tr>`;
    return;
  }

  tbody.innerHTML = state.adminCodes
    .map((c) => {
      const scopeLabel =
        c.scope_type === "all"
          ? "VIP All-Access"
          : c.scope_type === "chapter"
          ? c.scope_value.replace("sec3:", "Sec 3 • ")
          : c.scope_type === "grade"
          ? GRADE_LABELS[c.scope_value] || c.scope_value
          : c.lesson_title || `Lesson #${c.scope_value}`;

      const statusBadge =
        c.status === "available"
          ? `<span class="badge badge-emerald">متاح</span>`
          : c.status === "used"
          ? `<span class="badge badge-orange-soft">مستخدم</span>`
          : `<span class="badge badge-danger">ملغي</span>`;

      const studentInfo = c.student_name
        ? `${escapeHtml(c.student_name)} <span style="color:var(--muted);font-size:0.8rem;">(${escapeHtml(c.student_phone)})</span>`
        : "—";

      const limits = `${c.max_views === 0 ? "مفتوح" : c.max_views + " مشاهدة"} / ${
        c.validity_days === 0 ? "دائم" : c.validity_days + " يوم"
      }`;

      const act =
        c.status !== "revoked"
          ? `<button class="btn btn-outline-navy btn-sm" onclick="copyOne('${c.code}')">نسخ</button>
             <button class="btn btn-danger btn-sm" onclick="revokeCode(${c.id})">إلغاء</button>`
          : "—";

      return `
      <tr>
        <td><span class="mono">${escapeHtml(c.code)}</span></td>
        <td>${escapeHtml(scopeLabel)}</td>
        <td>${statusBadge}</td>
        <td>${studentInfo}</td>
        <td>${limits}</td>
        <td style="color:var(--muted);">${escapeHtml(c.note || "")}</td>
        <td style="white-space:nowrap;">${act}</td>
      </tr>`;
    })
    .join("");
}

function copyOne(code) {
  navigator.clipboard.writeText(code);
  showToast(`تم نسخ الكود: ${code}`);
}

async function revokeCode(id) {
  if (!confirm("متأكد من إلغاء الكود ده؟")) return;
  await api(`/api/admin/codes/${id}/revoke`, { method: "POST" });
  showToast("تم إلغاء الكود");
  await loadAdminDashboard();
}

function printAvailableCodes() {
  const avail = state.adminCodes.filter((c) => c.status === "available");
  if (!avail.length) {
    showToast("مفيش أكواد متاحة للطباعة", "err");
    return;
  }
  const area = document.getElementById("printArea");
  area.innerHTML = `
    <div style="text-align:center;margin-bottom:18px;">
      <img src="/static/logo-light.png" style="height:48px;" />
      <h2 style="margin:6px 0 0;color:#071222;">أكواد تفعيل منصة THE SHAMISTRY</h2>
    </div>
    <div class="print-cards-grid">
      ${avail
        .map(
          (c) => `
        <div class="code-card-print">
          <img src="/static/logo-light.png" style="height:30px;margin-bottom:6px;" />
          <div style="font-size:0.84rem;color:#52637A;">مستر عبدالرحمن الشامي • ${escapeHtml(
            c.lesson_title || GRADE_LABELS[c.scope_value] || "VIP"
          )}</div>
          <div style="font-family:Consolas,monospace;font-size:1.35rem;font-weight:900;margin:10px 0;letter-spacing:0.12em;color:#071222;">${escapeHtml(
            c.code
          )}</div>
          <div style="font-size:0.78rem;color:#FF6B00;font-weight:700;">${
            c.max_views === 0 ? "مشاهدات مفتوحة" : c.max_views + " مشاهدات"
          } • ${c.validity_days === 0 ? "صالح دائماً" : "صالح " + c.validity_days + " يوم"} • 01275279992</div>
        </div>`
        )
        .join("")}
    </div>`;
  window.print();
}

function renderAdminLessons() {
  const tbody = document.getElementById("adminLessonsTbody");
  tbody.innerHTML = state.lessons
    .map(
      (l) => `
    <tr>
      <td>${l.id}</td>
      <td>${GRADE_LABELS[l.grade] || l.grade}</td>
      <td><strong>${escapeHtml(l.title)}</strong><div style="font-size:0.78rem;color:var(--muted);">${escapeHtml(l.chapter)}</div></td>
      <td><span class="mono">${escapeHtml(l.youtube_id || "")}</span></td>
      <td>${l.is_free ? `<span class="badge badge-emerald">مجانية</span>` : `<span class="badge badge-orange-soft">بكود</span>`}</td>
      <td style="white-space:nowrap;">
        <button class="btn btn-outline-navy btn-sm" onclick="editLesson(${l.id})">تعديل</button>
        <button class="btn btn-navy btn-sm" onclick="openLesson(${l.id})">معاينة</button>
        <button class="btn btn-danger btn-sm" onclick="deleteLesson(${l.id})">حذف</button>
      </td>
    </tr>`
    )
    .join("");
}

function editLesson(id) {
  const l = state.lessons.find((x) => x.id === id);
  if (!l) return;
  document.getElementById("editLessonId").value = l.id;
  document.getElementById("lessonFormTitle").textContent = `تعديل الحصة #${l.id}`;
  document.getElementById("lfGrade").value = l.grade;
  document.getElementById("lfChapter").value = l.chapter;
  document.getElementById("lfTitle").value = l.title;
  document.getElementById("lfYoutube").value = `https://youtu.be/${l.youtube_id}`;
  document.getElementById("lfDuration").value = l.duration || "";
  document.getElementById("lfPdf").value = l.pdf_url || "";
  document.getElementById("lfOrder").value = l.order_index || 1;
  document.getElementById("lfFree").value = l.is_free ? "1" : "0";
  document.getElementById("lfDesc").value = l.description || "";
  document.getElementById("cancelEditBtn").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetLessonForm() {
  document.getElementById("editLessonId").value = "";
  document.getElementById("lessonFormTitle").textContent = "إضافة حصة جديدة بلينك يوتيوب";
  ["lfTitle", "lfYoutube", "lfDuration", "lfPdf", "lfDesc"].forEach(
    (id) => (document.getElementById(id).value = "")
  );
  document.getElementById("lfChapter").value = "Chapter 5";
  document.getElementById("lfFree").value = "0";
  document.getElementById("cancelEditBtn").classList.add("hidden");
}

async function saveLesson() {
  const editId = document.getElementById("editLessonId").value;
  const existing = editId ? state.lessons.find((x) => x.id === Number(editId)) : null;

  const payload = {
    grade: document.getElementById("lfGrade").value,
    chapter: document.getElementById("lfChapter").value.trim(),
    title: document.getElementById("lfTitle").value.trim(),
    youtube_url: document.getElementById("lfYoutube").value.trim(),
    duration: document.getElementById("lfDuration").value.trim(),
    pdf_url: document.getElementById("lfPdf").value.trim(),
    order_index: Number(document.getElementById("lfOrder").value) || 1,
    is_free: document.getElementById("lfFree").value === "1",
    description: document.getElementById("lfDesc").value.trim(),
    highlights: existing ? existing.highlights || [] : [],
    quiz: existing ? existing.quiz || [] : [],
  };

  try {
    if (editId) {
      await api(`/api/admin/lessons/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("تم تعديل الحصة بنجاح");
    } else {
      await api("/api/admin/lessons", { method: "POST", body: JSON.stringify(payload) });
      showToast("تم إضافة الحصة الجديدة بنجاح");
    }
    resetLessonForm();
    await loadAdminDashboard();
  } catch (e) {
    showToast(e.message, "err");
  }
}

async function deleteLesson(id) {
  if (!confirm("متأكد من حذف الحصة دي؟")) return;
  await api(`/api/admin/lessons/${id}`, { method: "DELETE" });
  showToast("تم حذف الحصة");
  await loadAdminDashboard();
}

async function loadAdminStudents() {
  const data = await api("/api/admin/students");
  const tbody = document.getElementById("adminStudentsTbody");
  if (!data.students.length) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--muted);">لسه مفيش طلاب سجلوا</td></tr>`;
    return;
  }
  tbody.innerHTML = data.students
    .map(
      (s) => `
    <tr>
      <td><strong>${escapeHtml(s.name)}</strong></td>
      <td class="mono">${escapeHtml(s.phone)}</td>
      <td>${GRADE_LABELS[s.grade] || s.grade}</td>
      <td>${s.codes_count}</td>
      <td>${s.total_views}</td>
    </tr>`
    )
    .join("");
}

async function changeAdminPassword() {
  try {
    await api("/api/admin/change-password", {
      method: "POST",
      body: JSON.stringify({
        old_password: document.getElementById("oldPass").value,
        new_password: document.getElementById("newPass").value,
      }),
    });
    document.getElementById("oldPass").value = "";
    document.getElementById("newPass").value = "";
    showToast("تم تغيير كلمة السر بنجاح");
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
