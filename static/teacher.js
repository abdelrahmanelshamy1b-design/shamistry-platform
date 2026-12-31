/* THE SHAMISTRY — Private Teacher Control Portal */

const state = {
  user: null,
  lessons: [],
  adminCodes: [],
};

const GRADE_LABELS = {
  sec3: "Sec 3 — General Secondary",
  sec2_gen: "Sec 2 — General Secondary",
  sec2_bac: "Sec 2 — Baccalaureate",
  sec1: "Sec 1 Chemistry",
};

const SEC3_CHAPTERS = [
  { key: "Chapter 1", title: "Chapter 1", topic: "Transition Elements" },
  { key: "Chapter 2", title: "Chapter 2", topic: "Chemical Analysis" },
  { key: "Chapter 3", title: "Chapter 3", topic: "Chemical Equilibrium" },
  { key: "Chapter 4", title: "Chapter 4", topic: "Electrochemistry" },
  { key: "Chapter 5", title: "Chapter 5", topic: "Organic Chemistry" },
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

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ---------------------------------------------------------------------------
// Portal Auth Gate
// ---------------------------------------------------------------------------

async function initPortal() {
  try {
    const data = await api("/api/auth/me");
    if (data.user && data.user.role === "admin") {
      state.user = data.user;
      showDashboard();
      return;
    }
  } catch {}
  showLoginGate();
}

function showLoginGate() {
  document.getElementById("teacherLoginView").classList.remove("hidden");
  document.getElementById("teacherDashView").classList.add("hidden");
}

async function showDashboard() {
  document.getElementById("teacherLoginView").classList.add("hidden");
  document.getElementById("teacherDashView").classList.remove("hidden");
  document.getElementById("teacherNavName").textContent = state.user?.name || "Mr. Abdelrahman";
  await loadAdminDashboard();
}

async function submitTeacherLogin(e) {
  e.preventDefault();
  const phone = document.getElementById("tUsername").value.trim();
  const password = document.getElementById("tPassword").value;
  const btn = document.getElementById("tLoginBtn");
  btn.disabled = true;
  try {
    const data = await api("/api/teacher/login", {
      method: "POST",
      body: JSON.stringify({ phone, password }),
    });
    state.user = data.user;
    document.getElementById("tPassword").value = "";
    showToast("أهلاً يا مستر عبدالرحمن — تم تسجيل الدخول بنجاح");
    await showDashboard();
  } catch (err) {
    showToast(err.message, "err");
  } finally {
    btn.disabled = false;
  }
}

async function teacherLogout() {
  await api("/api/auth/logout", { method: "POST" });
  state.user = null;
  showToast("تم تسجيل الخروج من لوحة المدرس");
  showLoginGate();
}

// ---------------------------------------------------------------------------
// Dashboard Data & Tabs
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

// ---------------------------------------------------------------------------
// Activation Codes Management
// ---------------------------------------------------------------------------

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
      .map((l) => `<option value="${l.id}">[${escapeHtml(l.chapter)}] ${escapeHtml(l.title)}</option>`)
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
            c.lesson_title || GRADE_LABELS[c.scope_value] || "VIP All-Access"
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

// ---------------------------------------------------------------------------
// Lessons & Chapters Management
// ---------------------------------------------------------------------------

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
        <a class="btn btn-navy btn-sm" href="https://youtu.be/${escapeHtml(l.youtube_id || "")}" target="_blank" rel="noopener">فيديو</a>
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

// ---------------------------------------------------------------------------
// Students & Password Settings
// ---------------------------------------------------------------------------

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

initPortal();
