// GharSetu AI — Round 2 deck generator (pptxgenjs).
// Run:  NODE_PATH=<dir with pptxgenjs, react, react-dom, react-icons, sharp, qrcode> node docs/deck/build_deck.js
// Output: docs/GharSetu_AI_R2.pptx
//
// Every figure here comes from the app's code or docs/BENCHMARK_RESULTS.json.
// Field findings appear ONLY if docs/deck/field.json exists (fill it from real calls).
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const QRCode = require("qrcode");
const fa = require("react-icons/fa6");

const ROOT = path.resolve(__dirname, "..", "..");
const OUT = path.join(ROOT, "docs", "GharSetu_AI_R2.pptx");
const SHOTS = path.join(ROOT, "docs", "screenshots");
const APPLY_THEME = process.env.PPTX_APPLY_THEME; // path to the pptx skill's scripts/apply_theme.js

// ---- fill these in when they exist; empty = the slot is left out, never faked ----
const CONFIG = {
  liveUrl: process.env.GS_LIVE_URL || "https://gharsetu-ai.onrender.com",
  videoUrl: process.env.GS_VIDEO_URL || "",
  repoUrl: process.env.GS_REPO_URL || "https://github.com/MG782469/gharsetu-ai",
  gnaniLive: process.env.GS_GNANI_LIVE !== "0",  // live on Render since 12 Dec 2026
  whatsappLive: process.env.GS_WHATSAPP_LIVE === "1",
};
const FIELD_FILE = path.join(__dirname, "field.json");
const FIELD = fs.existsSync(FIELD_FILE) ? JSON.parse(fs.readFileSync(FIELD_FILE, "utf8")) : null;

const UNIT = JSON.parse(fs.readFileSync(path.join(ROOT, "docs", "UNIT_COST.json"), "utf8"));
const BENCH = JSON.parse(fs.readFileSync(path.join(ROOT, "docs", "BENCHMARK_RESULTS.json"), "utf8"));

const THEME = {
  name: "GharSetu Sunset",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "2B1416", lt1: "FFFFFF", dk2: "7A1029", lt2: "FBF1E6",
    accent1: "EE7D1E", accent2: "F6B93B", accent3: "C8264B", accent4: "0E6655",
    accent5: "F3E1CF", accent6: "4A0B1B", hlink: "0E6655", folHlink: "4A0B1B",
  },
};
const HEX = THEME.colors;
const W = 13.333, H = 7.5, M = 0.6;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "GharSetu AI — Round 2";
pres.author = "Team GharSetu (BIT Mesra)";
pres.subject = "Tech4Bharat PS 1.1 — working prototype";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

// ---------- assets ----------
const TMP = path.join(__dirname, ".build");
fs.mkdirSync(TMP, { recursive: true });

function sunsetSvg() {
  const w = 1920, h = 1080, hz = 760, sx = 1630, sy = 560, r = 300;
  let stripes = "";
  for (let i = 0; i < 6; i++) {
    const y = sy + 40 + i * 42, th = 6 + i * 3;
    stripes += `<rect x="${sx - r}" y="${y}" width="${2 * r}" height="${th}" fill="#6E0F25"/>`;
  }
  let grid = "";
  for (let i = 0; i < 9; i++) {
    const y = hz + Math.pow(i / 8, 1.7) * (h - hz);
    grid += `<line x1="0" y1="${y}" x2="${w}" y2="${y}" stroke="#F06A8A" stroke-opacity="0.28" stroke-width="2"/>`;
  }
  for (let i = -14; i <= 14; i++) {
    grid += `<line x1="${w / 2 + i * 40}" y1="${hz}" x2="${w / 2 + i * 190}" y2="${h}" stroke="#F06A8A" stroke-opacity="0.22" stroke-width="2"/>`;
  }
  const hx = sx, hy = hz;
  const house = `<polygon points="${hx - 95},${hy - 120} ${hx},${hy - 205} ${hx + 95},${hy - 120}" fill="#3A0714"/>
    <rect x="${hx - 75}" y="${hy - 122}" width="150" height="122" fill="#3A0714"/>
    <rect x="${hx - 50}" y="${hy - 95}" width="30" height="28" fill="#F6B93B"/>
    <rect x="${hx + 20}" y="${hy - 95}" width="30" height="28" fill="#F6B93B"/>
    <rect x="${hx - 16}" y="${hy - 55}" width="32" height="55" fill="#EE7D1E"/>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#5C0B1E"/><stop offset="0.7" stop-color="#8E1631"/><stop offset="1" stop-color="#A3203F"/>
    </linearGradient>
    <linearGradient id="sun" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#F9C74F"/><stop offset="0.55" stop-color="#F08A24"/><stop offset="1" stop-color="#D63A4A"/>
    </linearGradient>
    <clipPath id="above"><rect x="0" y="0" width="${w}" height="${hz}"/></clipPath>
  </defs>
  <rect width="${w}" height="${h}" fill="url(#sky)"/>
  <g clip-path="url(#above)"><circle cx="${sx}" cy="${sy}" r="${r}" fill="url(#sun)"/>${stripes}</g>
  <rect x="0" y="${hz}" width="${w}" height="${h - hz}" fill="#4A0B1B"/>
  ${grid}
  ${house}
  <rect x="0" y="0" width="${w}" height="10" fill="#EE7D1E"/>
</svg>`;
}

async function iconPng(name, hex) {
  const Icon = fa[name];
  if (!Icon) throw new Error("missing icon " + name);
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Icon, { color: "#" + hex, size: 256 }));
  const buf = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
const ICONS = {};
async function icon(name, hex) {
  const k = name + hex;
  if (!ICONS[k]) ICONS[k] = await iconPng(name, hex);
  return ICONS[k];
}

// ---------- helpers ----------
function shadow() { return { type: "outer", color: "4A0B1B", opacity: 0.14, blur: 6, offset: 2, angle: 90 }; }
function txt(slide, text, o) { slide.addText(text, { isTextBox: true, margin: 0, valign: "top", ...o }); }
function card(slide, x, y, w, h, fill, name, withShadow = true) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.1, fill: { color: fill }, line: { color: fill, width: 0 },
    shadow: withShadow ? shadow() : undefined, objectName: name,
  });
}
async function badge(slide, x, y, d, iconName, fill, iconHex, name) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: name + " circle" });
  const p = d * 0.27;
  slide.addImage({ data: await icon(iconName, iconHex), x: x + p, y: y + p, w: d - 2 * p, h: d - 2 * p, altText: name, objectName: name + " icon" });
}
function chip(slide, x, y, w, text, fill, color, name, h = 0.32, size = 11) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: h / 2, fill: { color: fill }, line: { color: fill, width: 0 }, objectName: name });
  txt(slide, text, { x, y, w, h, fontSize: size, bold: true, color, align: "center", valign: "middle", charSpacing: 1 });
}
function arrow(slide, x1, y1, x2, y2, color, name) {
  slide.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001, h: Math.abs(y2 - y1) || 0.001,
    flipH: x2 < x1, flipV: y2 < y1, line: { color, width: 2, endArrowType: "triangle" }, objectName: name });
}
async function qr(url) {
  return "image/png;base64," + (await QRCode.toBuffer(url, { margin: 1, width: 400, color: { dark: "#4A0B1BFF", light: "#FFFFFFFF" } })).toString("base64");
}
function inr(n) { return "₹" + Math.abs(n).toLocaleString("en-IN"); }

// ---------- layouts ----------
function defineLayouts(sunsetPath) {
  const footer = (color) => [
    { text: { text: "GharSetu AI · Round 2 prototype · all people and documents are synthetic",
      options: { x: M, y: 7.02, w: 8, h: 0.28, fontSize: 10, color, margin: 0 } } },
  ];
  pres.defineSlideMaster({
    title: "Title dark", background: { path: sunsetPath },
    objects: [{ placeholder: { options: { name: "title", type: "title", x: M, y: 1.05, w: 7.4, h: 1.1, fontSize: 60, bold: true, color: C.background1, margin: 0, valign: "top", align: "left" }, text: "" } }],
  });
  pres.defineSlideMaster({
    title: "Content light", background: { color: C.background2 },
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: M, y: 0.42, w: 9, h: 0.3, fontSize: 12, bold: true, color: C.accent3, charSpacing: 2, margin: 0, valign: "top" }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.72, w: W - 2 * M, h: 0.7, fontSize: 32, bold: true, color: C.text2, margin: 0, valign: "top", align: "left" }, text: "" } },
      ...footer(C.text2),
    ],
    slideNumber: { x: W - M - 0.5, y: 7.02, w: 0.5, h: 0.28, fontSize: 10, color: C.text2, align: "right" },
  });
  pres.defineSlideMaster({
    title: "Content dark", background: { color: C.accent6 },
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: M, y: 0.42, w: 9, h: 0.3, fontSize: 12, bold: true, color: C.accent2, charSpacing: 2, margin: 0, valign: "top" }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.72, w: W - 2 * M, h: 0.7, fontSize: 32, bold: true, color: C.background1, margin: 0, valign: "top", align: "left" }, text: "" } },
      ...footer(C.accent5),
    ],
    slideNumber: { x: W - M - 0.5, y: 7.02, w: 0.5, h: 0.28, fontSize: 10, color: C.accent5, align: "right" },
  });
}

function head(slide, kicker, title) {
  slide.addText(kicker, { placeholder: "kicker" });
  slide.addText(title, { placeholder: "title" });
}

// ---------- slides ----------
async function sTitle() {
  const s = pres.addSlide({ masterName: "Title dark", sectionTitle: "Opening" });
  chip(s, M, 0.55, 3.3, "THEME · REAL ESTATE AND LAND", HEX.accent2, HEX.accent6, "Theme chip");
  s.addText("GharSetu AI", { placeholder: "title" });
  txt(s, "Zameen se pakka ghar tak — bina atke.", { x: M, y: 2.2, w: 7.4, h: 0.5, fontSize: 24, bold: true, color: C.accent2 });
  txt(s, "From land to a pucca home, without getting stuck.", { x: M, y: 2.72, w: 7.4, h: 0.4, fontSize: 16, color: C.accent5 });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M, y: 3.35, w: 7.1, h: 1.05, rectRadius: 0.08, fill: { color: C.accent6, transparency: 25 }, line: { color: HEX.accent2, width: 1 }, objectName: "PS box" });
  txt(s, "PROBLEM STATEMENT 1.1 · AGENTIC AI TRACK", { x: M + 0.25, y: 3.47, w: 6.7, h: 0.28, fontSize: 11, bold: true, color: C.accent2, charSpacing: 2 });
  txt(s, "Rural families cannot turn land they own into a home", { x: M + 0.25, y: 3.78, w: 6.7, h: 0.5, fontSize: 18, bold: true, color: C.background1 });
  chip(s, M, 4.65, 2.75, "ROUND 2 · WORKING PROTOTYPE", HEX.accent4, "FFFFFF", "Round chip", 0.34, 11);
  chip(s, M + 2.9, 4.65, 2.05, "HINDI · VOICE-FIRST", HEX.accent6, HEX.accent2, "Voice chip", 0.34, 11);
  txt(s, "TEAM", { x: M, y: 5.35, w: 3, h: 0.25, fontSize: 11, bold: true, color: C.accent5, charSpacing: 2 });
  txt(s, "Manas Girdhar · Tejaswani", { x: M, y: 5.62, w: 3.6, h: 0.35, fontSize: 18, bold: true, color: C.background1 });
  txt(s, "COLLEGE", { x: M + 3.9, y: 5.35, w: 2, h: 0.25, fontSize: 11, bold: true, color: C.accent5, charSpacing: 2 });
  txt(s, "BIT Mesra", { x: M + 3.9, y: 5.62, w: 2.5, h: 0.35, fontSize: 18, bold: true, color: C.background1 });
  // the real chat screen, in a phone frame, in front of the sun
  const ph = 5.3, pw = ph * 396 / 880;
  card(s, 8.35 - 0.09, 1.0 - 0.09, pw + 0.18, ph + 0.18, "1A0A0E", "Phone frame");
  s.addImage({ path: path.join(SHOTS, "chat_passport.jpg"), x: 8.35, y: 1.0, w: pw, h: ph, altText: "GharSetu chat showing Ramesh's Housing Readiness Passport", objectName: "Chat screenshot" });
  if (CONFIG.liveUrl) {
    s.addImage({ data: await qr(CONFIG.liveUrl), x: M, y: 6.15, w: 0.75, h: 0.75, altText: "QR code to the live demo", objectName: "Live QR" });
    txt(s, [{ text: "Live demo  ", options: { bold: true, color: C.accent2 } }, { text: CONFIG.liveUrl, options: { color: C.background1, hyperlink: { url: CONFIG.liveUrl } } }],
      { x: M + 0.9, y: 6.35, w: 6.5, h: 0.35, fontSize: 14 });
  }
  s.addNotes("GharSetu AI is an agentic caseworker on WhatsApp, in Hindi, by text or voice. It takes a rural family from land they own to a pucca home and keeps following the case until the roof is up. Round 2: everything you see is a working prototype; government, bank and portal actions are simulated and labelled.");
}

async function sProblem() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "Problem" });
  head(s, "THE PROBLEM", "The land is owned. The home still doesn't get built");
  const walls = [
    ["FaFileSignature", "Kagaz · records", "Name on the land record differs from Aadhaar; families find out only after applying."],
    ["FaLandmark", "Yojana · rules", "Scheme rules are scattered and change by state and budget year; no one explains them plainly."],
    ["FaIndianRupeeSign", "Paisa · timing", "Instalments arrive after the stage that needs them; savings run out mid-build."],
    ["FaRoute", "Daftar · offices", "Repeated office visits and agent fees to move one file forward."],
  ];
  const gx = M, gy = 1.75, cw = 3.85, ch = 2.0, gap = 0.3;
  for (let i = 0; i < 4; i++) {
    const x = gx + (i % 2) * (cw + gap), y = gy + Math.floor(i / 2) * (ch + gap);
    card(s, x, y, cw, ch, "FFFFFF", "Wall " + (i + 1));
    await badge(s, x + 0.25, y + 0.25, 0.6, walls[i][0], HEX.accent3, "FFFFFF", walls[i][1]);
    txt(s, walls[i][1], { x: x + 1.0, y: y + 0.33, w: cw - 1.2, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
    txt(s, walls[i][2], { x: x + 0.25, y: y + 1.0, w: cw - 0.5, h: 0.9, fontSize: 14, color: C.text1 });
  }
  // stat card
  const sx = 8.95, sw = W - M - sx;
  card(s, sx, 1.75, sw, 4.3, HEX.dk2, "Cost of delay card");
  txt(s, "THE COST OF DELAY", { x: sx + 0.3, y: 1.98, w: sw - 0.6, h: 0.3, fontSize: 12, bold: true, color: C.accent2, charSpacing: 2 });
  txt(s, "Average PMAY-G house completion time", { x: sx + 0.3, y: 2.3, w: sw - 0.6, h: 0.3, fontSize: 13, color: C.accent5 });
  txt(s, [{ text: "367 days", options: { fontSize: 44, bold: true, color: C.accent2 } }, { text: "  Jharkhand", options: { fontSize: 14, bold: true, color: C.background1 } }],
    { x: sx + 0.3, y: 2.7, w: sw - 0.6, h: 0.8 });
  txt(s, [{ text: "297 days", options: { fontSize: 44, bold: true, color: C.background1 } }, { text: "  All-India", options: { fontSize: 14, bold: true, color: C.accent5 } }],
    { x: sx + 0.3, y: 3.55, w: sw - 0.6, h: 0.8 });
  txt(s, "+70 days, about 24% longer in Jharkhand. Delay is where families borrow, pay agents and stop building.",
    { x: sx + 0.3, y: 4.45, w: sw - 0.6, h: 0.85, fontSize: 14, color: C.background1 });
  txt(s, "Source: PRS Legislative Research / PMAY-G dashboard, Jan 2026 (as in our Round 1 deck). Shows completion time, not its causes.",
    { x: sx + 0.3, y: 5.35, w: sw - 0.6, h: 0.6, fontSize: 10, color: C.accent5 });
  // persona strip
  card(s, M, 6.2, W - 2 * M, 0.62, "FFFFFF", "Persona strip", false);
  txt(s, [
    { text: "Ramesh, Ranchi  ", options: { bold: true, color: C.text2 } },
    { text: "2 acres · ₹40,000 saved · kachcha house · Aadhaar “Ramesh Lal”, khatiyan “Ramesh Kumar”", options: { color: C.text1 } },
    { text: "   synthetic persona", options: { italic: true, color: C.accent3 } },
  ], { x: M + 0.25, y: 6.2, w: W - 2 * M - 0.5, h: 0.62, fontSize: 14, valign: "middle" });
  s.addNotes("Four walls stand between owned land and a built home: records, rules, money timing, offices. Delay is measurable: 367 days in Jharkhand vs 297 all-India. Ramesh is our synthetic persona; his name mismatch is the most common way a file comes back.");
}

async function sField() {
  if (!FIELD) return;
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "Problem" });
  head(s, "FIELD CALLS · " + (FIELD.when || ""), FIELD.title || "What we heard, and what we changed");
  txt(s, FIELD.spoke || "", { x: M, y: 1.6, w: W - 2 * M, h: 0.4, fontSize: 14, color: C.text1 });
  const rows = [[
    { text: "We heard", options: { bold: true, color: "FFFFFF", fill: { color: HEX.dk2 } } },
    { text: "n / N", options: { bold: true, color: "FFFFFF", fill: { color: HEX.dk2 }, align: "center" } },
    { text: "We changed in GharSetu", options: { bold: true, color: "FFFFFF", fill: { color: HEX.dk2 } } },
  ]];
  for (const r of FIELD.rows || []) rows.push([r.heard, { text: r.n, options: { align: "center", bold: true } }, r.changed]);
  s.addTable(rows, { x: M, y: 2.1, w: W - 2 * M, colW: [5.4, 1.1, W - 2 * M - 6.5], fontSize: 14, color: HEX.dk1, fill: { color: "FFFFFF" },
    border: { type: "solid", color: "EAD8C6", pt: 1 }, margin: 0.08, objectName: "Field table" });
  if ((FIELD.quotes || []).length) {
    txt(s, FIELD.quotes.map((q, i) => ({ text: "“" + q.text + "” — " + q.who, options: { italic: true, breakLine: i < FIELD.quotes.length - 1 } })),
      { x: M, y: 5.9, w: W - 2 * M, h: 0.9, fontSize: 14, color: C.text2 });
  }
  s.addNotes("Only from calls that happened. Counts are shown with their denominator.");
}

async function sRound1() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "What we built" });
  head(s, "ROUND 1 → ROUND 2", "Round 1 promised it. The prototype runs it");
  const LIVE = ["Running", HEX.accent4];
  const wa = CONFIG.whatsappLive ? LIVE : ["Meta at deploy", HEX.accent1];
  const rows = [
    ["LangGraph orchestrator, five agents", "Supervisor + 5 named agents in every trace; 14-task case plan with owners", LIVE],
    ["Blocker & Recovery agent ★", "Blocker → corrective task → dependents paused → re-plan with a diff", LIVE],
    ["OCR with Google Document AI", "Gemini vision reads Aadhaar, khatiyan, passbook, stage photos (10/11)", LIVE],
    ["Family approval before acting", "Approval bound to the case version; edits void it; receipts SIMULATED", LIVE],
    ["Housing Readiness Passport", "60% → 80% → 100% as checks clear; signed QR a bank can verify", LIVE],
    ["Hindi voice (Sarvam / Bhashini)", "Gnani Prisma hears voice notes (~5 s); Gnani Timbre speaks every reply back", LIVE],
    ["WhatsApp-first", "WhatsApp-look web chat (29 KB, offline queue) + Meta connector", wa],
  ];
  const hdr = (t, al) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HEX.dk2 }, align: al || "left" } });
  const data = [[hdr("Round 1 promise"), hdr("Running in the Round 2 prototype"), hdr("Status", "center")]];
  for (const [a, b, st] of rows) {
    data.push([{ text: a, options: { bold: true, color: HEX.dk2 } }, b, { text: st[0], options: { bold: true, color: st[1], align: "center" } }]);
  }
  s.addTable(data, { x: M, y: 1.7, w: W - 2 * M, colW: [3.35, 6.88, 1.9], fontSize: 14, color: HEX.dk1, fill: { color: "FFFFFF" },
    border: { type: "solid", color: "EAD8C6", pt: 1 }, margin: [0.07, 0.12, 0.07, 0.12], valign: "middle", rowH: 0.55, objectName: "Promise vs prototype table" });
  txt(s, [
    { text: "Changed on purpose: ", options: { bold: true, color: C.accent3 } },
    { text: "Gemini replaces Document AI + a separate LLM (one model reads, understands and phrases); Gnani (Indian-language speech in and out) replaces Sarvam / Bhashini; an in-app scheduler replaces Redis/Celery; Render + Supabase replace AWS for the prototype.", options: { color: C.text1 } },
  ], { x: M, y: 6.3, w: W - 2 * M, h: 0.55, fontSize: 13 });
  s.addNotes("Everything we promised in Round 1 now runs. Voice notes are heard by Gnani and every reply is spoken back by Gnani; the Meta WhatsApp test number switches on with its key. We changed three tools on purpose, listed at the bottom.");
}

async function sSolution() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "What we built" });
  head(s, "THE SOLUTION", "One agent, five jobs, one case that it never forgets");
  const steps = [
    ["FaMicrophone", "Samjhe", "Understands", "Hinglish or हिंदी लिपि, text or voice note. Reads every number back.", "“Maine ₹40,000 likha — sahi hai?”"],
    ["FaMagnifyingGlass", "Jaanche", "Screens", "Code applies PMAY-G and Jharkhand Abua Awas rules, with the source link.", "“PMAY-G: potential match · PIB, 3 Dec 2024”"],
    ["FaTriangleExclamation", "Pakde", "Catches", "Reads documents and finds the name mismatch before the family applies.", "“Naam alag hai — Panchayat ka kaam bana”"],
    ["FaCalculator", "Plan kare", "Plans", "Cost by stage, cash by stage; finds the gap and three ways through it.", "“Stage 3 par ₹35,000 kam padenge”"],
    ["FaUserCheck", "Poochhe", "Asks", "Nothing goes out without the family's “Haan” on the current version.", "“Aavedan bhejein? Haan / Nahi”"],
  ];
  const cw = 2.2, gap = (W - 2 * M - 5 * cw) / 4, y = 1.75, ch = 3.95;
  for (let i = 0; i < 5; i++) {
    const x = M + i * (cw + gap);
    card(s, x, y, cw, ch, "FFFFFF", "Step " + (i + 1));
    await badge(s, x + 0.2, y + 0.22, 0.62, steps[i][0], i === 2 ? HEX.accent3 : HEX.dk2, "FFFFFF", steps[i][1]);
    txt(s, String(i + 1).padStart(2, "0"), { x: x + cw - 0.75, y: y + 0.3, w: 0.55, h: 0.45, fontSize: 20, bold: true, color: C.accent2, align: "right" });
    txt(s, steps[i][1], { x: x + 0.2, y: y + 1.0, w: cw - 0.4, h: 0.42, fontSize: 20, bold: true, color: C.text2 });
    txt(s, steps[i][2], { x: x + 0.2, y: y + 1.4, w: cw - 0.4, h: 0.3, fontSize: 12, bold: true, color: C.accent3, charSpacing: 1 });
    txt(s, steps[i][3], { x: x + 0.2, y: y + 1.78, w: cw - 0.4, h: 1.25, fontSize: 14, color: C.text1 });
    txt(s, steps[i][4], { x: x + 0.2, y: y + 3.05, w: cw - 0.4, h: 0.75, fontSize: 13, italic: true, color: C.accent4 });
    if (i < 4) arrow(s, x + cw + 0.04, y + ch / 2, x + cw + gap - 0.04, y + ch / 2, HEX.accent1, "Step arrow " + (i + 1));
  }
  card(s, M, 5.95, W - 2 * M, 0.85, HEX.accent4, "Follow-up banner", false);
  await badge(s, M + 0.2, 6.07, 0.6, "FaClock", "FFFFFF", HEX.accent4, "Follow-ups");
  txt(s, [
    { text: "Then it keeps going for months, not one chat: ", options: { bold: true } },
    { text: "stage photos, instalment checks, office visits. “Kisht nahi aayi” re-plans the money; a stalled stage raises a blocker." },
  ], { x: M + 1.0, y: 5.95, w: W - 2 * M - 1.2, h: 0.85, fontSize: 15, color: C.background1, valign: "middle" });
  s.addNotes("Five jobs: understand, screen, catch problems, plan money, ask before acting. The difference from a chatbot is the bottom line: the case persists for months and the agent follows up on its own.");
}

async function sArchitecture() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "How it works" });
  head(s, "ARCHITECTURE", "AI reads and phrases. Tested code decides");
  const box = (x, y, w, h, fill, title, body, name, tc = "FFFFFF", bc = "FFFFFF") => {
    card(s, x, y, w, h, fill, name);
    txt(s, title, { x: x + 0.18, y: y + 0.14, w: w - 0.36, h: 0.32, fontSize: 15, bold: true, color: tc });
    if (body) txt(s, body, { x: x + 0.18, y: y + 0.5, w: w - 0.36, h: h - 0.6, fontSize: 13, color: bc });
  };
  // channels
  const chY = [1.75, 2.85, 3.95];
  const ch = [["WhatsApp", "Meta test number"], ["WhatsApp-look web chat", "29 KB · हिंदी लिपि · offline"], ["JanAI Café dashboard", "assisted mode for operators"]];
  for (let i = 0; i < 3; i++) box(M, chY[i], 2.55, 0.9, "FFFFFF", ch[i][0], ch[i][1], "Channel " + (i + 1), HEX.dk2, HEX.dk1);
  box(3.55, 1.75, 1.9, 3.1, HEX.accent6, "FastAPI", "consent first\nrate limits\nMeta signature\nphone hashed", "FastAPI box");
  for (let i = 0; i < 3; i++) arrow(s, M + 2.55, chY[i] + 0.45, 3.55, chY[i] + 0.45, HEX.accent1, "Channel arrow " + (i + 1));
  box(5.85, 1.75, 2.35, 3.1, HEX.dk2, "LangGraph turn graph", "1 understand (AI)\n2 route\n3 act (case service)\n4 phrase (AI)\n5 guard (code)", "LangGraph box");
  arrow(s, 5.45, 3.3, 5.85, 3.3, HEX.accent1, "FastAPI to graph");
  // AI side
  box(8.6, 1.75, W - M - 8.6, 1.55, HEX.accent4, "AI services (read and phrase only)",
    "Gemini 3.5 Flash-Lite (3.1 backup): understanding, document vision, Hindi phrasing, backup ear\nGnani Prisma (STT) + Timbre (TTS): voice in and out\nRAG over official notes (pgvector)", "AI box");
  box(8.6, 3.45, W - M - 8.6, 1.4, HEX.accent3, "CaseService (deterministic, tested)",
    "rules · names · photo check · cost · cash flow · task DAG + recovery · approvals · follow-ups · hash-chained log", "Case service box");
  arrow(s, 8.2, 2.6, 8.6, 2.6, HEX.accent1, "Graph to AI");
  arrow(s, 8.2, 4.25, 8.6, 4.25, HEX.accent1, "Graph to case service");
  box(8.6, 5.05, W - M - 8.6, 0.85, "FFFFFF", "Supabase Postgres + private Storage", "signed, expiring links · SQLite offline", "Storage box", HEX.dk2, HEX.dk1);
  arrow(s, 10.65, 4.85, 10.65, 5.05, HEX.accent1, "Case to storage");
  // guard callout
  card(s, M, 5.05, 7.6, 1.75, "FFFFFF", "Guard callout");
  await badge(s, M + 0.22, 5.25, 0.62, "FaShieldHalved", HEX.accent2, HEX.accent6, "Output guard");
  txt(s, "Output guard", { x: M + 1.05, y: 5.22, w: 6.3, h: 0.35, fontSize: 16, bold: true, color: C.text2 });
  txt(s, "A reply that adds a new number or a forbidden word (“eligible”, “sanctioned”, “pakka milega”) is thrown away and the deterministic draft is sent. No Gemini key? A rule-based Hindi parser takes over.",
    { x: M + 1.05, y: 5.6, w: 6.35, h: 1.1, fontSize: 14, color: C.text1 });
  s.addNotes("Three channels, one FastAPI app, one LangGraph turn graph. The AI only understands, reads documents and phrases. Eligibility screening, money, task status and approvals are plain tested code. A guard drops any AI reply that invents a number or uses a forbidden word.");
}

async function sLoop() {
  const s = pres.addSlide({ masterName: "Content dark", sectionTitle: "How it works" });
  head(s, "THE AGENTIC LOOP", "It plans, gets blocked, and re-plans by itself");
  const nodes = [
    ["FaBullseye", "Goal", "Pucca house, two rooms, for Ramesh's family"],
    ["FaSitemap", "Plan", "14 tasks with owners: family, Panchayat, circle office, mason, JanAI Café"],
    ["FaTriangleExclamation", "Blocker", "Aadhaar “Ramesh Lal” ≠ khatiyan “Ramesh Kumar”"],
    ["FaPause", "Recover", "Corrective task to the Panchayat; only dependent tasks pause, the rest continue"],
    ["FaRotate", "Re-plan", "Corrected record arrives → blocker clears → diff shown → approval asked again"],
    ["FaClock", "Follow up", "+30 days: “kisht nahi aayi” → money re-planned, stage paused"],
  ];
  const cw = 1.86, gap = (W - 2 * M - 6 * cw) / 5, y = 1.75, ch = 3.0;
  for (let i = 0; i < 6; i++) {
    const x = M + i * (cw + gap);
    const hot = i === 2;
    card(s, x, y, cw, ch, hot ? HEX.accent3 : HEX.dk2, "Loop node " + (i + 1));
    await badge(s, x + 0.18, y + 0.2, 0.56, nodes[i][0], hot ? "FFFFFF" : HEX.accent2, hot ? HEX.accent3 : HEX.accent6, nodes[i][1]);
    txt(s, nodes[i][1], { x: x + 0.18, y: y + 0.88, w: cw - 0.36, h: 0.4, fontSize: 18, bold: true, color: C.background1 });
    txt(s, nodes[i][2], { x: x + 0.18, y: y + 1.3, w: cw - 0.36, h: 1.6, fontSize: 13, color: C.accent5 });
    if (i < 5) arrow(s, x + cw + 0.02, y + ch / 2, x + cw + gap - 0.02, y + ch / 2, HEX.accent2, "Loop arrow " + (i + 1));
  }
  // passport progress
  const py = 5.15;
  txt(s, "Housing Readiness Passport (a checklist, not eligibility or approval)", { x: M, y: py, w: 8, h: 0.3, fontSize: 14, bold: true, color: C.accent2 });
  const bx = M, bw = 7.1, by = py + 0.55;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: bx, y: by, w: bw, h: 0.3, rectRadius: 0.15, fill: { color: C.text2 }, line: { color: HEX.dk2, width: 0 }, objectName: "Passport track" });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: bx, y: by, w: bw, h: 0.3, rectRadius: 0.15, fill: { color: C.accent2 }, line: { color: HEX.accent2, width: 0 }, objectName: "Passport fill" });
  const marks = [[0.6, "60%\nmismatch found"], [0.8, "80%\nrecord fixed"], [1.0, "100%\nready to apply"]];
  for (const [f, t] of marks) {
    const mx = bx + bw * f;
    s.addShape(pres.shapes.OVAL, { x: mx - 0.2, y: by - 0.05, w: 0.4, h: 0.4, fill: { color: C.background1 }, line: { color: HEX.accent1, width: 3 }, objectName: "Passport mark " + t });
    txt(s, t, { x: mx - 0.7, y: by + 0.42, w: 1.4, h: 0.55, fontSize: 12, bold: true, color: C.background1, align: "center" });
  }
  card(s, 8.65, py, W - M - 8.65, 1.6, HEX.dk2, "Fault card", false);
  txt(s, "Try to break it", { x: 8.85, y: py + 0.15, w: 3.8, h: 0.3, fontSize: 15, bold: true, color: C.accent2 });
  txt(s, "Dashboard fault buttons: name mismatch · office closed · instalment late · ⏩ +30 days. Each one makes the agent re-plan live.",
    { x: 8.85, y: py + 0.5, w: 3.7, h: 1.0, fontSize: 13, color: C.background1 });
  s.addNotes("This is the agentic core. The agent sets a goal, makes a 14-task plan with owners, hits a blocker, creates a corrective task, pauses only what depends on it, and re-plans when the fix arrives. It asks for approval again because the case changed. Judges can inject faults from the dashboard and watch it recover.");
}

async function sScreens() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "How it works" });
  head(s, "THE PROTOTYPE", "Two screens: the family's chat and the operator's desk");
  const ph = 4.55, pw = ph * 396 / 880, y = 1.7;
  card(s, M - 0.07, y - 0.07, pw + 0.14, ph + 0.14, "1A0A0E", "Phone frame");
  s.addImage({ path: path.join(SHOTS, "chat_passport.jpg"), x: M, y, w: pw, h: ph, altText: "Family chat with the readiness passport", objectName: "Chat screenshot" });
  txt(s, [{ text: "Family chat · /chat", options: { bold: true, color: C.text2, breakLine: true } }, { text: "Hindi, buttons, voice notes, passport", options: { color: C.text1 } }],
    { x: M - 0.07, y: y + ph + 0.15, w: 2.6, h: 0.6, fontSize: 12 });
  const dx = 3.35, dw = 5.75, dh = dw * 609 / 800;
  card(s, dx - 0.05, y - 0.05, dw + 0.1, dh + 0.1, "FFFFFF", "Dashboard frame");
  s.addImage({ path: path.join(SHOTS, "dashboard.jpg"), x: dx, y, w: dw, h: dh, altText: "JanAI Café operator dashboard with plan, cash table and audit log", objectName: "Dashboard screenshot" });
  txt(s, [{ text: "JanAI Café dashboard · /dashboard  ", options: { bold: true, color: C.text2 } }, { text: "task plan, cash table, approvals, audit trail, assisted mode", options: { color: C.text1 } }],
    { x: dx, y: y + dh + 0.15, w: dw, h: 0.55, fontSize: 12 });
  const fx = 9.5, fw = W - M - fx, fh = fw * 365 / 480;
  card(s, fx - 0.05, y - 0.05, fw + 0.1, fh + 0.1, "FFFFFF", "Fault frame");
  s.addImage({ path: path.join(SHOTS, "dashboard_fault.jpg"), x: fx, y, w: fw, h: fh, altText: "Fault injected: the plan re-routes and a toast appears", objectName: "Fault screenshot" });
  txt(s, [{ text: "Fault injected  ", options: { bold: true, color: C.text2 } }, { text: "plan re-routes, toast reaches the chat", options: { color: C.text1 } }],
    { x: fx, y: y + fh + 0.12, w: fw, h: 0.5, fontSize: 12 });
  const ly = y + fh + 0.85;
  card(s, fx, ly, fw, 6.75 - ly, HEX.accent4, "Try it card", false);
  const links = [{ text: "Try it", options: { bold: true, fontSize: 16, breakLine: true } }];
  if (CONFIG.liveUrl) links.push({ text: CONFIG.liveUrl, options: { hyperlink: { url: CONFIG.liveUrl }, breakLine: true } });
  links.push({ text: "/ — 60-second guided tour", options: { breakLine: true } }, { text: "/chat — be Ramesh", options: { breakLine: true } }, { text: "/dashboard — be the operator" });
  txt(s, links, { x: fx + 0.2, y: ly + 0.15, w: fw - 0.4, h: 6.75 - ly - 0.3, fontSize: 13, color: C.background1, paraSpaceAfter: 3 });
  s.addNotes("The family sees a WhatsApp-style chat on a cheap phone. The JanAI Café operator sees the whole case: plan, cash table, approvals, audit trail, and assisted mode for families who can't type.");
}

async function sMoney() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "How it works" });
  head(s, "MONEY, STAGE BY STAGE", "It finds the money gap before work stops");
  // numbers from app/domain/cost.py + cashflow.py for the Ramesh case
  const savings = 40000, costs = [30000, 35000, 30000, 25000, 35000], inflows = [0, 0, 20000, 40000, 60000];
  let bal = savings; const balances = costs.map((c, i) => (bal = bal + inflows[i] - c));
  const labels = ["1 Neev", "2 Plinth", "3 Deewar", "4 Chhat", "5 Finishing"];
  card(s, M, 1.7, 7.55, 5.1, "FFFFFF", "Chart card");
  s.addChart(pres.charts.BAR, [{ name: "Money left after the stage (₹)", labels, values: balances }], {
    x: M + 0.15, y: 1.8, w: 7.25, h: 4.4, barDir: "col", objectName: "Cash balance chart",
    showTitle: true, title: "Ramesh's money left after each stage (₹)", titleFontSize: 14, titleColor: HEX.dk2, titleFontFace: "+mn-lt",
    invertedColors: [HEX.accent3], chartColors: [HEX.accent4],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt", dataLabelColor: HEX.dk1, dataLabelFormatCode: "#,##0;-#,##0",
    catAxisLabelColor: HEX.dk1, valAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11,
    catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valAxisLabelFormatCode: "#,##0", catAxisLabelPos: "low",
    valGridLine: { color: "EAD8C6", size: 1 }, catGridLine: { style: "none" }, showLegend: false, barGapWidthPct: 60,
  });
  txt(s, "Savings ₹40,000; PMAY-G ₹1.20 lakh released over stages 3–5. Release timing is an assumption, not the official schedule.",
    { x: M + 0.25, y: 6.2, w: 7.3, h: 0.5, fontSize: 11, color: C.text1 });
  // right column
  const rx = 8.45, rw = W - M - rx;
  card(s, rx, 1.7, rw, 1.5, HEX.dk2, "House cost card");
  txt(s, "WHICH HOUSE? (INDICATIVE COST)", { x: rx + 0.25, y: 1.85, w: rw - 0.5, h: 0.28, fontSize: 11, bold: true, color: C.accent2, charSpacing: 1 });
  txt(s, [{ text: "₹1,55,000", options: { fontSize: 24, bold: true, color: C.background1, breakLine: true } }, { text: "two rooms", options: { fontSize: 13, color: C.accent5 } }],
    { x: rx + 0.25, y: 2.2, w: 1.75, h: 1.1 });
  txt(s, [{ text: "₹15,00,000", options: { fontSize: 24, bold: true, color: C.accent2, breakLine: true } }, { text: "three floors, his first ask", options: { fontSize: 13, color: C.accent5 } }],
    { x: rx + 2.0, y: 2.2, w: rw - 2.2, h: 1.1 });
  card(s, rx, 3.45, rw, 3.35, "FFFFFF", "Options card");
  txt(s, "Largest gap: ₹35,000 at stage 3. Three ways through:", { x: rx + 0.25, y: 3.62, w: rw - 0.5, h: 0.55, fontSize: 15, bold: true, color: C.text2 });
  const opts = [
    ["FaPause", "Hold stage 3 until the next instalment"],
    ["FaPeopleGroup", "SHG loan: about ₹2,100 interest over 6 months at 12%"],
    ["FaHammer", "Family does half the labour of stage 3: saves about ₹5,200"],
  ];
  for (let i = 0; i < 3; i++) {
    const oy = 4.35 + i * 0.68;
    await badge(s, rx + 0.25, oy, 0.48, opts[i][0], HEX.accent5, HEX.dk2, "Option " + (i + 1));
    txt(s, opts[i][1], { x: rx + 0.88, y: oy, w: rw - 1.1, h: 0.55, fontSize: 14, color: C.text1, valign: "middle" });
  }
  txt(s, "All three are labelled assumptions; the family chooses.", { x: rx + 0.25, y: 6.4, w: rw - 0.5, h: 0.3, fontSize: 11, italic: true, color: C.accent3 });
  s.addNotes("Cost and cash are simulated stage by stage. Ramesh runs ₹35,000 short at the walls stage, before the next instalment arrives. The agent shows three options with their cost, each marked as an assumption, and the family picks one.");
}

async function sTrust() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "Trust and proof" });
  head(s, "TRUST BY DESIGN", "Built so it cannot over-promise");
  const items = [
    ["FaTag", "Potential match, with its source", "Never “eligible”: potential match, unverified or likely excluded, with the PIB / myScheme link and “Gram Sabha verification final hai.”"],
    ["FaUserCheck", "Approval tied to the version", "The family's “Haan” binds to the case version. Any edit voids it. Nothing runs twice or past a blocker."],
    ["FaLock", "Consent logged, erasure on request", "Consent ledgered with its notice and purposes. “Mera data mitao” deletes the case, files and codes. Phone only as a salted hash."],
    ["FaCamera", "Stage photos checked, not accused", "Reused photo, GPS far from the site, old date or wrong stage → a worker looks. No GPS (WhatsApp) = “thin evidence”, not fraud."],
    ["FaLink", "Tamper-evident case record", "Every event carries the SHA-256 of the one before it. One click re-walks the chain; one edited event breaks it."],
    ["FaFlask", "Simulation is labelled", "Every government, bank or portal action reads: SIMULATED — no government, bank or portal system contacted."],
  ];
  const cw = (W - 2 * M - 2 * 0.3) / 3, ch = 2.35;
  for (let i = 0; i < 6; i++) {
    const x = M + (i % 3) * (cw + 0.3), y = 1.75 + Math.floor(i / 3) * (ch + 0.3);
    card(s, x, y, cw, ch, "FFFFFF", "Trust " + (i + 1));
    await badge(s, x + 0.25, y + 0.25, 0.6, items[i][0], HEX.accent4, "FFFFFF", items[i][1]);
    txt(s, items[i][1], { x: x + 1.0, y: y + 0.25, w: cw - 1.2, h: 0.62, fontSize: 16, bold: true, color: C.text2, valign: "middle" });
    txt(s, items[i][2], { x: x + 0.25, y: y + 1.0, w: cw - 0.5, h: ch - 1.1, fontSize: 14, color: C.text1 });
  }
  s.addNotes("The organisers asked for cited rules, explicit consent, data minimisation and human approval. Each one is enforced in code and covered by tests, not left to the AI. Two are new since Round 1: stage photos are checked the way CAG found they were faked in Bihar, and the case history is a hash chain anyone can re-verify.");
}

async function sProof() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "Trust and proof" });
  head(s, "PROOF", "Tested hard, and the misses are published");
  const n = BENCH.names, r = BENCH.rules;
  const top = [
    ["309", "automated tests pass", "unit + integration (pytest)"],
    [`${r.passed}/${r.total}`, "scheme-rule scenarios", "every PMAY-G exclusion, boundaries, unknowns, AAY, state spellings"],
    ["30/30", "injected faults recovered", "0 actions ran without a current approval"],
    [String(n.missed_mismatches), "mismatches let through", `real name mismatches; ${n.correct}/${n.total} exact, near names go to a person`],
  ];
  const cw = (W - 2 * M - 3 * 0.3) / 4;
  for (let i = 0; i < 4; i++) {
    const x = M + i * (cw + 0.3);
    card(s, x, 1.75, cw, 2.3, i === 3 ? HEX.dk2 : "FFFFFF", "Stat " + (i + 1));
    const dark = i === 3;
    txt(s, top[i][0], { x: x + 0.25, y: 1.9, w: cw - 0.5, h: 0.95, fontSize: 48, bold: true, color: dark ? C.accent2 : C.accent3 });
    txt(s, top[i][1], { x: x + 0.25, y: 2.85, w: cw - 0.5, h: 0.35, fontSize: 15, bold: true, color: dark ? C.background1 : C.text2 });
    txt(s, top[i][2], { x: x + 0.25, y: 3.22, w: cw - 0.5, h: 0.75, fontSize: 12, color: dark ? C.accent5 : C.text1 });
  }
  // live AI row
  card(s, M, 4.35, W - 2 * M, 1.8, HEX.accent4, "Live AI card", false);
  txt(s, "LIVE GEMINI, ON OUR SYNTHETIC SET", { x: M + 0.3, y: 4.5, w: 5, h: 0.3, fontSize: 12, bold: true, color: C.accent2, charSpacing: 1 });
  const ai = [["28/30", "Hindi / Hinglish messages understood"], ["10/11", "documents read correctly"], ["15/15", "scheme answers from the right source"]];
  const aw = (W - 2 * M - 0.6) / 3;
  for (let i = 0; i < 3; i++) {
    const x = M + 0.3 + i * aw;
    txt(s, ai[i][0], { x, y: 4.85, w: 1.75, h: 0.8, fontSize: 40, bold: true, color: C.background1 });
    txt(s, ai[i][1], { x: x + 1.8, y: 4.95, w: aw - 2.0, h: 0.7, fontSize: 14, color: C.background1, valign: "middle" });
  }
  txt(s, [
    { text: "Synthetic, in-sample. ", options: { bold: true, color: C.accent3 } },
    { text: "Misses: a scheme question read as a cost question, a state left out, one photo when the AI service did not answer (shown as “seva vyast”). All runs and misses: docs/AI_QUALITY.md.", options: { color: C.text1 } },
  ], { x: M, y: 6.3, w: W - 2 * M, h: 0.55, fontSize: 13 });
  s.addNotes("These numbers are reproducible from the repo. We label them synthetic and in-sample, and we publish the misses. The safety-critical numbers are the zeros: no real mismatch passed, no action without approval.");
}

async function sBusiness() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "Business" });
  head(s, "BUSINESS, JOBS AND SCALE", "Free for families. Paid for by those waiting for the roof");
  // market stat
  card(s, M, 1.7, 3.6, 3.45, HEX.dk2, "Market card");
  txt(s, "THE PIPELINE", { x: M + 0.25, y: 1.88, w: 3.1, h: 0.28, fontSize: 11, bold: true, color: C.accent2, charSpacing: 1 });
  txt(s, "2 crore", { x: M + 0.25, y: 2.2, w: 3.1, h: 0.9, fontSize: 48, bold: true, color: C.background1 });
  txt(s, "more rural houses under PMAY-G, April 2024 – March 2029, at ₹1.20 lakh each in plain areas.",
    { x: M + 0.25, y: 3.1, w: 3.1, h: 1.2, fontSize: 14, color: C.accent5 });
  txt(s, "Source: PIB, Cabinet decision, 9 Aug 2024", { x: M + 0.25, y: 4.55, w: 3.1, h: 0.4, fontSize: 10, color: C.accent5 });
  const cols = [
    ["FaWhatsapp", "Who uses it (free)", ["Families, on WhatsApp in Hindi", "Ghar Saathi operators at JanAI Café / CSC, in assisted mode"]],
    ["FaHandshake", "Who could pay (to test in the pilot)", ["CSR / NGO: subscription per operator", "Banks, HFCs, SHG federations: fee per complete readiness pack"]],
    ["FaUsers", "Jobs it creates", ["Ghar Saathi: local youth or SHG members paid per case", "Masons and dealers paid on time when stages are funded"]],
  ];
  const cx0 = M + 3.9, cw = (W - M - cx0 - 2 * 0.3) / 3;
  for (let i = 0; i < 3; i++) {
    const x = cx0 + i * (cw + 0.3);
    card(s, x, 1.7, cw, 3.45, "FFFFFF", "Business col " + (i + 1));
    await badge(s, x + 0.25, 1.9, 0.56, cols[i][0], HEX.accent1, "FFFFFF", cols[i][1]);
    txt(s, cols[i][1], { x: x + 0.25, y: 2.6, w: cw - 0.5, h: 0.6, fontSize: 16, bold: true, color: C.text2 });
    txt(s, cols[i][2].map((t, j) => ({ text: t, options: { bullet: { indent: 14 }, breakLine: j < cols[i][2].length - 1 } })),
      { x: x + 0.25, y: 3.25, w: cw - 0.5, h: 1.8, fontSize: 14, color: C.text1, paraSpaceAfter: 6 });
  }
  // scale path
  const steps = [["1", "One Jharkhand block", "pilot with JanAI Café operators"], ["2", "More states", "rule-sets are data + tests, not code rewrites"], ["3", "More languages", "through Gnani and Bhashini"]];
  const sw = (W - 2 * M - 2 * 0.6) / 3, sy = 5.45;
  for (let i = 0; i < 3; i++) {
    const x = M + i * (sw + 0.6);
    card(s, x, sy, sw, 1.3, HEX.accent5, "Scale step " + (i + 1), false);
    s.addShape(pres.shapes.OVAL, { x: x + 0.2, y: sy + 0.3, w: 0.7, h: 0.7, fill: { color: C.accent3 }, line: { color: HEX.accent3, width: 0 }, objectName: "Scale number " + (i + 1) });
    txt(s, steps[i][0], { x: x + 0.2, y: sy + 0.3, w: 0.7, h: 0.7, fontSize: 22, bold: true, color: C.background1, align: "center", valign: "middle" });
    txt(s, [{ text: steps[i][1], options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } }, { text: steps[i][2], options: { fontSize: 13, color: C.text1 } }],
      { x: x + 1.1, y: sy + 0.2, w: sw - 1.3, h: 0.95, valign: "middle" });
    if (i < 2) arrow(s, x + sw + 0.08, sy + 0.65, x + sw + 0.52, sy + 0.65, HEX.accent1, "Scale arrow " + (i + 1));
  }
  s.addNotes("Families never pay. The operator network creates local jobs. Who pays is a hypothesis we will test in the pilot: CSR and NGOs per operator, and lenders or SHG federations per complete readiness pack, because a ready file is cheaper for them to process.");
}

async function sUnit() {
  const s = pres.addSlide({ masterName: "Content light", sectionTitle: "Business" });
  head(s, "UNIT ECONOMICS · MEASURED", "The AI costs less than a rupee per family");
  const inr = (UNIT.usd_per_case * 88).toFixed(2);  // Rs 88 per USD: stated assumption
  const tiles = [
    [`$${UNIT.usd_per_case.toFixed(4)}`, "AI cost for one full case", `${UNIT.turns} turns · ${UNIT.tokens_in.toLocaleString("en-IN")} tokens in, ${UNIT.tokens_out} out · ≈ ₹${inr} at ₹88/$`],
    ["₹1,20,000", "PMAY-G assistance it helps unlock", "per house in plain areas (PIB, 9 Aug 2024): the AI cost is about 0.0002% of it"],
    ["₹0", "for the family", "free on WhatsApp; the operator's time is the real cost, to be measured in the pilot"],
  ];
  const tw = (W - 2 * M - 2 * 0.3) / 3;
  for (let i = 0; i < 3; i++) {
    const x = M + i * (tw + 0.3);
    card(s, x, 1.75, tw, 2.55, i === 0 ? HEX.dk2 : "FFFFFF", "Unit tile " + (i + 1));
    txt(s, tiles[i][0], { x: x + 0.25, y: 1.95, w: tw - 0.5, h: 0.85, fontSize: 40, bold: true, color: i === 0 ? C.accent2 : C.accent3 });
    txt(s, tiles[i][1], { x: x + 0.25, y: 2.8, w: tw - 0.5, h: 0.4, fontSize: 16, bold: true, color: i === 0 ? C.background1 : C.text2 });
    txt(s, tiles[i][2], { x: x + 0.25, y: 3.25, w: tw - 0.5, h: 0.95, fontSize: 13, color: i === 0 ? C.accent5 : C.text1 });
  }
  card(s, M, 4.6, W - 2 * M, 1.6, "FFFFFF", "Ops card");
  txt(s, "MEASURED ON EVERY CALL, SHOWN ON THE DASHBOARD", { x: M + 0.25, y: 4.75, w: 8, h: 0.3, fontSize: 11, bold: true, color: C.accent4, charSpacing: 1 });
  const o = UNIT.same_run_ops;
  txt(s, `Tokens and cost from Gemini's own usage data · latency p50 / p95 per step · key retries · backup-model use · outages. In the same run: p50 ${(o.turn_p50_ms / 1000).toFixed(1)} s, p95 ${(o.turn_p95_ms / 1000).toFixed(1)} s per reply; the backup model answered ${o.backup_model_used} times and one key was retried, and the family still got every reply.`,
    { x: M + 0.25, y: 5.08, w: W - 2 * M - 0.5, h: 1.0, fontSize: 14, color: C.text1 });
  txt(s, "One synthetic journey on " + UNIT.measured_at.slice(0, 10) + "; price from ai.google.dev (Gemini 3.5 Flash-Lite, standard tier). Hosting today: Render + Supabase free tiers. Indicative, not a forecast.",
    { x: M, y: 6.35, w: W - 2 * M, h: 0.45, fontSize: 11, color: C.text2 });
  s.addNotes("We measured, not guessed. One full case used about 5,800 input and 450 output tokens: three tenths of a US cent, well under a rupee. The money it helps a family unlock is 1.2 lakh rupees. The real cost is the operator's time, which the pilot will measure. The dashboard shows the same numbers live.");
}

async function sClose() {
  const s = pres.addSlide({ masterName: "Title dark", sectionTitle: "Ask" });
  txt(s, "OUR ASK", { x: M, y: 0.6, w: 4, h: 0.3, fontSize: 13, bold: true, color: C.accent2, charSpacing: 2 });
  s.addText("Help us pilot it", { placeholder: "title" });
  const asks = [
    ["FaStore", "A pilot block", "one block and its JanAI Café operators, to run real cases end to end"],
    ["FaHandshake", "A lender or SHG federation", "to review the readiness pack and tell us what makes it usable"],
    ["FaUsers", "Mentorship on Awaas+ data", "how a family's status can be checked with consent, not guessed"],
  ];
  for (let i = 0; i < 3; i++) {
    const y = 2.35 + i * 1.08;
    await badge(s, M, y, 0.7, asks[i][0], HEX.accent2, HEX.accent6, asks[i][1]);
    txt(s, [{ text: asks[i][1], options: { bold: true, fontSize: 18, color: C.background1, breakLine: true } }, { text: asks[i][2], options: { fontSize: 14, color: C.accent5 } }],
      { x: M + 0.95, y: y - 0.05, w: 6.4, h: 0.85 });
  }
  const links = [];
  if (CONFIG.liveUrl) links.push(["Live demo", CONFIG.liveUrl]);
  if (CONFIG.videoUrl) links.push(["Video", CONFIG.videoUrl]);
  if (CONFIG.repoUrl) links.push(["Code", CONFIG.repoUrl]);
  if (links.length) {
    txt(s, links.map(([k, u], i) => [{ text: k + "  ", options: { bold: true, color: C.accent2 } }, { text: u, options: { color: C.background1, hyperlink: { url: u }, breakLine: i < links.length - 1 } }]).flat(),
      { x: M, y: 5.75, w: 6.2, h: 0.9, fontSize: 13 });
    s.addImage({ data: await qr(links[0][1]), x: 6.95, y: 5.65, w: 1.0, h: 1.0, altText: "QR code: " + links[0][0], objectName: "Closing QR" });
  } else {
    txt(s, "Thank you · Manas Girdhar · Tejaswani · BIT Mesra", { x: M, y: 6.0, w: 7.2, h: 0.4, fontSize: 16, bold: true, color: C.background1 });
  }
  // chat bubbles over the sunset, like Round 1
  card(s, 8.7, 1.25, 3.7, 1.0, "FFFFFF", "Agent bubble");
  txt(s, [{ text: "GharSetu AI", options: { bold: true, color: C.accent4, fontSize: 11, breakLine: true } }, { text: "Badhai Ramesh ji! Passport 100%. Agla kadam: stage 1 ki photo bhejiye.", options: { color: C.text1, fontSize: 13 } }],
    { x: 8.85, y: 1.33, w: 3.45, h: 0.85 });
  card(s, 10.0, 2.45, 2.75, 0.62, "DCF8C6", "Family bubble");
  txt(s, "Shukriya, GharSetu! ✓✓", { x: 10.15, y: 2.45, w: 2.5, h: 0.62, fontSize: 13, color: C.text1, valign: "middle" });
  s.addNotes("Our ask is a pilot: one block with JanAI Café operators, a lender or SHG federation to review the readiness pack, and guidance on Awaas+ data. Thank you.");
}

(async () => {
  const sunset = path.join(TMP, "sunset.png");
  await sharp(Buffer.from(sunsetSvg())).png().toFile(sunset);
  defineLayouts(sunset);
  pres.addSection({ title: "Opening" });
  await sTitle();
  pres.addSection({ title: "Problem" });
  await sProblem();
  await sField();
  pres.addSection({ title: "What we built" });
  await sRound1();
  await sSolution();
  pres.addSection({ title: "How it works" });
  await sArchitecture();
  await sLoop();
  await sScreens();
  await sMoney();
  pres.addSection({ title: "Trust and proof" });
  await sTrust();
  await sProof();
  pres.addSection({ title: "Business" });
  await sBusiness();
  pres.addSection({ title: "Ask" });
  await sUnit();
  await sClose();
  await pres.writeFile({ fileName: OUT });
  if (APPLY_THEME) {
    const { applyTheme } = require(APPLY_THEME);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT, FIELD ? "(with field slide)" : "(no field slide: docs/deck/field.json missing)");
})().catch((e) => { console.error(e); process.exit(1); });
