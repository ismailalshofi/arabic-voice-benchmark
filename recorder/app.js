"use strict";
const CFG = window.RECORDER_CONFIG || {};
const DEMO = !CFG.supabaseUrl || !CFG.supabaseKey;
// New sb_publishable_ keys go in "apikey" only; old anon keys (JWT) go in both headers.
const AUTH = { apikey: CFG.supabaseKey, ...(/^eyJ/.test(CFG.supabaseKey || "") && { Authorization: `Bearer ${CFG.supabaseKey}` }) };
const STORE = "voice-recorder-v1";
const GROUPS = ["easy", "hard_time", "phone", "change", "cancel"];
const MIN_SECONDS = 1.5, MAX_SECONDS = 45, QUIET_PEAK = 0.02;
const app = document.getElementById("app");
document.getElementById("demo").hidden = !DEMO;

let cards = [];
let state = load();
let stream = null, audioCtx = null, active = null;

// ---------- small helpers ----------
function load() { try { return JSON.parse(localStorage.getItem(STORE)); } catch { return null; } }
function save() { try { localStorage.setItem(STORE, JSON.stringify(state)); } catch { /* private mode */ } }
function newId() {
  const abc = "abcdefghjkmnpqrstuvwxyz23456789";
  return "s" + Array.from(crypto.getRandomValues(new Uint8Array(10)), n => abc[n % abc.length]).join("");
}
function shuffle(list) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
function clock(t) {
  const [h, m] = t.split(":").map(Number);
  return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "ص" : "م"}`;
}
const COPY_ICON = `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/></svg>`;
const codeRow = id => `<span class="coderow"><b class="code" dir="ltr">${id}</b><button type="button" class="copy" id="copy">${COPY_ICON}<span role="status">نسخ</span></button></span>`;
function bindCopy(id) {
  const btn = document.getElementById("copy"), label = btn.querySelector("span");
  btn.onclick = async () => {
    try { await navigator.clipboard.writeText(id); label.textContent = "انتسخ ✓"; }
    catch { getSelection().selectAllChildren(document.querySelector(".code")); label.textContent = "انسخه بإيدك"; }
    setTimeout(() => { label.textContent = "نسخ"; }, 2500);
  };
}
function show(html) { app.innerHTML = html; window.scrollTo(0, 0); }

// ---------- upload ----------
async function upload(path, blob, type) {
  if (DEMO) { await new Promise(r => setTimeout(r, 300)); return; }
  const url = `${CFG.supabaseUrl.replace(/\/+$/, "")}/storage/v1/object/${CFG.bucket}/${path}`;
  let error;
  for (let i = 0; i < 3; i++) {
    if (i) await new Promise(r => setTimeout(r, 1200 * i));
    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), 60000);
    try {
      const res = await fetch(url, {
        method: "POST", signal: stop.signal, body: blob,
        headers: { ...AUTH, "Content-Type": type },
      });
      if (res.ok) return;
      const text = await res.text();
      // An earlier try got through but its answer was lost.
      if (i > 0 && (res.status === 409 || /Duplicate|already exists/i.test(text))) return;
      error = new Error(`${res.status} ${text}`);
    } catch (e) { error = e; } finally { clearTimeout(timer); }
  }
  console.error("upload failed", path, error);
  throw error;
}
const uploadJson = (path, data) => upload(path, new Blob([JSON.stringify(data)], { type: "application/json" }), "application/json");

// ---------- how many people took part ----------
async function showCounts() {
  // Only two numbers come back. If they don't arrive, the page works without them.
  const box = document.getElementById("counts");
  try {
    let n = { people: 11, clips: 110 };    // demo numbers
    if (!DEMO) {
      const res = await fetch(`${CFG.supabaseUrl.replace(/\/+$/, "")}/rest/v1/rpc/study_counts`, {
        method: "POST", headers: { ...AUTH, "Content-Type": "application/json" }, body: "{}",
      });
      if (!res.ok) return;
      n = await res.json();
    }
    if (!(n.people > 0 && n.clips > 0)) return;
    box.querySelector("[data-clips]").textContent = n.clips;
    box.querySelector("[data-people]").textContent = n.people;
    box.hidden = false;
  } catch { /* the page works without the numbers */ }
}

// ---------- 1. consent ----------
function consentScreen() {
  show(`
    <h1>خمس دقايق من صوتك، لنعرف إذا الذكاء الاصطناعي بيفهم لهجتنا</h1>
    <p>أهلا، أنا إسماعيل الشوفي، مهندس ذكاء اصطناعي من سوريا. عم إعمل دراسة مفتوحة بتجاوب على سؤال واحد: إذا حجزت موعد بالصوت وحكيت شامي، بينحجز صح متل الفصحى؟</p>
    <section class="box counts" id="counts" hidden>
      <dl><div><dd data-clips></dd><dt>تسجيل وصلنا</dt></div><div><dd data-people></dd><dt>شخص شاركوا</dt></div></dl>
      <p>كل صوت جديد بيخلي النتيجة أدق.</p></section>
    <div class="box"><h2>شو رح تعمل</h2><ul>
      <li>رح تشوف 5 بطاقات، كل وحدة عليها موعد.</li>
      <li>بتسجّل كل بطاقة مرتين: مرة بالفصحى ومرة بلهجتك.</li>
      <li>الأسماء والأرقام على البطاقات مو حقيقية.</li></ul></div>
    <div class="box"><h2>شو بيصير بصوتك</h2><ul>
      <li>التسجيلات بتنحفظ بمكان خاص، وما منطلب اسمك.</li>
      <li>رح تمر على خدمات بتحوّل الصوت لنص، من شركات متل ElevenLabs و Microsoft و OpenAI و Google.</li>
      <li>رح ننشر النتائج كأرقام، وممكن ننشر أمثلة مكتوبة من الجمل.</li>
      <li>فيك توقف بأي وقت، وفيك تطلب حذف تسجيلاتك من هالصفحة نفسها، بدون ما تحكي مع حدا.</li></ul></div>
    <form class="box" id="f">
      <label class="check"><input type="checkbox" id="adult" required><span>عمري 18 سنة أو أكتر.</span></label>
      <label class="check"><input type="checkbox" id="agree" required><span>موافق تستخدموا تسجيلاتي بالدراسة.</span></label>
      <label class="check"><input type="checkbox" id="future"><span><b>اختياري:</b> موافق كمان تستخدموا تسجيلاتي بدراسات تانية بالمستقبل عن العربي والذكاء الاصطناعي.</span></label>
      <label class="check"><input type="checkbox" id="publish"><span><b>اختياري:</b> موافق كمان تنشروا تسجيلاتي للعموم ليستفيد منها باحثين تانيين. بعد النشر، ممكن تضل نسخ منها عند غيرنا.</span></label>
      <button class="wide" id="go" disabled>موافق، نبلّش</button>
    </form>
    <button class="link" id="del">شاركت قبل وبدك تحذف تسجيلاتك؟</button>`);
  document.getElementById("del").onclick = () => deleteScreen();
  showCounts();
  const f = document.getElementById("f");
  f.onchange = () => { f.go.disabled = !(f.adult.checked && f.agree.checked); };
  f.onsubmit = e => { e.preventDefault(); profileScreen(f.publish.checked, f.future.checked); };
}

// ---------- 2. profile ----------
function profileScreen(publish, future) {
  const opts = list => `<option value="">اختار</option>` + list.map(([v, t]) => `<option value="${v}">${t}</option>`).join("");
  show(`
    <h1>كم سؤال سريع عنك</h1>
    <p class="soft">بيساعدونا نعرف إذا النتيجة بتختلف بين الناس.</p>
    <form class="box" id="f">
      <label class="field"><span>بتحكي شامي (لهجة دمشق) بحياتك اليومية؟</span><select name="dialect" required>${opts([["damascus", "إي"], ["other", "لأ، لهجة تانية"]])}</select></label>
      <label class="field"><span>عمرك</span><select name="age" required>${opts([["18-29", "18–29"], ["30-44", "30–44"], ["45-59", "45–59"], ["60+", "60 أو أكتر"]])}</select></label>
      <label class="field"><span>الجنس</span><select name="gender" required>${opts([["female", "أنثى"], ["male", "ذكر"], ["na", "بفضّل ما جاوب"]])}</select></label>
      <button class="wide">كمّل عالبطاقات</button>
      <p class="msg bad" id="err" role="alert" hidden></p>
    </form>`);
  const f = document.getElementById("f");
  f.onsubmit = async e => {
    e.preventDefault();
    const btn = f.querySelector("button"), err = document.getElementById("err");
    btn.disabled = true; btn.textContent = "لحظة..."; err.hidden = true;
    // One card from each group. The style that comes first swaps on every card.
    const flip = Math.random() < 0.5 ? 0 : 1;
    const picked = shuffle(GROUPS.map(g => shuffle(cards.filter(c => c.group === g))[0].id));
    const plan = picked.map((card, i) => ({ card, order: (i + flip) % 2 ? ["fusha", "dialect"] : ["dialect", "fusha"] }));
    const next = {
      id: newId(), step: 0, plan, takes: {}, done: {}, finished: false,
      profile: { dialect: f.dialect.value, age: f.age.value, gender: f.gender.value },
    };
    try {
      await uploadJson(`${next.id}/profile.json`, {
        speaker: next.id, ...next.profile, consent: { adult: true, study: true, publish_audio: publish, future_studies: future, text_version: 2 },
        plan, started_at: new Date().toISOString(), browser: navigator.userAgent,
      });
      state = next; save(); cardScreen();
    } catch {
      err.textContent = "ما قدرنا نوصل للمخزن. تأكد من الإنترنت وجرّب مرة تانية."; err.hidden = false;
      btn.disabled = false; btn.textContent = "جرّب مرة تانية";
    }
  };
}

// ---------- 3. cards ----------
const LABEL = {
  fusha: { title: "بالفصحى", hint: "احكي بالفصحى متل ما بتطلع معك، مو لازم تكون مثالية." },
  dialect: { title: "بلهجتك اليومية", hint: "احكي متل ما بتحكي كل يوم عالتلفون." },
};
const ACTION = {
  book: { icon: "📅", title: "حجز موعد جديد", note: "ما عندك موعد، وبدك تحجز واحد.", when: "الموعد" },
  change: { icon: "🔁", title: "تغيير موعد", note: "عندك موعد محجوز، وبدك تنقله لوقت تاني.", when: "" },
  cancel: { icon: "❌", title: "إلغاء موعد", note: "عندك موعد محجوز، وما عاد بدك ياه.", when: "موعدك المحجوز" },
};

function slip(c) {
  const when = (d, t) => `${d}، <span class="num">${clock(t)}</span>`;
  const a = ACTION[c.action];
  const rows = [["الاسم", c.name], ["الخدمة", c.service]];
  if (c.action === "change") rows.push(["موعدك المحجوز", when(c.day, c.time)], ["الموعد الجديد", when(c.new_day, c.new_time)]);
  else rows.push([a.when, when(c.day, c.time)]);
  if (c.phone) rows.push(["الرقم", `<span class="num" dir="ltr">${c.phone.replace(/(\d{4})(\d{3})(\d{3})/, "$1 $2 $3")}</span>`]);
  return `<section class="slip ${c.action}"><header><h2><span aria-hidden="true">${a.icon}</span> ${a.title}</h2><p>${a.note}</p></header><dl>${rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl></section>`;
}

function cardScreen() {
  if (state.step >= state.plan.length) return finishScreen();
  const { card, order } = state.plan[state.step];
  const c = cards.find(x => x.id === card);
  show(`
    <div class="steps" aria-hidden="true">${state.plan.map((_, i) => `<i class="${i <= state.step ? "on" : ""}"></i>`).join("")}</div>
    <p class="soft">بطاقة ${state.step + 1} من ${state.plan.length}</p>
    <p><b>تخيّل إنك عم تتصل وعم تحكي مع الموظف.</b> سلّم، وقول شو بدك، واذكر كل المعلومات بكلامك إنت. خود وقتك إذا بدك تفكّر.</p>
    <p class="avoid"><b>لا تقرا البطاقة متل قائمة.</b> يعني مو هيك: "الاسم: فلان. الخدمة: كذا. اليوم: كذا."</p>
    ${slip(c)}
    ${order.map(s => `<section class="take ${s}" id="t-${s}"></section>`).join("")}
    <button class="wide" id="next">${state.step + 1 === state.plan.length ? "خلّصت" : "البطاقة الجاية"}</button>
    <p class="soft" style="margin:14px 0 0">رمزك: ${codeRow(state.id)}</p>
    <button class="link" id="del">بدي وقّف واحذف تسجيلاتي</button>`);
  document.getElementById("del").onclick = () => { if (active) return; stopMic(); deleteScreen(); };
  bindCopy(state.id);
  document.getElementById("next").onclick = () => {
    if (active) return;
    state.step++; save(); stopMic(); cardScreen();
  };
  order.forEach(s => takeIdle(s));
  refresh();
}

const keyOf = s => `${state.plan[state.step].card}_${s}`;
function refresh() {
  const { order } = state.plan[state.step];
  document.getElementById("next").disabled = !!active || !order.every(s => state.done[keyOf(s)]);
  order.forEach((s, i) => {
    const locked = i > 0 && !state.done[keyOf(order[0])];
    const el = document.getElementById(`t-${s}`);
    el.classList.toggle("locked", locked);
    el.querySelectorAll("button").forEach(b => { b.disabled = locked || (!!active && active !== s); });
  });
}

function takeIdle(s, note = "", bad = true) {
  const el = document.getElementById(`t-${s}`), done = state.done[keyOf(s)];
  el.innerHTML = `<h2>${LABEL[s].title}</h2><p class="soft" style="margin:0">${LABEL[s].hint}</p>
    ${done && !note ? `<p class="msg ok">انحفظ ✓</p>` : ""}
    ${note ? `<p class="msg ${bad ? "bad" : "ok"}" role="alert">${note}</p>` : ""}
    <div class="row"><button class="${done ? "ghost" : "main"}">${done ? "سجّل من جديد" : "ابدأ التسجيل"}</button></div>`;
  el.querySelector("button").onclick = () => record(s);
}

async function getMic() {
  if (stream && stream.getAudioTracks().some(t => t.readyState === "live")) return stream;
  if (!navigator.mediaDevices || !window.MediaRecorder) throw Object.assign(new Error("unsupported"), { name: "Unsupported" });
  // Keep the voice as it is: no echo or noise processing.
  stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true, channelCount: 1 } });
  return stream;
}
function stopMic() { if (stream) stream.getTracks().forEach(t => t.stop()); stream = null; }

async function record(s) {
  if (active) return;
  active = s; refresh();
  const el = document.getElementById(`t-${s}`);
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!audioCtx) audioCtx = new Ctx();
  audioCtx.resume();                       // must start inside the tap on iPhone
  let mic;
  try { mic = await getMic(); } catch (e) {
    active = null;
    takeIdle(s, e.name === "NotAllowedError" ? "المتصفح ما عنده إذن للميكروفون. اسمحله من إعدادات الصفحة، وبعدها جرّب مرة تانية."
      : e.name === "NotFoundError" ? "ما لقينا ميكروفون على هالجهاز."
      : e.name === "Unsupported" ? "هالمتصفح ما بيدعم التسجيل. افتح الرابط من Chrome أو Safari."
      : "ما قدرنا نشغّل الميكروفون. سكّر أي تطبيق عم يستخدمه وجرّب مرة تانية.");
    return refresh();
  }
  const mime = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"].find(m => MediaRecorder.isTypeSupported(m));
  const rec = new MediaRecorder(mic, mime ? { mimeType: mime, audioBitsPerSecond: 64000 } : {});
  const chunks = [], began = performance.now();
  let peak = 0, running = true;
  rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };

  el.innerHTML = `<h2>${LABEL[s].title}</h2><p class="msg" style="color:var(--rec)">عم نسجّل <span class="num" id="sec">0</span> ثانية</p>
    <div class="meter"><b id="bar"></b></div><div class="row"><button class="live">وقّف التسجيل</button></div>`;
  const stop = () => { if (rec.state !== "inactive") rec.stop(); };
  el.querySelector("button").onclick = stop;

  const source = audioCtx.createMediaStreamSource(mic), meter = audioCtx.createAnalyser();
  meter.fftSize = 1024; source.connect(meter);
  const buf = new Uint8Array(meter.fftSize), bar = document.getElementById("bar"), sec = document.getElementById("sec");
  const timer = setInterval(() => {
    meter.getByteTimeDomainData(buf);
    let top = 0; for (const v of buf) top = Math.max(top, Math.abs(v - 128) / 128);
    peak = Math.max(peak, top);
    bar.style.transform = `scaleX(${Math.min(1, top * 1.8)})`;
    const t = (performance.now() - began) / 1000;
    sec.textContent = Math.floor(t);
    if (t >= MAX_SECONDS) stop();
  }, 80);

  rec.onstop = () => {
    if (!running) return; running = false;
    clearInterval(timer); source.disconnect();
    const seconds = (performance.now() - began) / 1000;
    const type = (rec.mimeType || mime || "audio/webm").split(";")[0];
    review(s, new Blob(chunks, { type }), type, seconds, audioCtx.state === "running" ? peak : null);
  };
  rec.onerror = stop;
  mic.getAudioTracks()[0].onended = stop;
  rec.start();
}

function review(s, blob, type, seconds, peak) {
  const el = document.getElementById(`t-${s}`);
  if (seconds < MIN_SECONDS || !blob.size) { active = null; takeIdle(s, "التسجيل قصير كتير. جرّب مرة تانية."); return refresh(); }
  if (peak !== null && peak < QUIET_PEAK) { active = null; takeIdle(s, "ما سمعنا صوت. قرّب من الميكروفون وجرّب مرة تانية."); return refresh(); }
  const url = URL.createObjectURL(blob);
  el.innerHTML = `<h2>${LABEL[s].title}</h2><p class="soft" style="margin:0">اسمع التسجيل. إذا نسيت معلومة، عيده.</p>
    <audio controls src="${url}"></audio>
    <div class="row"><button class="main">احفظه</button><button class="ghost">عيد التسجيل</button></div>
    <p class="msg bad" role="alert" hidden></p>`;
  const [keep, again] = el.querySelectorAll("button"), msg = el.querySelector(".msg");
  again.onclick = () => { URL.revokeObjectURL(url); active = null; record(s); };
  keep.onclick = async () => {
    keep.disabled = again.disabled = true; keep.textContent = "عم ينحفظ..."; msg.hidden = true;
    const key = keyOf(s), take = (state.takes[key] || 0) + 1;
    const ext = { "audio/webm": "webm", "audio/mp4": "m4a", "audio/ogg": "ogg" }[type] || "webm";
    const file = `${key}_t${take}.${ext}`;
    try {
      await upload(`${state.id}/${file}`, blob, type);
      URL.revokeObjectURL(url);
      state.takes[key] = take; state.done[key] = { file, seconds: +seconds.toFixed(1), peak: peak === null ? null : +peak.toFixed(3) };
      save(); active = null; takeIdle(s); refresh();
    } catch {
      msg.textContent = "ما انحفظ. تأكد من الإنترنت واكبس مرة تانية، تسجيلك لسا موجود."; msg.hidden = false;
      keep.disabled = again.disabled = false; keep.textContent = "جرّب احفظه";
    }
  };
}

// ---------- 4. finish ----------
async function finishScreen() {
  stopMic();
  show(`<h1>شكراً، خلّصنا!</h1>
    <p>وصلوا تسجيلاتك. إذا بتعرف حدا ممكن يشارك، ابعتله الرابط.</p>
    <button class="wide" id="share">ابعت الرابط لحدا بيحكي شامي</button>
    <p class="msg ok" id="copied" role="status"></p>
    <div class="box"><h2>رمزك</h2><p>${codeRow(state.id)}</p>
    <p class="soft">احتفظ فيه. إذا غيّرت رأيك بعدين، فيك تحذف تسجيلاتك من هالرابط باستخدام الرمز.</p>
    <button class="ghost wide danger" id="del">احذف تسجيلاتي</button></div>
    <button class="ghost wide" id="again">شخص تاني بدو يسجّل من نفس الجهاز</button>`);
  bindCopy(state.id);
  document.getElementById("del").onclick = () => deleteScreen();
  document.getElementById("share").onclick = async () => {
    const url = location.origin + location.pathname;
    if (navigator.share) { try { await navigator.share({ title: document.title, url }); } catch { /* closed */ } return; }
    const note = document.getElementById("copied");
    try { await navigator.clipboard.writeText(url); note.textContent = "انتسخ الرابط ✓"; } catch { note.textContent = url; }
  };
  document.getElementById("again").onclick = () => { state = null; try { localStorage.removeItem(STORE); } catch { /* ignore */ } consentScreen(); };
  if (!state.finished) {
    const done = state;
    try {
      await uploadJson(`${done.id}/done.json`, { speaker: done.id, recordings: done.done, finished_at: new Date().toISOString() });
      done.finished = true; if (state === done) save();
    } catch { /* the recordings are already saved; this file is only a summary */ }
  }
}

// ---------- 5. delete ----------
function deleteScreen() {
  // Visitors can't delete files directly. This sends a request, and tools/delete_requests.py carries it out.
  const mine = state ? state.id : "";
  show(`<h1>حذف تسجيلاتك</h1>
    <p>رح نحذف كل تسجيلاتك من عنا خلال 3 أيام، وما منستخدمها بعدها. ما فيك ترجّعها بعد الطلب.</p>
    <p class="soft">إذا كنت وافقت على النشر وانتشرت التسجيلات قبل طلبك، ما فينا نحذف النسخ اللي نزّلها غيرنا.</p>
    <form class="box" id="f">
      <label class="field"><span>رمزك</span><input type="text" name="code" dir="ltr" autocomplete="off" autocapitalize="none" spellcheck="false" value="${mine}" ${mine ? "readonly" : ""} required></label>
      <button class="wide red">احذف تسجيلاتي</button>
      <p class="msg bad" id="err" role="alert" hidden></p>
    </form>
    <button class="ghost wide" id="back">رجوع</button>`);
  const f = document.getElementById("f"), err = document.getElementById("err"), btn = f.querySelector("button");
  document.getElementById("back").onclick = () => { if (state) cardScreen(); else consentScreen(); };
  f.onsubmit = async e => {
    e.preventDefault();
    const code = f.code.value.trim().toLowerCase();
    err.hidden = true;
    if (!/^s[a-z0-9]{10}$/.test(code)) { err.textContent = "الرمز مو صحيح. لازم يكون 11 حرف ورقم، وبيبدا بحرف s."; err.hidden = false; return; }
    btn.disabled = true; btn.textContent = "لحظة...";
    try {
      await uploadJson(`${code}/delete.json`, { speaker: code, requested_at: new Date().toISOString() });
      if (state && state.id === code) { state = null; try { localStorage.removeItem(STORE); } catch { /* ignore */ } }
      show(`<h1>وصل طلبك</h1><p>رح نحذف تسجيلات الرمز <b dir="ltr" class="num">${code}</b> خلال 3 أيام. ما في شي تاني لازم تعمله.</p>
        <p class="soft">شكراً لوقتك.</p>`);
    } catch {
      err.textContent = "ما وصل الطلب. تأكد من الإنترنت وجرّب مرة تانية."; err.hidden = false;
      btn.disabled = false; btn.textContent = "احذف تسجيلاتي";
    }
  };
}

// ---------- start ----------
window.addEventListener("beforeunload", e => { if (active) e.preventDefault(); });
fetch("cards.json").then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(list => {
  cards = list;
  if (state && state.plan && state.plan.every(p => cards.some(c => c.id === p.card))) cardScreen(); else consentScreen();
}).catch(() => show(`<h1>الصفحة ما حمّلت كلها</h1><p>تأكد من الإنترنت وحدّث الصفحة.</p>`));
