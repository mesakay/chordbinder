/* ChordBinder web app (runs against the local server started by `chordbinder web`). */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const DECADES = [1920, 1930, 1940, 1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020];
/* universal genres first, then regional ones; the value is the id the server understands */
const GENRES = ["rock", "pop", "folk", "blues", "jazz", "country", "soul", "reggae", "metal", "punk", "indie", "gospel",
  "balada", "bolero", "rock en español", "folklore", "tango", "cumbia", "cuarteto", "salsa", "ranchera", "trova",
  "bossa nova", "samba", "mpb", "fado", "flamenco", "chanson", "cantautori", "schlager"];
/* quick country chips depend on the language; every other country is in the "other country" list */
const QUICK_COUNTRIES = {
  es: ["AR", "UY", "CL", "MX", "ES", "CO", "CU", "PE", "US", "GB", "BR"],
  en: ["US", "GB", "IE", "CA", "AU", "NZ", "JM", "ES", "BR", "AR", "FR"],
  pt: ["BR", "PT", "AR", "UY", "US", "GB", "ES", "AO", "CV", "FR", "IT"],
  fr: ["FR", "BE", "CH", "CA", "SN", "US", "GB", "ES", "IT", "BR", "AR"],
  it: ["IT", "CH", "FR", "ES", "US", "GB", "BR", "AR", "DE", "IE", "PT"],
  de: ["DE", "AT", "CH", "GB", "US", "IE", "NL", "SE", "FR", "IT", "ES"],
};
const LEVEL_KEYS = ["beginner", "intermediate", "advanced"];
const levelName = (l) => (LEVEL_KEYS.includes(l) ? t("lvl." + l) : l);
const LATIN = { C: "Do", D: "Re", E: "Mi", F: "Fa", G: "Sol", A: "La", B: "Si" };

const state = {
  lang: "es", mode: "all", q: "", decade: null, genre: null, country: null, artistId: null, artistName: "",
  offset: 0, total: 0, song: null, job: null, level: "intermediate", notation: "Do",
  settings: {}, collectionSrc: "local", transpose: 0,
};

/* ------------------------------------------------------------------ utils */
async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let r;
  try { r = await fetch(path, opt); }
  catch { throw Object.assign(new Error(t("res.offline")), { offline: true }); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.message || data.error || r.statusText), { status: r.status, data });
  return data;
}
function toast(msg, ms = 3200) {
  const box = $("#toast");
  box.textContent = msg; box.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (box.hidden = true), ms);
}
function hue(s) { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
function tile(el, title, artist, year) {
  const h = hue(artist + title);
  el.style.background = `linear-gradient(135deg, hsl(${h} 45% 38%), hsl(${(h + 40) % 360} 50% 28%))`;
  const initials = (title || "?").replace(/[^\p{L}\p{N} ]/gu, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  el.innerHTML = `${esc(initials || "♪")}${year ? `<small>${esc(year)}</small>` : ""}`;
}
function chordName(c, notation) {
  if (notation === "C" || !c) return c;
  const m = /^([A-G])([#b]?)(.*)$/.exec(c);
  if (!m) return c;
  if (notation === "Do") return LATIN[m[1]] + m[2] + m[3];
  if (m[1] === "B" && !m[2]) return "H" + m[3];
  if (m[1] === "B" && m[2] === "b") return "B" + m[3];
  return c;
}
function noteText(n) {
  if (!n.startsWith("@")) return n;
  const [code, ...rest] = n.slice(1).split(":");
  if (!I18N.es["n." + code]) return null;
  const args = rest.join(":").split("|").map((a) => (a.startsWith("§kind:") ? t("kind." + a.slice(6)) : a));
  return t("n." + code, ...args);
}

/* ------------------------------------------------------------------ routing */
function show(view) {
  $("#view-search").hidden = view !== "search";
  $("#view-collection").hidden = view !== "collection";
  $$(".topbar nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  if (view === "collection") loadCollection();
}
window.addEventListener("hashchange", () => show(location.hash.startsWith("#/coleccion") ? "collection" : "search"));

/* ------------------------------------------------------------------ filters */
function chipButton(text, on, onclick, extra = "") {
  const b = document.createElement("button");
  b.type = "button"; b.className = "chip" + (on ? " on" : "") + (extra ? " " + extra : ""); b.textContent = text;
  b.onclick = onclick;
  return b;
}
function pickFilter(key, value) {
  state[key] = state[key] === value ? null : value;
  renderFilters(); runSearch();
}
/** Renders the three filter rows. Chips wrap (no sideways scrolling); the
 *  genre and country rows end with an "other…" control so any value works. */
function renderFilters() {
  const dec = $("#decades"); dec.innerHTML = "";
  for (const d of DECADES) dec.appendChild(chipButton(`${d}s`, state.decade === d, () => pickFilter("decade", d)));

  const gen = $("#genres"); gen.innerHTML = "";
  const shown = state.allGenres ? GENRES : GENRES.filter((g, i) => i < 12 || g === state.genre);
  for (const g of shown) gen.appendChild(chipButton(genreLabel(g), state.genre === g, () => pickFilter("genre", g)));
  if (shown.length < GENRES.length) {
    gen.appendChild(chipButton(`+${GENRES.length - shown.length}`, false, () => { state.allGenres = true; renderFilters(); }, "ghost more-chip"));
  }
  if (state.genre && !GENRES.includes(state.genre)) {
    gen.appendChild(chipButton(`${state.genre} ✕`, true, () => pickFilter("genre", state.genre)));
  }
  gen.appendChild(otherInput());

  const cty = $("#countries"); cty.innerHTML = "";
  const quick = QUICK_COUNTRIES[state.lang] || QUICK_COUNTRIES.es;
  for (const c of quick) cty.appendChild(chipButton(countryName(c), state.country === c, () => pickFilter("country", c)));
  if (state.country && !quick.includes(state.country)) {
    cty.appendChild(chipButton(`${countryName(state.country)} ✕`, true, () => pickFilter("country", state.country)));
  }
  cty.appendChild(countrySelect(quick));
}
function otherInput() {
  const wrap = document.createElement("span"); wrap.className = "chip-other";
  const b = chipButton(t("f.otherGenre"), false, () => {
    b.hidden = true; inp.hidden = false; inp.focus();
  }, "ghost");
  const inp = document.createElement("input");
  inp.type = "text"; inp.className = "chip-input"; inp.placeholder = t("f.otherGenrePh"); inp.hidden = true; inp.maxLength = 40;
  inp.onkeydown = (e) => {
    if (e.key === "Enter") { e.preventDefault(); const v = inp.value.trim().toLowerCase(); if (v) { state.genre = v; renderFilters(); runSearch(); } }
    if (e.key === "Escape") { inp.hidden = true; b.hidden = false; }
  };
  inp.onblur = () => { if (!inp.value.trim()) { inp.hidden = true; b.hidden = false; } };
  wrap.append(b, inp);
  return wrap;
}
function countrySelect(quick) {
  const sel = document.createElement("select");
  sel.className = "chip chip-select"; sel.setAttribute("aria-label", t("f.otherCountry"));
  const names = ISO_COUNTRIES.filter((c) => !quick.includes(c)).map((c) => [c, countryName(c)])
    .sort((a, b) => a[1].localeCompare(b[1], LOCALES[state.lang]));
  sel.innerHTML = `<option value="">${esc(t("f.otherCountry"))}</option>` + names.map(([c, n]) => `<option value="${c}">${esc(n)}</option>`).join("");
  sel.onchange = () => { if (sel.value) { state.country = sel.value; renderFilters(); runSearch(); } };
  return sel;
}

$$("#search-form .mode button").forEach((b) => (b.onclick = () => {
  $$("#search-form .mode button").forEach((x) => x.classList.remove("on"));
  b.classList.add("on"); state.mode = b.dataset.mode;
  $("#q").dataset.i18nPh = "ph." + state.mode; $("#q").placeholder = t("ph." + state.mode);
  $("#q").focus();
}));
$("#search-form").onsubmit = (e) => { e.preventDefault(); state.q = $("#q").value.trim(); state.artistId = null; runSearch(); };
$("#clear").onclick = () => {
  Object.assign(state, { q: "", decade: null, genre: null, country: null, artistId: null });
  $("#q").value = ""; renderFilters(); renderEmptyState();
};
$("#more").onclick = () => runSearch(state.offset + 40);

function renderEmptyState() {
  $("#results").innerHTML = ""; $("#artist-results").innerHTML = "";
  $("#results-title").hidden = true; $("#clear").hidden = true; $("#more").hidden = true; $("#empty").hidden = true;
  $("#welcome").hidden = false;
}

/* ------------------------------------------------------------------ search */
let searchSeq = 0;      // only the latest search may paint the page (chips can be clicked quickly)
async function runSearch(offset = 0) {
  const hasFilter = state.q || state.decade || state.genre || state.country || state.artistId;
  const seq = ++searchSeq;
  if (!hasFilter) return renderEmptyState();
  $("#welcome").hidden = true; $("#clear").hidden = false; $("#empty").hidden = true;
  if (offset === 0) { $("#results").innerHTML = skeleton(8); $("#artist-results").innerHTML = ""; }
  clearTimeout(runSearch._slow);
  runSearch._slow = setTimeout(() => {           // MusicBrainz can be slow: say so instead of looking stuck
    if (seq === searchSeq && $("#results .card[style]")) { $("#empty").hidden = false; $("#empty").textContent = t("res.wait"); }
  }, 4000);
  const p = new URLSearchParams();
  if (state.artistId) p.set("artist_id", state.artistId);
  else if (state.q) p.set({ all: "q", title: "title", artist: "artist" }[state.mode], state.q);
  if (state.decade) p.set("decade", state.decade);
  if (state.genre) p.set("genre", state.genre);
  if (state.country) p.set("country", state.country);
  p.set("offset", offset);
  try {
    const url = "/api/search?" + p;
    const songsP = api(url).catch(async (e) => {       // the song database was slow: try once more
      if (e.offline || seq !== searchSeq) throw e;
      await sleep(1500);
      return api(url);
    });
    const artistsP = offset === 0 && state.q && state.mode !== "title" && !state.artistId
      ? api("/api/artists?q=" + encodeURIComponent(state.q)).catch(() => null) : null;
    const [songs, artists] = await Promise.all([songsP, artistsP]);
    if (seq !== searchSeq) return;
    clearTimeout(runSearch._slow); $("#empty").hidden = true;
    state.offset = offset; state.total = songs.total; state.relaxed = songs.relaxed || [];
    if (artists) renderArtists(artists.items.filter((a) => a.score >= 80).slice(0, state.mode === "artist" ? 8 : 4));
    renderSongs(songs.items, offset > 0);
  } catch (err) {
    if (seq !== searchSeq) return;
    clearTimeout(runSearch._slow);
    $("#results").innerHTML = ""; $("#results-title").hidden = true; $("#more").hidden = true;
    if ($("#relaxed-note")) $("#relaxed-note").hidden = true;
    $("#empty").hidden = false;
    $("#empty").textContent = err.offline ? t("res.offline") : err.status === 502 ? t("res.slow") : t("res.error", err.message);
  }
}
function skeleton(n) { return Array.from({ length: n }, () => '<div class="card" style="opacity:.45;height:94px"></div>').join(""); }

function renderArtists(list) {
  const el = $("#artist-results");
  el.innerHTML = "";
  for (const a of list) {
    const d = document.createElement("div");
    d.className = "artist-card";
    const years = a.begin ? `${a.begin}${a.end ? "–" + a.end : ""}` : "";
    d.innerHTML = `<h3>${esc(a.name)}</h3><p>${esc([a.type === "Group" || a.type === "Person" ? t("artist." + a.type) : a.type, a.country ? countryName(a.country) : "", years].filter(Boolean).join(" · "))}</p>
      <p>${a.tags.map((tag) => `<span class="badge">${esc(tag)}</span>`).join("")}${a.disambiguation ? `<br><em>${esc(a.disambiguation)}</em>` : ""}</p>`;
    d.onclick = () => { state.artistId = a.id; state.artistName = a.name; runSearch(); };
    el.appendChild(d);
  }
}

function renderSongs(items, append) {
  const grid = $("#results");
  if (!append) grid.innerHTML = "";
  const title = $("#results-title");
  title.hidden = false;
  title.textContent = state.artistId ? t("res.of", state.artistName) : t("res.count", state.total.toLocaleString(LOCALES[state.lang]));
  if (!append) {
    let note = $("#relaxed-note");
    if (!note) { note = document.createElement("p"); note.id = "relaxed-note"; note.className = "relaxed-note"; grid.before(note); }
    const r = (state.relaxed || []).map((k) => t("relax." + k));
    note.hidden = !r.length || !items.length;
    note.textContent = r.length ? t("relax.msg", listText(r)) : "";
  }
  if (!items.length && !append) {
    $("#empty").hidden = false;
    $("#empty").textContent = t("res.empty");
  }
  for (const s of items) grid.appendChild(songCard(s));
  $("#more").hidden = state.offset + 40 >= state.total;
}

function songCard(s) {
  const c = document.createElement("div");
  c.className = "card";
  c.tabIndex = 0;
  const tl = document.createElement("div"); tl.className = "tile"; tile(tl, s.title, s.artist, s.year);
  const version = s.version && s.version !== "studio" ? `<span class="badge ${esc(s.version)}">${esc(t("v." + s.version))}</span>` : "";
  const info = document.createElement("div"); info.className = "info";
  info.innerHTML = `<h3 title="${esc(s.title)}">${esc(s.title)}</h3><p class="artist">${esc(s.artist)}</p>
    <p class="meta">${version}${esc([s.album, s.year].filter(Boolean).join(" · "))}</p>`;
  c.append(tl, info);
  c.onclick = () => openSong(s);
  c.onkeydown = (e) => { if (e.key === "Enter") openSong(s); };
  return c;
}

/* ------------------------------------------------------------------ drawer */
function openDrawer() { $("#drawer").classList.add("open"); $("#drawer").setAttribute("aria-hidden", "false"); $("#scrim").hidden = false; }
function closeDrawer() { $("#drawer").classList.remove("open"); $("#drawer").setAttribute("aria-hidden", "true"); $("#scrim").hidden = true; }
$("#close-drawer").onclick = closeDrawer; $("#scrim").onclick = closeDrawer;
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

function openSong(s) {
  state.song = s; state.job = null; state.transpose = 0;
  tile($("#d-tile"), s.title, s.artist, s.year);
  $("#d-title").textContent = s.title;
  $("#d-artist").textContent = s.artist;
  $("#d-meta").textContent = [s.album, s.year, s.version && s.version !== "studio" ? t("v." + s.version) : "", (s.tags || []).join(", ")].filter(Boolean).join(" · ");
  $("#options").hidden = false; $("#result").hidden = true; $("#failure").hidden = true; $("#working").hidden = true;
  $("#own-url").value = ""; $("#own-text").value = "";
  openDrawer();
}

function segmented(el, key, onChange) {
  $$("button", el).forEach((b) => (b.onclick = () => {
    $$("button", el).forEach((x) => x.classList.remove("on"));
    b.classList.add("on"); state[key] = b.dataset.v; if (onChange) onChange();
  }));
}
function setSegment(el, v) { $$("button", el).forEach((b) => b.classList.toggle("on", b.dataset.v === v)); }
segmented($("#level"), "level");
segmented($("#notation"), "notation");
segmented($("#r-level"), "level", () => rerender());
segmented($("#r-notation"), "notation", () => rerender());
$$(".transpose button").forEach((b) => (b.onclick = () => { state.transpose += Number(b.dataset.t); rerender(); }));

const SOURCE_NAMES = { cifras: "cifras.com.br", lacuerda: "LaCuerda", guitartabs: "guitartabs.cc", guitaretab: "guitaretab.com",
  cifraclub: "Cifra Club", lrclib: "LRCLIB (letras)", acordesweb: "AcordesWeb", chordsandtabs: "chords-and-tabs.net", lyricsovh: "lyrics.ovh" };
const srcName = (e) => SOURCE_NAMES[e.source] || e.label || e.source;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function logEvent(ev, log, counters) {
  const last = log.lastElementChild;
  const li = document.createElement("li");
  if (ev.type === "try") {
    counters.tries++;
    const variant = ev.title !== state.song.title.replace(/\s*\(.*?\)\s*$/, "") ? t("log.as", ev.title) : "";
    li.className = "try"; li.textContent = t("log.try", srcName(ev), variant);
    log.appendChild(li);
  } else if (ev.type === "hit" || ev.type === "miss") {
    if (last && last.className === "try") last.remove();
    const why = I18N.es["log." + ev.status] ? t("log." + ev.status) : ev.status;
    if (ev.type === "hit") { counters.hits += ev.chords ? 1 : 0; li.className = "hit"; li.textContent = t(ev.chords ? "log.chords" : "log.lyrics", srcName(ev)); }
    else { li.className = "miss"; li.textContent = `${srcName(ev)}: ${why}${counters.hits ? "" : t("log.keep")}`; }
    log.appendChild(li);
  } else if (ev.type === "stage") {
    li.className = "stage";
    li.textContent = t("log.stage");
    $("#working-msg").textContent = t("work.stage");
    log.appendChild(li);
  } else if (ev.type === "done" && ev.found) {
    li.className = "stage"; li.textContent = t("log.building"); log.appendChild(li);
  }
  while (log.children.length > 9) log.firstElementChild.remove();
}

$("#make").onclick = async () => {
  const s = state.song;
  $("#options").hidden = true; $("#failure").hidden = true; $("#working").hidden = false;
  $("#working-msg").textContent = t("work.start");
  const log = $("#hunt-log"); log.innerHTML = "";
  const counters = { tries: 0, hits: 0 };
  try {
    const url = $("#own-url").value.trim();
    const { find } = await api("/api/find", {
      title: s.title.replace(/\s*\((live|en vivo|acoustic|ac[uú]stico|remaster.*?)\)\s*$/i, ""), artist: s.artist,
      album: s.album, year: s.year, level: state.level, notation: state.notation,
      lang: state.lang, urls: url ? [url] : [], text: $("#own-text").value,
    });
    let since = 0, st;
    for (;;) {
      st = await api(`/api/find/${find}?since=${since}`);
      since = st.next;
      st.events.forEach((ev) => logEvent(ev, log, counters));
      if (st.state !== "running") break;
      await sleep(600);
    }
    if (st.status !== 200) throw Object.assign(new Error(st.result.message || "error"), { status: st.status, data: st.result });
    state.base = st.result; showResult(st.result);
  } catch (err) {
    $("#working").hidden = true;
    showFailure(err);
  }
};

function showFailure(err) {
  const f = $("#failure");
  const attempts = (err.data && err.data.attempts) || [];
  const why = (st) => (st === "ok" ? t("fail.ok") : I18N.es["fail." + st] ? t("fail." + st) : st);
  const query = t("fail.query", state.song.title, state.song.artist);
  f.innerHTML = `<h3>${esc(t("fail.title"))}</h3>
    <p>${esc(t("fail.tried"))}</p>
    <ul>${attempts.map((a) => `<li><b>${esc(a.source)}</b>: ${esc(why(a.status))}</li>`).join("")}</ul>
    <p>${t("fail.help")}</p>
    <p><a class="btn" target="_blank" rel="noopener" href="https://www.google.com/search?q=${encodeURIComponent(query)}">${esc(t("fail.google", query))}</a></p>`;
  f.hidden = false; $("#options").hidden = false;
  $(".own-source").open = true;
}

function showResult(res) {
  state.job = res.job;
  $("#working").hidden = true; $("#options").hidden = true; $("#result").hidden = false;
  setSegment($("#r-level"), res.level); setSegment($("#r-notation"), res.notation);
  state.level = res.level; state.notation = res.notation;
  const meta = [
    res.key && `<span>${esc(t("meta.key"))} <b>${esc(chordName(res.key, res.notation))}</b></span>`,
    res.capo ? `<span>${esc(t("meta.capo"))} <b>${esc(t("meta.fret", res.capo))}</b></span>` : "",
    `<span>${esc(t("meta.level"))} <b>${esc(levelName(res.level))}</b></span>`,
    `<span><b>${res.chords.length}</b> ${esc(t("meta.chords"))}</span>`,
    `<span><b>${res.tabs}</b> ${esc(t(res.tabs === 1 ? "meta.riff" : "meta.riffs"))}</span>`,
    `<span><b>${res.pages}</b> ${esc(t("meta.pages"))}</span>`,
  ].filter(Boolean).join("");
  $("#r-meta").innerHTML = meta;
  $("#r-key").textContent = state.transpose ? `${state.transpose > 0 ? "+" : ""}${state.transpose} st` : t("tr.original");
  $("#pdf").src = res.pdf + "#view=FitH&toolbar=0";
  const dl = $("#download"); dl.href = res.pdf; dl.download = `${res.artist} - ${res.title} (${levelName(res.level)}).pdf`;
  const notes = res.notes.map(noteText).filter(Boolean);
  const attempts = (res.attempts || []).map((a) => `${a.source}: ${a.status === "ok" ? "✔" : a.status}`);
  $("#r-notes").innerHTML = [...notes, attempts.length ? t("notes.sources", attempts.join(" · ")) : ""]
    .filter(Boolean).map((n) => `<li>${esc(n)}</li>`).join("");
  $("#r-notes-wrap").hidden = !notes.length && !attempts.length;
}

async function rerender() {
  if (!state.base) return;
  try {
    const res = await api("/api/rerender", { job: state.base.job, level: state.level, notation: state.notation, transpose: state.transpose });
    res.attempts = state.base.attempts;
    showResult(res);
  } catch (err) { toast(t("toast.updateErr", err.message)); }
}

/* ------------------------------------------------------------------ print / save */
$("#print").onclick = () => {
  const fr = $("#printer");
  fr.onload = () => { try { fr.contentWindow.focus(); fr.contentWindow.print(); } catch { window.open(fr.src, "_blank"); } };
  fr.src = `/api/sheet/${state.job}.pdf`;
};
$("#save-local").onclick = async () => {
  try {
    const r = await api("/api/collection", { job: state.job });
    toast(t("toast.saved")); updateCount();
    return r;
  } catch (err) { toast(t("toast.saveErr", err.message)); }
};
$("#save-drive").onclick = async () => {
  const btn = $("#save-drive");
  if (!Drive.configured()) {
    toast(t("drive.need"), 5000);
    return $("#settings").showModal();
  }
  btn.disabled = true; btn.textContent = t("drive.uploading");
  try {
    const blob = await (await fetch(`/api/sheet/${state.job}.pdf`)).blob();
    const b = state.base;
    const file = await Drive.upload(blob, `${b.artist} - ${b.title} (${levelName(state.level)}, ${state.notation}).pdf`, {
      title: b.title, artist: b.artist, level: state.level, notation: state.notation, key: b.key || "",
    });
    toast(t("drive.saved"));
    if (file.webViewLink) window.open(file.webViewLink, "_blank", "noopener");
  } catch (err) { toast("Google Drive: " + err.message, 5000); }
  finally { btn.disabled = false; btn.textContent = t("save.drive"); }
};

/* ------------------------------------------------------------------ collection */
$$("#collection-tabs button").forEach((b) => (b.onclick = () => {
  $$("#collection-tabs button").forEach((x) => x.classList.remove("on"));
  b.classList.add("on"); state.collectionSrc = b.dataset.src; loadCollection();
}));
$("#collection-filter").oninput = () => filterCollection();

async function updateCount() {
  try {
    const c = await api("/api/collection");
    $("#count").hidden = !c.items.length; $("#count").textContent = c.items.length;
  } catch { /* ignore */ }
}

async function loadCollection() {
  const grid = $("#collection");
  grid.innerHTML = skeleton(4); $("#collection-empty").hidden = true; $("#drive-bar").hidden = true;
  if (state.collectionSrc === "local") {
    const c = await api("/api/collection");
    $("#collection-where").textContent = t("col.where", c.folder);
    renderCollection(c.items.map((i) => ({ ...i, pdf: `/api/collection/${i.id}.pdf`, src: "local" })));
    return;
  }
  $("#collection-where").textContent = t("col.driveWhere");
  const bar = $("#drive-bar");
  bar.hidden = false;
  if (!Drive.configured()) {
    grid.innerHTML = "";
    bar.innerHTML = `<span>${esc(t("col.driveNeed"))}</span><button class="btn small" id="go-settings">${esc(t("col.openSettings"))}</button>`;
    $("#go-settings").onclick = () => $("#settings").showModal();
    return;
  }
  bar.innerHTML = `<span>${esc(t("col.connected"))}</span><a class="btn small" href="https://drive.google.com/drive/search?q=ChordBinder" target="_blank" rel="noopener">${esc(t("col.openDrive"))}</a>`;
  try {
    const files = await Drive.list();
    renderCollection(files.map((f) => ({
      id: f.id, title: f.appProperties?.title || f.name.replace(/\.pdf$/i, ""), artist: f.appProperties?.artist || "",
      level: f.appProperties?.level, notation: f.appProperties?.notation, key: f.appProperties?.key,
      added: (f.createdTime || "").slice(0, 10), pdf: f.webViewLink, src: "drive",
    })));
  } catch (err) { grid.innerHTML = ""; bar.innerHTML = `<span>Google Drive: ${esc(err.message)}</span>`; }
}

function renderCollection(items) {
  state.collectionItems = items;
  filterCollection();
}
function filterCollection() {
  const q = $("#collection-filter").value.toLowerCase();
  const grid = $("#collection");
  const items = (state.collectionItems || []).filter((i) => !q || `${i.title} ${i.artist}`.toLowerCase().includes(q));
  grid.innerHTML = "";
  $("#collection-empty").hidden = items.length > 0;
  $("#collection-empty").textContent = (state.collectionItems || []).length
    ? t("col.noMatch") : t("col.none");
  for (const i of items.sort((a, b) => (b.added || "").localeCompare(a.added || ""))) {
    const c = document.createElement("div");
    c.className = "card saved";
    const tl = document.createElement("div"); tl.className = "tile"; tile(tl, i.title, i.artist, "");
    const info = document.createElement("div"); info.className = "info";
    info.innerHTML = `<h3>${esc(i.title)}</h3><p class="artist">${esc(i.artist)}</p>
      <p class="meta">${i.level ? `<span class="badge">${esc(levelName(i.level))}</span>` : ""}${i.notation ? `<span class="badge">${esc(i.notation)}</span>` : ""}${esc(i.added || "")}</p>`;
    const actions = document.createElement("div"); actions.className = "row-actions";
    actions.innerHTML = `<a class="icon-btn" title="${esc(t("col.open"))}" href="${esc(i.pdf)}" target="_blank" rel="noopener">📄</a>`;
    if (i.src === "local") {
      const pr = document.createElement("button"); pr.className = "icon-btn"; pr.title = t("col.print"); pr.textContent = "🖨";
      pr.onclick = () => { const fr = $("#printer"); fr.onload = () => fr.contentWindow.print(); fr.src = i.pdf; };
      const ed = document.createElement("button"); ed.className = "icon-btn"; ed.title = t("col.edit"); ed.textContent = "🎚";
      ed.onclick = async () => {
        const res = await api(`/api/collection/${i.id}/open`, {});
        state.song = { title: i.title, artist: i.artist, year: i.year }; state.base = res; state.transpose = 0;
        tile($("#d-tile"), i.title, i.artist, ""); $("#d-title").textContent = i.title; $("#d-artist").textContent = i.artist;
        $("#d-meta").textContent = t("col.from"); $("#failure").hidden = true; openDrawer(); showResult(res);
      };
      const del = document.createElement("button"); del.className = "icon-btn"; del.title = t("col.remove"); del.textContent = "🗑";
      del.onclick = async () => {
        if (!confirm(t("col.removeQ", i.title))) return;
        await api(`/api/collection/${i.id}/delete`, {}); loadCollection(); updateCount();
      };
      actions.append(pr, ed, del);
    } else {
      const del = document.createElement("button"); del.className = "icon-btn"; del.title = t("col.trash"); del.textContent = "🗑";
      del.onclick = async () => {
        if (!confirm(t("col.trashQ", i.title))) return;
        await Drive.trash(i.id); loadCollection();
      };
      actions.append(del);
    }
    c.append(tl, info, actions);
    grid.appendChild(c);
  }
}

/* ------------------------------------------------------------------ settings */
const DEFAULT_NOTATION = { es: "Do", pt: "Do", it: "Do", fr: "Do", de: "H", en: "C" };
$("#open-settings").onclick = () => { $("#s-lang").value = state.lang; $("#settings").showModal(); };
async function loadSettings() {
  const s = await api("/api/settings");
  state.settings = s;
  if ($("#app-version")) $("#app-version").textContent = s.version ? "v" + s.version : "";
  $("#s-folder").value = s.collection_dir || ""; $("#s-folder").placeholder = s.collection_path || t("s.folderPh");
  $("#s-client").value = s.google_client_id || ""; $("#s-lang").value = state.lang; $("#s-notation").value = s.notation || "";
  renderDrives();
  state.notation = s.notation || DEFAULT_NOTATION[state.lang] || "C";
  setSegment($("#notation"), state.notation);
  Drive.init(s.google_client_id);
  return s;
}
function renderDrives() {
  const drives = state.settings.drive_folders || [];
  $("#s-drives").innerHTML = drives.length
    ? esc(t("s.drivesFound")) + drives.map((d) => `<button type="button" class="btn small" data-d="${esc(d)}">${esc(t("s.use", d))}</button>`).join("")
    : esc(t("s.drivesHint"));
  $$("#s-drives button").forEach((b) => (b.onclick = () => ($("#s-folder").value = b.dataset.d + (b.dataset.d.includes("\\") ? "\\" : "/") + "ChordBinder")));
}
$("#s-save").onclick = async (e) => {
  e.preventDefault();
  try {
    const lang = $("#s-lang").value;
    await api("/api/settings", { collection_dir: $("#s-folder").value, google_client_id: $("#s-client").value,
      lang, notation: $("#s-notation").value });
    $("#settings").close();
    localStorage.setItem("cb.lang", lang); useLang(lang);
    await loadSettings(); toast(t("s.saved")); updateCount();
  } catch (err) { toast(t("toast.saveErr", err.message)); }
};

/* ------------------------------------------------------------------ language */
/** Switches the whole interface (and the default notation) to `code`. */
function useLang(code) {
  state.lang = I18N[code] ? code : "es";
  setLang(state.lang);
  $("#lang-code").textContent = state.lang.toUpperCase();
  if (!state.settings.notation) { state.notation = DEFAULT_NOTATION[state.lang] || "C"; setSegment($("#notation"), state.notation); }
  if (!$("#working").hidden) $("#working-msg").textContent = t("work.start");
  if (state.settings.version) renderDrives();
  renderFilters();
  if (!$("#result").hidden && state.base) showResult(state.base);
  if (!$("#view-collection").hidden && state.collectionItems) filterCollection();
  if (!$("#results").hidden && $("#results").children.length) runSearch();
}

function browserLang() {
  for (const l of navigator.languages || [navigator.language || "es"]) {
    const c = String(l).slice(0, 2).toLowerCase();
    if (I18N[c]) return c;
  }
  return "es";
}

/** The language screen: one big button per language, the heading cycles
 *  through the six languages until the user picks one. */
function showLangPicker() {
  return new Promise((resolve) => {
    const box = $("#langpick"), opts = $("#lang-options");
    const current = localStorage.getItem("cb.lang") || state.settings.lang || browserLang();
    opts.innerHTML = "";
    for (const L of LANGS) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "lang-option" + (L.code === current ? " current" : ""); b.lang = L.code;
      b.innerHTML = `<span class="lang-hello">${esc(L.hello)}</span><b>${esc(L.name)}</b>`;
      b.onclick = () => {
        clearInterval(cycle);
        if ($("#lang-remember").checked) localStorage.setItem("cb.ask", "no"); else localStorage.removeItem("cb.ask");
        localStorage.setItem("cb.lang", L.code);
        api("/api/settings", { lang: L.code }).catch(() => {});
        state.settings.lang = L.code;
        useLang(L.code);
        box.classList.add("leaving");
        setTimeout(() => { box.hidden = true; box.classList.remove("leaving"); resolve(L.code); }, 280);
      };
      opts.appendChild(b);
    }
    $("#lang-remember").checked = localStorage.getItem("cb.ask") === "no";
    let i = Math.max(0, LANGS.findIndex((l) => l.code === current));
    const paint = () => {
      const code = LANGS[i % LANGS.length].code;
      $("#langpick-title").textContent = I18N[code]["lang.title"]; $("#langpick-title").lang = code;
      $("#langpick-sub").textContent = LANGS.filter((l) => l.code !== code).slice(0, 3).map((l) => I18N[l.code]["lang.title"]).join(" · ");
      $("#lang-remember").nextElementSibling.textContent = I18N[code]["lang.remember"];
    };
    paint();
    const cycle = setInterval(() => { i++; paint(); }, 1800);
    box.hidden = false;
    setTimeout(() => (opts.querySelector(".current") || opts.firstElementChild).focus(), 50);
  });
}
$("#open-lang").onclick = () => showLangPicker();

/* ------------------------------------------------------------------ start */
const sleepMin = (ms) => new Promise((r) => setTimeout(r, ms));
async function boot() {
  const stored = localStorage.getItem("cb.lang");
  useLang(stored || browserLang());
  const reduced = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const settings = loadSettings().catch(() => ({}));
  await Promise.all([settings, sleepMin(reduced ? 400 : 2200)]);
  if (!stored && state.settings.lang && I18N[state.settings.lang]) useLang(state.settings.lang);
  document.body.classList.remove("booting");
  $("#splash").classList.add("done");
  setTimeout(() => $("#splash").remove(), 600);
  if (!stored || localStorage.getItem("cb.ask") !== "no") await showLangPicker();
}
boot();
updateCount();
show(location.hash.startsWith("#/coleccion") ? "collection" : "search");
