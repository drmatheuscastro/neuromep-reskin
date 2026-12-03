/* Assistente Neuro+ : interface. Só JavaScript puro, sem biblioteca externa. */
"use strict";

const E = {
  membros: [], membro: null, estudoId: null, estudo: null, termos: [], ponto: null,
  aparelho: null, ultimo: 0, evento: null, chat: [], feitos: lerFeitos(), camTimer: null, stream: null,
};

const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const escAttr = (t) => esc(t).replace(/"/g, "&quot;");

async function api(caminho, corpo) {
  const op = corpo === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) };
  const r = await fetch(caminho, op);
  return r.json();
}
function lerFeitos() { try { return JSON.parse(localStorage.getItem("neuroplus_feitos") || "{}"); } catch { return {}; } }
function salvarFeitos() { try { localStorage.setItem("neuroplus_feitos", JSON.stringify(E.feitos)); } catch {} }

/* ------------------------------------------------------------------ teclas */
const ROTULO = { SIGMA: "Σ", SERIE: "...", UNICO: ".", PLAY: "▶", PAUSA: "⏸", DUR_MAIS: "▲⎍", DUR_MENOS: "▼⎍",
  SETA_ESQ: "◀", SETA_DIR: "▶", ONDA_RISCADA: "≁", OK: "OK", Tab: "Tab", Esc: "Esc",
  VARREDURA: "↻ cima", SENSIBILIDADE: "↻ meio", INTENSIDADE: "↻ baixo" };
function classeTecla(k) {
  if (k === "Esc" || k === "ONDA_RISCADA") return "vermelha";
  if (k === "OK") return "verde";
  if (k === "Tab") return "losango";
  if (k === "SERIE" || k === "UNICO") return "amarela";
  if (["SIGMA", "PLAY", "PAUSA", "DUR_MAIS", "DUR_MENOS", "SETA_ESQ", "SETA_DIR"].includes(k)) return "cinza";
  if (["VARREDURA", "SENSIBILIDADE", "INTENSIDADE"].includes(k)) return "giro";
  return "";
}
function infoTecla(k) {
  if (!E.aparelho) return null;
  const t = E.aparelho.teclas[k];
  if (t) return { forma: t.forma, onde: t.posicao, faz: t.funcao, conf: t.confianca, pc: t.atalho_pc };
  const b = E.aparelho.botoes_giratorios[k];
  if (b) return { forma: "botão giratório branco", onde: b.posicao, faz: b.funcao, conf: b.confianca };
  return null;
}
function teclaHTML(k) {
  const i = infoTecla(k);
  const inferida = i && i.conf === "inferida" ? " inferida" : "";
  const titulo = i ? `${i.forma}, ${i.onde}. ${i.faz}${i.pc ? " (no teclado do PC: " + i.pc + ")" : ""}${inferida ? " [a conferir no aparelho]" : ""}` : k;
  const rot = ROTULO[k] || k;
  const dentro = k === "Tab" ? `<span>${rot}</span>` : rot;
  return `<span class="tecla ${classeTecla(k)}${inferida}" data-tecla="${k}" title="${escAttr(titulo)}">${dentro}</span>`;
}
const REGRAS_TECLA = [
  [/amarelo ['"]\.\.\.['"]/g, "SERIE"], [/amarelo ['"]\.['"]/g, "UNICO"],
  [/bot[ãa]o (?:girat[óo]rio )?(?:branco )?(?:de )?cima/gi, "VARREDURA"],
  [/bot[ãa]o (?:girat[óo]rio )?(?:branco )?do meio/gi, "SENSIBILIDADE"],
  [/bot[ãa]o (?:girat[óo]rio )?(?:branco )?(?:de )?baixo/gi, "INTENSIDADE"],
  [/(?:tecla de )?pulso para cima/gi, "DUR_MAIS"], [/(?:tecla de )?pulso para baixo/gi, "DUR_MENOS"],
  [/\bF(2|3|4|5|6|7|12)\b/g, null], [/(^|[\s(])Z(?=[\s,.;:)]|$)/g, "Z"], [/Σ/g, "SIGMA"], [/⏸/g, "PAUSA"],
  [/(^|[\s(])▶(?=[\s,.;:)]|$)/g, "PLAY"], [/\bEsc\b/g, "Esc"],
];
function comTeclas(html) {
  return html.split(/(<[^>]+>)/).map((parte) => {
    if (parte.startsWith("<")) return parte;
    let s = parte;
    for (const [re, k] of REGRAS_TECLA) {
      s = s.replace(re, (m, g1) => {
        if (k === null) return `\u0001F${g1}\u0002`;
        if (k === "Z" || k === "PLAY") return `${g1 || ""}\u0001${k}\u0002`;
        if (["VARREDURA", "SENSIBILIDADE", "INTENSIDADE", "DUR_MAIS", "DUR_MENOS"].includes(k)) return `${m} \u0001${k}\u0002`;
        return `\u0001${k}\u0002`;
      });
    }
    return s;
  }).join("").replace(/\u0001([^\u0002]+)\u0002/g, (m, k) => teclaHTML(k));
}
function comTermos(html, termos) {
  if (!termos || !termos.length) return html;
  return html.split(/(<[^>]+>)/).map((parte) => {
    if (parte.startsWith("<")) return parte;
    let s = parte;
    for (const t of termos) {
      const re = new RegExp(`(^|[^\\wÀ-ÿ])(${t.termo.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})(?![\\wÀ-ÿ])`, "i");
      s = s.replace(re, (m, a, b) => `${a}\u0003${b}\u0004${escAttr(t.leigo + ". Como achar: " + t.achar)}\u0005`);
    }
    return s;
  }).join("").replace(/\u0003([^\u0004]+)\u0004([^\u0005]*)\u0005/g, '<span class="termo" title="$2">$1</span>');
}
const rico = (t, termos) => comTeclas(comTermos(esc(t), termos === undefined ? E.termos : termos));
function teclasCitadas(textos) {
  const html = comTeclas(esc(textos.join(" \n ")));
  return [...html.matchAll(/data-tecla="([^"]+)"/g)].map((m) => m[1]);
}

/* ------------------------------------------------------------------ painel (esquema) */
const POS = {
  F12: [200, 28, "oval"], Z: [252, 28, "oval"], F7: [228, 92, "oval"], F6: [228, 136, "oval"],
  F2: [42, 196, "oval"], F3: [88, 196, "oval"], F4: [134, 196, "oval"], F5: [180, 196, "oval"],
  Esc: [52, 248, "ovalv"], Tab: [110, 248, "los"], ONDA_RISCADA: [170, 248, "ovalv"],
  SETA_ESQ: [62, 298, "triE"], OK: [112, 298, "bola"], SETA_DIR: [162, 298, "triD"],
  SIGMA: [50, 350, "quad"], SERIE: [110, 350, "amP"], UNICO: [178, 350, "amG"],
  PLAY: [48, 408, "ret"], PAUSA: [98, 408, "ret"], DUR_MAIS: [150, 394, "triC"], DUR_MENOS: [150, 422, "triB"],
  VARREDURA: [278, 114, "giro"], SENSIBILIDADE: [266, 196, "giro"], INTENSIDADE: [240, 408, "giro"],
};
function formaSVG(tipo, x, y) {
  switch (tipo) {
    case "oval": return `<ellipse cx="${x}" cy="${y}" rx="18" ry="11" fill="#2f6fc9"/>`;
    case "ovalv": return `<ellipse cx="${x}" cy="${y}" rx="18" ry="11" fill="#c62828"/>`;
    case "los": return `<rect x="${x - 11}" y="${y - 11}" width="22" height="22" fill="#8a949e" transform="rotate(45 ${x} ${y})"/>`;
    case "bola": return `<circle cx="${x}" cy="${y}" r="14" fill="#13854a"/>`;
    case "triE": return `<polygon points="${x + 10},${y - 12} ${x + 10},${y + 12} ${x - 12},${y}" fill="#8a949e"/>`;
    case "triD": return `<polygon points="${x - 10},${y - 12} ${x - 10},${y + 12} ${x + 12},${y}" fill="#8a949e"/>`;
    case "triC": return `<polygon points="${x - 12},${y + 8} ${x + 12},${y + 8} ${x},${y - 10}" fill="#8a949e"/>`;
    case "triB": return `<polygon points="${x - 12},${y - 8} ${x + 12},${y - 8} ${x},${y + 10}" fill="#8a949e"/>`;
    case "quad": return `<rect x="${x - 14}" y="${y - 14}" width="28" height="28" rx="3" fill="#6c7782"/>`;
    case "amP": return `<rect x="${x - 16}" y="${y - 12}" width="32" height="24" rx="3" fill="#e0b100"/>`;
    case "amG": return `<rect x="${x - 26}" y="${y - 14}" width="52" height="28" rx="3" fill="#e0b100"/>`;
    case "ret": return `<rect x="${x - 18}" y="${y - 11}" width="36" height="22" rx="3" fill="#6c7782"/>`;
    case "giro": return `<circle cx="${x}" cy="${y}" r="19" fill="#fafafa" stroke="#8a949e" stroke-width="3"/>`;
  }
  return "";
}
function painelSVG(acesas = []) {
  let s = `<svg viewBox="0 0 310 450" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Esquema do painel do Neuro-MEP-Micro">
  <rect x="4" y="4" width="302" height="442" rx="18" fill="#3a4450"/>
  <text x="20" y="33" fill="#cfd6dd" font-size="14" font-weight="700">Neuro-MEP</text>
  <rect x="20" y="52" width="180" height="120" rx="6" fill="#0e1a22" stroke="#9fb0bf"/>
  <text x="110" y="117" fill="#6fd38f" font-size="12" text-anchor="middle">tela</text>
  <circle cx="230" cy="298" r="9" fill="#222" stroke="#999"/><text x="230" y="325" fill="#cfd6dd" font-size="9" text-anchor="middle">joystick</text>`;
  for (const [k, [x, y, tipo]] of Object.entries(POS)) {
    const rot = ROTULO[k] && !["VARREDURA", "SENSIBILIDADE", "INTENSIDADE"].includes(k) ? ROTULO[k] : (k.startsWith("F") || k === "Z" ? k : "");
    const cor = ["SERIE", "UNICO", "VARREDURA", "SENSIBILIDADE", "INTENSIDADE"].includes(k) ? "#222" : "#fff";
    s += `<g class="k${acesas.includes(k) ? " acesa" : ""}" data-tecla="${k}">${formaSVG(tipo, x, y)}<text x="${x}" y="${y + 4}" fill="${cor}" font-size="11" font-weight="700" text-anchor="middle" pointer-events="none">${esc(rot)}</text></g>`;
  }
  return s + `</svg>`;
}

/* ------------------------------------------------------------------ início */
async function iniciar() {
  E.aparelho = await api("/api/aparelho");
  const m = await api("/api/membros");
  E.membros = m.membros;
  const d = await api("/api/defeitos");
  E.defeitos = d.defeitos;
  montarAbas();
  escolherMembro(E.membros[0].id);
  atualizarEstado();
  setInterval(atualizarEstado, 5000);
  setInterval(buscarEventos, 700);
  window.addEventListener("resize", () => E.evento && desenhar(E.evento));
}

async function atualizarEstado() {
  try {
    const s = await api("/api/estado");
    const p = $("#pIA");
    p.textContent = s.ia ? `IA ligada${s.outras_ias.length ? " + " + s.outras_ias.join(", ") : ""}` : "IA desligada: respondo pela base";
    p.className = "pilula " + (s.ia ? "ok" : "alerta");
  } catch { $("#pIA").textContent = "Servidor fora do ar"; }
}

function montarAbas() {
  $("#abasMembro").innerHTML = E.membros.map((m) => `<button data-m="${m.id}">${esc(rotuloMembro(m.nome))}</button>`).join("");
  $("#abasMembro").onclick = (ev) => { const b = ev.target.closest("button"); if (b) escolherMembro(b.dataset.m); };
}

function rotuloMembro(n) { const t = n.replace(/^Membro /i, ""); return t.charAt(0).toUpperCase() + t.slice(1); }
const GRUPO = { motor: "1º Motor", sensitivo: "2º Sensitivo", onda_f: "3º Onda F e reflexo H", reflexo_h: "3º Onda F e reflexo H", agulha: "4º Agulha (médico)", evocado: "Evocados" };
function escolherMembro(id) {
  E.membro = E.membros.find((m) => m.id === id);
  document.querySelectorAll("#abasMembro button").forEach((b) => b.classList.toggle("ativo", b.dataset.m === id));
  let txt = E.membro.posicao_paciente || "";
  if (E.membro.temperatura) txt += ` Temperatura mínima: ${E.membro.temperatura.minima_C} °C no ${E.membro.temperatura.onde}.`;
  if (E.membro.medida_10_20) txt += " " + E.membro.medida_10_20;
  $("#posicao").innerHTML = rico(txt, []);
  listarEstudos();
  const primeiro = E.membro.estudos.find((e) => !E.feitos[e.id]) || E.membro.estudos[0];
  escolherEstudo(primeiro.id);
}
function listarEstudos() {
  let html = "", grupo = "", n = 0, feitos = 0;
  for (const e of E.membro.estudos) {
    const g = GRUPO[e.tipo] || "";
    if (g !== grupo) { html += `<li class="grupo">${esc(g)}</li>`; grupo = g; }
    n++;
    if (E.feitos[e.id]) feitos++;
    html += `<li class="item${e.id === E.estudoId ? " ativo" : ""}${E.feitos[e.id] ? " feito" : ""}" data-e="${e.id}"><span class="num">${E.feitos[e.id] ? "✓" : n}</span>${esc(e.nome)}</li>`;
  }
  $("#listaEstudos").innerHTML = html;
  const c = $("#contaFeitos"), b = $("#barraFeitos");
  if (c) c.textContent = n ? `${feitos}/${n} feitos` : "";
  if (b) b.style.width = n ? (feitos / n) * 100 + "%" : "0";
}
$("#listaEstudos").onclick = (ev) => { const li = ev.target.closest("li.item"); if (li) escolherEstudo(li.dataset.e); };

async function escolherEstudo(id) {
  E.estudoId = id;
  const r = await api("/api/estudo/" + encodeURIComponent(id));
  E.estudo = r.estudo; E.termos = r.termos || []; E.video = r.video || null;
  E.ponto = (E.estudo.estimulos && E.estudo.estimulos[0] && E.estudo.estimulos[0].id) || null;
  await api("/api/estudo_atual", { estudo_id: id, ponto: E.ponto });
  listarEstudos();
  desenharFicha();
  const sel = $("#selDefeito");
  sel.innerHTML = E.defeitos.filter((d) => E.estudo.tipo === "motor" || d.id !== "positiva_inicial")
    .map((d) => `<option value="${d.id}">${esc(d.nome)}</option>`).join("");
  $("#bSimular").disabled = !["motor", "sensitivo"].includes(E.estudo.tipo);
  $("#selDefeito").disabled = $("#bSimular").disabled;
}

/* ------------------------------------------------------------------ ficha */
function cartaoEletrodo(rot, cls, d) {
  if (!d) return "";
  if (typeof d === "string") d = { leigo: d };
  const leigo = d.leigo || d.pos || "";
  const anat = d.anatomico || (d.pos && d.leigo ? d.pos : "");
  return `<div class="eletrodo"><div class="rot ${cls}">${esc(rot)}</div><div>
    <div class="leigo">${rico(leigo)}</div>${anat ? `<div class="anat">${rico(anat)}</div>` : ""}
    ${d.medida ? `<div class="fita">${rico(d.medida)}</div>` : ""}</div></div>`;
}
function chipsConfig(cfg) {
  const nomes = { sensibilidade: "Sensibilidade (botão do meio)", varredura: "Varredura (botão de cima)", passa_alta_Hz: "Filtro passa-alta", passa_baixa_Hz: "Filtro passa-baixa", duracao_ms: "Duração do pulso", intensidade_inicial_mA: "Choque inicial", intensidade_tipica_supramaxima_mA: "Supramáximo costuma ser", intensidade_max_mA: "Choque máximo", promediacoes: "Somas (Σ)", replicas: "Réplicas", notch: "Filtro de rede" };
  const un = { passa_alta_Hz: " Hz", passa_baixa_Hz: " Hz", duracao_ms: " ms", intensidade_inicial_mA: " mA", intensidade_tipica_supramaxima_mA: " mA", intensidade_max_mA: " mA" };
  let h = "";
  for (const [k, v] of Object.entries(cfg || {})) {
    if (v && typeof v === "object") { h += chipsConfig(Object.fromEntries(Object.entries(v).map(([a, b]) => [k + " " + a, b]))); continue; }
    h += `<span class="chip">${esc(nomes[k] || k.replace(/_/g, " "))}: <b>${esc(v)}${un[k] || ""}</b></span>`;
  }
  return h;
}
function desenharFicha() {
  const e = E.estudo;
  let h = `<h2>${esc(e.nome)}</h2><div class="sub">${rico(e.para_que || "")}</div>`;
  if (e.mnemonico) h += `<span class="mnemo">Para lembrar: ${esc(e.mnemonico)}</span>`;
  if (E.video) h += `<div class="secao video-nervo"><h4>Vídeo deste exame</h4><video controls preload="metadata" src="${esc(E.video)}"></video></div>`;
  if (e.aviso) h += `<div class="aviso-medico">${esc(e.aviso)}</div>`;
  else if (e.tipo === "agulha") h += `<div class="aviso-medico">A agulha é ato médico. O app só orienta e lê o sinal.</div>`;
  if (e.eletrodo_tipo) h += `<div class="secao"><h4>Eletrodo</h4>${rico(e.eletrodo_tipo)}</div>`;

  // eletrodos
  if (e.eletrodos) {
    h += `<div class="secao"><h4>Onde colar</h4><div class="eletrodos">`;
    for (const [k, v] of Object.entries(e.eletrodos)) {
      if (k === "opcionais") { h += `<div class="dica">${rico(v)}</div>`; continue; }
      const cls = k === "G1" || k === "ativo" ? "g1" : k === "G2" || k === "referencia" ? "g2" : k === "terra" ? "terra" : "outro";
      h += cartaoEletrodo(k === "referencia" ? "Ref" : k === "ativo" ? "Ativo" : k.length > 6 ? k.slice(0, 6) : k.toUpperCase(), cls, v);
    }
    h += `</div></div>`;
  } else if (e.terra) {
    h += `<div class="secao"><h4>Terra</h4><div class="eletrodos">${cartaoEletrodo("TERRA", "terra", e.terra)}</div></div>`;
  }

  // estímulos com pontos
  if (Array.isArray(e.estimulos) && e.estimulos.length) {
    h += `<div class="secao"><h4>Onde dar o choque</h4><div class="pontos">${e.estimulos.map((s) =>
      `<button data-p="${escAttr(s.id)}" class="${s.id === E.ponto ? "ativo" : ""}">${esc(s.id.replace(/_/g, " "))}</button>`).join("")}</div>`;
    const s = e.estimulos.find((x) => x.id === E.ponto) || e.estimulos[0];
    const cat = (s.catodo || "").toLowerCase();
    const catTxt = cat.startsWith("prox") ? "Ponta PRETA (catodo) virada para o corpo (para cima)." : cat ? "Ponta PRETA (catodo) virada para o G1 (Preto Perto)." : "";
    h += `<div class="eletrodos">${cartaoEletrodo("CHOQUE", "choque", { leigo: s.leigo, anatomico: s.anatomico, medida: s.medida })}</div>`;
    if (catTxt) h += `<div class="dica" style="margin-top:6px">${esc(catTxt)}</div>`;
    h += `</div>`;
  } else if (e.estimulo) {
    h += `<div class="secao"><h4>Estímulo</h4><div class="chips">${chipsConfig(e.estimulo)}</div></div>`;
  }

  // ajuste do aparelho
  if (e.config) h += `<div class="secao"><h4>Ajuste no aparelho</h4><div class="chips">${chipsConfig(e.config)}</div></div>`;

  // teclas passo a passo
  if (e.teclas_passo_a_passo) {
    const acesas = teclasCitadas(e.teclas_passo_a_passo);
    h += `<div class="secao"><h4>Passo a passo nas teclas</h4><div class="mini-painel">${painelSVG(acesas)}</div><ol class="passos">${e.teclas_passo_a_passo.map((p) => `<li>${rico(p)}</li>`).join("")}</ol><div style="clear:both"></div></div>`;
  }

  // músculos (agulha)
  if (e.musculos) {
    h += `<div class="secao"><h4>Músculos</h4>${e.musculos.map((m) => `<div class="musculo"><b>${esc(m.nome)}</b> <span class="dica">(${esc(m.nervo || "")} ${esc(m.raizes || "")})</span>
      <div>📍 ${rico(m.local || "")}</div>${m.ativar ? `<div>💪 ${rico(m.ativar)}</div>` : ""}${m.profundidade_mm ? `<div>↧ Profundidade: ${esc(m.profundidade_mm)} mm</div>` : ""}</div>`).join("")}</div>`;
  }

  // onda esperada e normais
  const ondas = e.onda_esperada || e.ondas;
  if (ondas || e.normal) {
    h += `<div class="secao"><h4>Como deve ficar</h4><div class="chips">${chipsConfig(Object.assign({}, ondas || {}, e.normal || {}))}</div></div>`;
  }
  if (e.armadilhas && e.armadilhas.length) h += `<div class="secao"><h4>Cuidado</h4><ul>${e.armadilhas.map((a) => `<li>${rico(a)}</li>`).join("")}</ul></div>`;
  if (e.camera) h += `<div class="secao"><h4>A câmera confere</h4><div class="dica">${rico(e.camera)}</div></div>`;
  if (E.termos.length) h += `<div class="secao glossario"><h4>Palavras deste nervo</h4>${E.termos.map((t) => `<details><summary>${esc(t.termo)}</summary>${esc(t.leigo)}. <i>Como achar:</i> ${esc(t.achar)}</details>`).join("")}</div>`;
  $("#ficha").innerHTML = h;
}
$("#ficha").addEventListener("click", async (ev) => {
  const b = ev.target.closest(".pontos button");
  if (b) { E.ponto = b.dataset.p; await api("/api/estudo_atual", { estudo_id: E.estudoId, ponto: E.ponto }); desenharFicha(); return; }
  mostrarTecla(ev);
});
function mostrarTecla(ev) {
  const t = ev.target.closest("[data-tecla]");
  if (!t) return;
  abrirPainel([t.dataset.tecla]);
}

/* ------------------------------------------------------------------ traçado */
function parseEscala(txt, padrao) {
  if (!txt) return padrao;
  const m = String(txt).replace(",", ".").match(/([\d.]+)\s*(?:a\s*[\d.]+\s*)?(mV|µV|uV|ms|s)?/i);
  if (!m) return padrao;
  let v = parseFloat(m[1]);
  const u = (m[2] || "").toLowerCase();
  if (u === "mv") v *= 1000;
  if (u === "s") v *= 1000;
  return v || padrao;
}
function cores() {
  const c = getComputedStyle(document.documentElement);
  return { grade: c.getPropertyValue("--grade").trim(), forte: c.getPropertyValue("--grade-forte").trim(), onda: c.getPropertyValue("--onda").trim(), texto: (c.getPropertyValue("--tela-texto") || c.getPropertyValue("--texto2")).trim(), verm: c.getPropertyValue("--vermelho").trim() };
}
function desenhar(ev) {
  const cv = $("#tela"), ctx = cv.getContext("2d");
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
  cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const c = cores();
  ctx.clearRect(0, 0, W, H);
  const nx = 10, ny = 8, dx = W / nx, dy = H / ny;
  ctx.lineWidth = 1;
  for (let i = 0; i <= nx; i++) { ctx.strokeStyle = i === 0 ? c.forte : c.grade; ctx.beginPath(); ctx.moveTo(i * dx + .5, 0); ctx.lineTo(i * dx + .5, H); ctx.stroke(); }
  for (let j = 0; j <= ny; j++) { ctx.strokeStyle = c.grade; ctx.beginPath(); ctx.moveTo(0, j * dy + .5); ctx.lineTo(W, j * dy + .5); ctx.stroke(); }
  if (!ev || !ev.traco || !ev.traco.amostras || !ev.traco.amostras.length) return;
  const t = ev.traco, cfg = (E.estudo && E.estudo.config) || {};
  const sensitivo = E.estudo && E.estudo.tipo === "sensitivo";
  const sens = parseEscala(t.sensibilidade || cfg.sensibilidade, sensitivo ? 20 : 2000);
  const varr = parseEscala(t.varredura || cfg.varredura, sensitivo ? 1 : 2);
  const fs = t.fs || 20000, pre = t.pre_ms || 0, dt = 1000 / fs;
  const nPre = Math.max(1, Math.round(Math.max(pre - 0.2, 0.5) / dt));
  const base = t.amostras.slice(0, nPre).reduce((a, b) => a + b, 0) / nPre;
  const y0 = H * 0.62, x0 = 0, janela = varr * nx;
  const X = (ms) => x0 + ((ms + pre) / janela) * W;
  const Y = (uv) => y0 + ((uv - base) / sens) * dy;
  // marca do choque
  ctx.strokeStyle = c.verm; ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.moveTo(X(0), 0); ctx.lineTo(X(0), H); ctx.stroke(); ctx.setLineDash([]);
  // onda (negativo para cima, como no Neuro-MEP.NET)
  ctx.strokeStyle = c.onda; ctx.lineWidth = 2; ctx.beginPath();
  t.amostras.forEach((v, i) => { const x = X(i * dt - pre), y = Math.max(-2, Math.min(H + 2, Y(v))); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
  ctx.stroke();
  // marcadores
  const md = ev.analise && ev.analise.medidas;
  ctx.fillStyle = c.texto; ctx.font = '12px "Cascadia Mono", Consolas, ui-monospace, monospace';
  if (md && md.latencia_inicio_ms != null) {
    const xl = X(md.latencia_inicio_ms);
    ctx.strokeStyle = c.verm; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(xl, y0 - 14); ctx.lineTo(xl, y0 + 14); ctx.stroke();
    ctx.fillText(`${md.latencia_inicio_ms} ms`, xl + 4, y0 + 26);
  }
  ctx.fillText(`${t.sensibilidade || cfg.sensibilidade || (sens + " µV/div")}  ·  ${t.varredura || cfg.varredura || (varr + " ms/div")}`, 8, 16);
  $("#escalas").textContent = `Cada quadradinho: ${t.sensibilidade || cfg.sensibilidade || sens + " µV"} na altura e ${t.varredura || cfg.varredura || varr + " ms"} na largura. Negativo para cima.`;
}

/* ------------------------------------------------------------------ eventos ao vivo */
let ultimoAviso = 0;
async function buscarEventos() {
  try {
    const r = await api("/api/eventos?desde=" + E.ultimo);
    if (r.ultimo < E.ultimo) E.ultimo = 0; // servidor reiniciou
    if (!r.eventos.length) return;
    E.ultimo = r.ultimo;
    const ev = r.eventos[r.eventos.length - 1];
    mostrarEvento(ev);
  } catch { $("#pVivo").textContent = "Servidor fora do ar"; $("#pVivo").className = "pilula alerta"; }
}
function mostrarEvento(ev) {
  E.evento = ev;
  $("#pVivo").textContent = `Última onda ${ev.hora} (${ev.origem})`;
  $("#pVivo").className = "pilula ok";
  const a = ev.analise || {};
  if (ev.traco && ev.traco.estudo_id && ev.traco.estudo_id !== E.estudoId && E.membros.length) {
    const m = E.membros.find((mm) => mm.estudos.some((x) => x.id === ev.traco.estudo_id));
    if (m && m.id !== E.membro.id) escolherMembro(m.id);
  }
  desenhar(ev);
  const cls = a.veredito === "PODE GUARDAR" ? "verde" : a.veredito === "INVESTIGAR" ? "amarelo" : a.veredito === "REFAZER" || a.veredito === "ERRO" ? "vermelho" : "neutro";
  const titulo = a.veredito === "PODE GUARDAR" ? "✅ PODE GUARDAR" : a.veredito === "INVESTIGAR" ? "⚠️ CONFERIR ANTES DE GUARDAR" : a.veredito === "REFAZER" ? "⛔ REFAZER" : esc(a.veredito || "");
  $("#veredito").className = "veredito " + cls;
  $("#veredito").innerHTML = `<b>${titulo}</b><span>${rico(a.resumo || a.erro || "", [])}</span>`;
  const md = a.medidas || {};
  const itens = [];
  if (md.latencia_inicio_ms != null) itens.push(["Latência (início)", md.latencia_inicio_ms + " ms"]);
  if (md.latencia_pico_ms != null) itens.push(["Latência (pico)", md.latencia_pico_ms + " ms"]);
  if (md.amplitude != null) itens.push(["Amplitude", md.amplitude + " " + md.unidade]);
  if (md.ruido_rms_uV != null) itens.push(["Ruído", md.ruido_rms_uV + " µV"]);
  if (md.picos != null) itens.push(["Potenciais", md.picos]);
  if (ev.traco && ev.traco.intensidade_mA != null) itens.push(["Choque", ev.traco.intensidade_mA + " mA"]);
  $("#medidas").innerHTML = itens.map(([k, v]) => `<div class="medida"><small>${esc(k)}</small><b>${esc(v)}</b></div>`).join("");
  let ach = "";
  if (a.achados && a.achados.length) ach += `<ul>${a.achados.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  if (a.veredito === "PODE GUARDAR" || a.veredito === "INVESTIGAR") {
    ach += `<div class="guardar"><button class="btn verde" id="bGuardei">Guardei esta onda</button><button class="btn" id="bProximo">Próximo nervo</button></div>
      <div class="dica">Para salvar no Neuro-MEP.NET: F8 no teclado do computador.</div>`;
  }
  $("#achados").innerHTML = ach;
  const g = $("#bGuardei"); if (g) g.onclick = () => { E.feitos[E.estudoId] = true; salvarFeitos(); listarEstudos(); g.textContent = "Guardada ✓"; };
  const p = $("#bProximo"); if (p) p.onclick = proximoEstudo;
  mostrarAlertas(a.alertas || []);
}
function proximoEstudo() {
  E.feitos[E.estudoId] = true; salvarFeitos();
  const lista = E.membro.estudos, i = lista.findIndex((x) => x.id === E.estudoId);
  const prox = lista.slice(i + 1).find((x) => !E.feitos[x.id]) || lista.find((x) => !E.feitos[x.id]);
  if (prox) escolherEstudo(prox.id); else listarEstudos();
}
function bip() {
  try {
    const ac = new (window.AudioContext || window.webkitAudioContext)();
    const o = ac.createOscillator(), g = ac.createGain();
    o.frequency.value = 880; g.gain.value = 0.06; o.connect(g); g.connect(ac.destination);
    o.start(); o.stop(ac.currentTime + 0.18);
  } catch {}
}
function mostrarAlertas(alertas) {
  const vis = alertas.filter((a) => a.nivel !== "info" || alertas.length < 4);
  if (vis.some((a) => a.nivel === "vermelho") && Date.now() - ultimoAviso > 1500) { bip(); ultimoAviso = Date.now(); }
  $("#alertas").innerHTML = vis.map((a, i) => {
    const termos = (a.termos || []).slice(0, 3).map((t) => `<div><b>${esc(t.termo)}:</b> ${esc(t.leigo)}. <i>Como achar:</i> ${esc(t.achar)}</div>`).join("");
    const teclas = (a.teclas || []).map((t) => teclaHTML(typeof t === "string" ? t : t.chave)).join(" ");
    return `<div class="alerta ${a.nivel}" data-i="${i}"><button class="x" title="Fechar (não bloqueia o exame)">×</button>
      <div class="tit">${a.nivel === "vermelho" ? "⛔ " : a.nivel === "amarelo" ? "⚠️ " : "ℹ️ "}${esc(a.alerta)}</div>
      <div class="corr">${rico(a.correcao || "", [])}</div>
      ${teclas ? `<div class="corr">Teclas: ${teclas}</div>` : ""}
      ${termos ? `<div class="termos">${termos}</div>` : ""}
      ${a.detalhe ? `<div class="det">${esc(a.detalhe)}</div>` : ""}</div>`;
  }).join("");
}
$("#alertas").addEventListener("click", (ev) => {
  if (ev.target.classList.contains("x")) { ev.target.closest(".alerta").remove(); return; }
  mostrarTecla(ev);
});
$("#achados").addEventListener("click", mostrarTecla);

$("#bSimular").onclick = async () => {
  const ev = await api("/api/simular", { estudo_id: E.estudoId, defeito: $("#selDefeito").value });
  if (ev && ev.n) { E.ultimo = Math.max(E.ultimo, ev.n); mostrarEvento(ev); }
};
$("#bLimpar").onclick = async () => {
  if (!confirm("Começar um paciente novo? Isso zera o histórico de choques e os nervos marcados como feitos.")) return;
  await api("/api/sessao/limpar", {});
  E.feitos = {}; salvarFeitos(); listarEstudos();
};

/* ------------------------------------------------------------------ chat */
function abrir(id) { $("#" + id).classList.remove("escondido"); }
function fechar(id) { $("#" + id).classList.add("escondido"); }
document.addEventListener("click", (ev) => { const f = ev.target.closest("[data-fecha]"); if (f) fechar(f.dataset.fecha); });
document.querySelectorAll(".modal").forEach((m) => m.addEventListener("click", (ev) => { if (ev.target === m) fechar(m.id); }));
$("#bChat").onclick = () => { $("#chat").classList.toggle("escondido"); $("#txtPergunta").focus(); };
function addMsg(cls, html) { const d = document.createElement("div"); d.className = "msg " + cls; d.innerHTML = html; $("#msgs").appendChild(d); $("#msgs").scrollTop = 1e9; return d; }
$("#msgs").addEventListener("click", mostrarTecla);
$("#formChat").onsubmit = async (ev) => {
  ev.preventDefault();
  const q = $("#txtPergunta").value.trim();
  if (!q) return;
  $("#txtPergunta").value = "";
  addMsg("eu", esc(q));
  const espera = addMsg("ia", "pensando...");
  try {
    const r = await api("/api/chat", { pergunta: q, historico: E.chat, estudo_id: E.estudoId, outras_ias: $("#chkOutras").checked });
    espera.innerHTML = rico(r.texto, r.termos || []) + `<small>${r.fonte === "claude" ? "Claude" : "base do app (sem IA)"}</small>`;
    for (const o of r.outras || []) addMsg("outra", `<b>${esc(o.fonte)}:</b>\n` + rico(o.texto, []));
    E.chat.push({ papel: "user", texto: q }, { papel: "assistant", texto: r.texto });
    E.chat = E.chat.slice(-12);
  } catch { espera.textContent = "Não consegui falar com o servidor."; }
};
$("#txtPergunta").addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); $("#formChat").requestSubmit(); } });

/* ------------------------------------------------------------------ painel e calibração */
function abrirPainel(acesas = []) {
  $("#painelGrande").innerHTML = painelSVG(acesas);
  $("#painelInfo").innerHTML = acesas.length ? infoHTML(acesas[0]) : "";
  abrir("modalPainel");
}
function infoHTML(k) {
  const i = infoTecla(k);
  if (!i) return "";
  const tag = i.conf === "inferida" ? '<span class="tag inferida">a conferir</span>' : i.conf === "manual" ? '<span class="tag manual">do manual</span>' : '<span class="tag confirmada">confirmada</span>';
  return `${teclaHTML(k)} <b>${esc(i.forma)}</b> ${tag}<br>Onde: ${esc(i.onde)}<br>Faz: ${esc(i.faz)}${i.pc ? `<br>No teclado do PC: ${esc(i.pc)}` : ""}`;
}
$("#painelGrande").addEventListener("click", (ev) => {
  const g = ev.target.closest("[data-tecla]"); if (!g) return;
  document.querySelectorAll("#painelGrande .k").forEach((x) => x.classList.toggle("acesa", x === g));
  $("#painelInfo").innerHTML = infoHTML(g.dataset.tecla);
});
$("#bPainel").onclick = () => abrirPainel([]);
$("#bCalibrar").onclick = () => { desenharCal(); abrir("modalCal"); };
function desenharCal() {
  const todas = [...Object.keys(E.aparelho.teclas), ...Object.keys(E.aparelho.botoes_giratorios)];
  $("#listaCal").innerHTML = todas.map((k) => {
    const i = infoTecla(k);
    const tag = i.conf === "inferida" ? '<span class="tag inferida">a conferir</span>' : i.conf === "manual" ? '<span class="tag manual">do manual</span>' : '<span class="tag confirmada">confirmada</span>';
    return `<div class="cal" data-k="${k}"><div>${teclaHTML(k)}</div><div><b>${esc(i.forma)}</b> ${tag}<div class="dica">${esc(i.onde)}</div><div>${esc(i.faz)}</div>
      <input class="escondido" placeholder="O que ela faz no seu aparelho?"></div>
      <div class="botoes"><button class="btn fino verde" data-a="ok">Confere</button><button class="btn fino" data-a="nao">Não é isso</button><button class="btn fino escondido" data-a="salvar">Salvar</button></div></div>`;
  }).join("");
}
$("#listaCal").addEventListener("click", async (ev) => {
  const b = ev.target.closest("button[data-a]"); if (!b) return;
  const card = b.closest(".cal"), k = card.dataset.k, inp = card.querySelector("input");
  if (b.dataset.a === "nao") { inp.classList.remove("escondido"); card.querySelector('[data-a="salvar"]').classList.remove("escondido"); inp.focus(); return; }
  const corpo = { chave: k, confirmada: true };
  if (b.dataset.a === "salvar") { if (!inp.value.trim()) return; corpo.funcao = inp.value.trim(); }
  await api("/api/teclas/calibrar", corpo);
  E.aparelho = await api("/api/aparelho");
  desenharCal();
});

/* ------------------------------------------------------------------ câmera (fase 2) */
$("#bCamera").onclick = async () => { abrir("modalCamera"); await listarCameras(); };
async function listarCameras() {
  try {
    const devs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
    $("#selCam").innerHTML = devs.map((d, i) => `<option value="${d.deviceId}">${esc(d.label || "Câmera " + (i + 1))}</option>`).join("") || "<option>nenhuma câmera</option>";
  } catch { $("#selCam").innerHTML = "<option>sem acesso à câmera</option>"; }
}
$("#bLigarCam").onclick = async () => {
  try {
    if (E.stream) E.stream.getTracks().forEach((t) => t.stop());
    const id = $("#selCam").value;
    E.stream = await navigator.mediaDevices.getUserMedia({ video: id && id.length > 10 ? { deviceId: { exact: id }, width: { ideal: 1920 } } : { width: { ideal: 1920 } } });
    $("#video").srcObject = E.stream;
    await listarCameras();
  } catch (e) { $("#respCam").textContent = "Não consegui ligar a câmera: " + e.message; }
};
async function conferirFoto() {
  const v = $("#video");
  if (!v.videoWidth) { $("#respCam").textContent = "Ligue a câmera primeiro."; return; }
  const c = $("#cFoto"), w = Math.min(1280, v.videoWidth), h = Math.round(v.videoHeight * w / v.videoWidth);
  c.width = w; c.height = h; c.getContext("2d").drawImage(v, 0, 0, w, h);
  $("#respCam").textContent = "Conferindo...";
  const r = await api("/api/camera", { imagem: c.toDataURL("image/jpeg", 0.85), estudo_id: E.estudoId });
  const txt = rico(r.texto || "", []).replace(/^\s*CERTO/, '<span class="certo">CERTO</span>').replace(/^\s*CORRIGIR/, '<span class="corrigir">CORRIGIR</span>');
  $("#respCam").innerHTML = txt;
}
$("#bFoto").onclick = conferirFoto;
$("#chkAuto").onchange = (ev) => { clearInterval(E.camTimer); if (ev.target.checked) E.camTimer = setInterval(conferirFoto, 20000); };

document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") document.querySelectorAll(".modal").forEach((m) => fechar(m.id)); });
iniciar();
