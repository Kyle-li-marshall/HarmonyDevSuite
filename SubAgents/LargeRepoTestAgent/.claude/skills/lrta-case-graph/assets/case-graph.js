"use strict";
(() => {
  const D = window.CASE_LENS;
  if (!D) {
    document.body.textContent = "图数据加载失败：缺少 data/case-lens.data.js";
    return;
  }
  const $ = id => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const svg = $("graph"), world = $("world"), app = $("app");
  const cases = new Map(D.cases.map(c => [c.id, c]));
  const idx = D.index, modules = D.repoMap.modules;
  const fmt = n => Number(n).toLocaleString("zh-CN");
  const moduleOf = u => idx[u]?.[3];
  const pair = (s, d) => JSON.stringify([s, d]);
  const binding = c => c.nodes.filter(n => n.provenance.includes("binding")).map(n => n.uid);
  const allCaseNodes = c => new Set([...c.nodes.map(n => n.uid), ...(c.chains || []).flatMap(ch => ch.steps.map(s => s.u))]);
  const anchorEdges = c => c.anchor_edges || (c.chains || []).flatMap(ch => ch.steps.slice(1).flatMap((s, i) =>
    s.o === ch.steps[i].o + 1 && s.u !== ch.steps[i].u ? [{ s: ch.steps[i].u, d: s.u }] : []));
  const active = () => D.cases.filter(c => selected.has(c.id));
  let selected = new Set(), open = new Set(), extra = new Set(), localOpen = new Set();
  let view = "map", limit = D.display?.functions_per_module || 28, hover = null, focused = null;
  let nodes = new Map(), edges = [], gesture = null;
  const positions = new Map(), cameras = new Map(), columnCounts = new Map();

  function el(tag, text, cls) {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  }
  function se(tag, attrs = {}, text) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function icon(name) {
    const n = el("img");
    n.src = `icons/${name}.svg`;
    n.alt = "";
    return n;
  }
  const measure = document.createElement("canvas").getContext("2d");
  const fontFamily = getComputedStyle(document.body).fontFamily;
  function textWidth(text, size = 12, weight = 400) {
    measure.font = `${weight} ${size}px ${fontFamily}`;
    return measure.measureText(text).width;
  }
  function shorten(text, width, size = 12, weight = 400) {
    const chars = Array.from(String(text));
    if (textWidth(chars.join(""), size, weight) <= width) return chars.join("");
    while (chars.length && textWidth(chars.join("") + "…", size, weight) > width) chars.pop();
    return chars.join("") + "…";
  }
  function titleLines(text, width) {
    const chars = Array.from(text);
    let line = "";
    while (chars.length) {
      if (line && textWidth(line + chars[0], 12, 600) > width) {
        const wordBreak = line.lastIndexOf(" ");
        if (wordBreak >= line.length / 2) {
          return [line.slice(0, wordBreak), shorten(line.slice(wordBreak + 1) + chars.join(""), width, 12, 600)];
        }
        return [line, shorten(chars.join(""), width, 12, 600)];
      }
      line += chars.shift();
    }
    return [line];
  }
  function text(g, value, x, y, cls = "") { g.append(se("text", { x, y, class: cls }, value)); }
  function saveURL() {
    const q = new URLSearchParams({ view, limit });
    if (selected.size) q.set("cases", [...selected].join(","));
    if (open.size) q.set("open", [...open].join(","));
    if (localOpen.size) q.set("local", [...localOpen].join(","));
    history.replaceState(null, "", "#" + q);
  }
  function restore() {
    const q = new URLSearchParams(location.hash.slice(1));
    view = q.get("view") === "case" ? "case" : "map";
    selected = new Set((q.get("cases") || "").split(",").filter(id => cases.has(id)));
    open = new Set((q.get("open") || "").split(",").filter(id => modules.some(m => m.id === id)));
    localOpen = new Set((q.get("local") || "").split(",").filter(id => cases.has(id)));
    if (Number(q.get("limit")) > 0) limit = Math.min(500, Number(q.get("limit")));
    if (![...$("limit").options].some(o => +o.value === limit)) $("limit").add(new Option(limit, limit));
    $("limit").value = limit;
  }
  function visibleCases() {
    const query = $("search").value.toLowerCase(), status = $("status-filter").value;
    return D.cases.filter(c => (status === "all" || c.status === status) && (c.id + " " + c.title).toLowerCase().includes(query));
  }
  function renderList() {
    const list = $("cases"), scroll = list.scrollTop;
    const focusCase = list.contains(document.activeElement) ? document.activeElement.getAttribute("aria-label") : null;
    list.replaceChildren();
    $("case-count").textContent = `${selected.size} / ${D.cases.length}`;
    $("selection-note").textContent = selected.size ? `已选 ${selected.size} 条用例` : `${D.cases.length} 条已交付用例`;
    for (const c of visibleCases()) {
      const row = el("label", undefined, "case-row"), check = el("input"), body = el("div");
      row.dataset.case = c.id;
      check.type = "checkbox";
      check.checked = selected.has(c.id);
      check.setAttribute("aria-label", c.id);
      check.onchange = () => {
        if (check.checked) selected.add(c.id);
        else selected.delete(c.id);
        hover = null;
        render();
      };
      const meta = el("div", undefined, "case-meta");
      meta.append(el("span", c.status === "complete" ? "完整绑定" : "部分绑定", "case-state " + c.status),
        el("span", `${c.tp_count} 测试点`), el("span", `${c.metrics.files} 文件`), el("span", `${c.metrics.functions ?? "—"} 函数`));
      body.append(el("div", c.id, "case-id"), el("div", c.title, "case-title"), meta);
      row.append(check, body);
      row.onmouseenter = () => { hover = selected.has(c.id) ? c.id : null; highlight(); };
      row.onmouseleave = () => { hover = null; highlight(); };
      list.append(row);
      if (focusCase === c.id) check.focus({ preventScroll: true });
    }
    if (!list.children.length) list.append(el("div", "没有匹配的用例", "empty"));
    list.scrollTop = scroll;
  }
  function renderMetrics() {
    const units = new Set(active().flatMap(binding));
    const counts = {
      cases: selected.size,
      files: new Set([...units].map(u => idx[u][2])).size,
      functions: [...units].filter(u => idx[u][1] === "function").length,
      units: [...units].filter(u => ["function", "class"].includes(idx[u][1])).length,
    };
    for (const [key, value] of Object.entries(counts)) {
      const den = key === "cases" ? D.cases.length : D.repo[key], percent = den ? value / den * 100 : 0;
      $("m-" + key).textContent = fmt(value);
      $("d-" + key).textContent = den === undefined ? "索引分母未提供" :
        `/ ${fmt(den)} ${key === "cases" ? "条交付用例" : "个索引" + ({ files: "文件", functions: "函数", units: "单元" }[key])} · ${value && percent < .1 ? "<0.1" : percent.toFixed(1)}%`;
    }
  }

  // The camera uses viewport pixels. Graph rebuilds never implicitly reset it.
  function camera() { return cameras.get(view); }
  function transform() {
    const c = camera();
    if (!c) return;
    world.setAttribute("transform", `translate(${c.x} ${c.y}) scale(${c.zoom})`);
    $("zoom-value").textContent = Math.round(c.zoom * 100) + "%";
  }
  function fit(initial = false) {
    const all = [...nodes.values()], box = svg.getBoundingClientRect();
    const minX = Math.min(0, ...all.map(n => n.x)) - 24, minY = Math.min(0, ...all.map(n => n.y)) - 30;
    const width = Math.max(300, ...all.map(n => n.x + n.w)) - minX + 24;
    const height = Math.max(180, ...all.map(n => n.y + n.h)) - minY + 60;
    const zoom = Math.min(1, Math.max(initial ? .8 : .05, Math.min(box.width / width, box.height / height)));
    cameras.set(view, { zoom, x: Math.max(12, (box.width - width * zoom) / 2) - minX * zoom, y: Math.max(20, Math.min(60, (box.height - height * zoom) / 2)) - minY * zoom });
    transform();
  }
  function zoomAt(value, x, y) {
    const c = camera();
    if (!c || gesture) return;
    const next = Math.max(.05, Math.min(3, value));
    c.x = x - (x - c.x) * next / c.zoom;
    c.y = y - (y - c.y) * next / c.zoom;
    c.zoom = next;
    transform();
  }
  function zoomCenter(factor, absolute = false) {
    const box = svg.getBoundingClientRect();
    zoomAt(absolute ? factor : camera().zoom * factor, box.width / 2, box.height / 2);
  }
  function worldPoint(event) {
    const p = svg.createSVGPoint();
    p.x = event.clientX; p.y = event.clientY;
    return p.matrixTransform(world.getScreenCTM().inverse());
  }
  function edgePath(e) {
    const a = nodes.get(e.s), b = nodes.get(e.d);
    if (e.s === e.d) return `M ${a.x + a.w - 20} ${a.y} C ${a.x + a.w + 36} ${a.y - 35} ${a.x + a.w + 36} ${a.y + 40} ${a.x + a.w} ${a.y + 28}`;
    if (Math.abs(a.x - b.x) > a.w + 12) {
      const right = b.x > a.x, x = a.x + (right ? a.w : 0), bx = b.x + (right ? 0 : b.w);
      const y = a.y + a.h / 2, by = b.y + b.h / 2, bend = Math.max(30, Math.abs(bx - x) / 2);
      return `M ${x} ${y} C ${x + (right ? bend : -bend)} ${y} ${bx + (right ? -bend : bend)} ${by} ${bx} ${by}`;
    }
    const down = b.y >= a.y, x = a.x + a.w / 2, bx = b.x + b.w / 2;
    const y = a.y + (down ? a.h : 0), by = b.y + (down ? 0 : b.h);
    return `M ${x} ${y} C ${x} ${(y + by) / 2} ${bx} ${(y + by) / 2} ${bx} ${by}`;
  }
  function updateEdges() { for (const e of edges) e.dom.setAttribute("d", edgePath(e)); }

  // One pointer controller owns both node dragging and background panning.
  svg.addEventListener("pointerdown", event => {
    if (event.button !== 0 || gesture) return;
    const group = event.target.closest(".map-node"), n = group && nodes.get(group.dataset.key);
    const c = camera();
    gesture = { id: event.pointerId, n, start: worldPoint(event), cx: event.clientX, cy: event.clientY,
      x: n ? n.x : c.x, y: n ? n.y : c.y, moved: false };
    svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener("pointermove", event => {
    if (!gesture || gesture.id !== event.pointerId) return;
    const g = gesture, dx = event.clientX - g.cx, dy = event.clientY - g.cy;
    if (Math.hypot(dx, dy) > 4) g.moved = true;
    if (!g.moved) return;
    svg.classList.add("is-dragging");
    if (g.n) {
      const p = worldPoint(event);
      g.n.x = g.x + p.x - g.start.x; g.n.y = g.y + p.y - g.start.y;
      positions.set(view + "|" + g.n.key, { x: g.n.x, y: g.n.y });
      g.n.dom.setAttribute("transform", `translate(${g.n.x} ${g.n.y})`);
      updateEdges();
    } else {
      Object.assign(camera(), { x: g.x + dx, y: g.y + dy });
      transform();
    }
  });
  function finishGesture(event) {
    if (!gesture || gesture.id !== event.pointerId) return;
    const saved = gesture;
    gesture = null;
    svg.classList.remove("is-dragging");
    if (svg.hasPointerCapture(saved.id)) svg.releasePointerCapture(saved.id);
    // Capture retargets click to SVG, so activation uses the saved node.
    if (event.type === "pointerup" && !saved.moved && saved.n) activate(saved.n);
  }
  for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) svg.addEventListener(event, finishGesture);
  svg.addEventListener("wheel", event => {
    event.preventDefault();
    const box = svg.getBoundingClientRect();
    const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? box.height : 1);
    zoomAt(camera().zoom * Math.exp(-Math.max(-200, Math.min(200, delta)) * .002), event.clientX - box.x, event.clientY - box.y);
  }, { passive: false });

  function activate(n) {
    focused = n;
    if (n.type === "module") open.has(n.id) ? open.delete(n.id) : open.add(n.id);
    else if (n.type === "case") localOpen.has(n.id) ? localOpen.delete(n.id) : localOpen.add(n.id);
    else for (const c of active()) for (const e of [...anchorEdges(c), ...(c.call_edges || [])]) {
      if (e.s === n.id || e.d === n.id) {
        extra.add(e.s); extra.add(e.d); open.add(moduleOf(e.s)); open.add(moduleOf(e.d));
      }
    }
    renderGraph();
    detail(n);
    saveURL();
  }
  function nodeDOM(n) {
    const g = se("g", { class: `map-node ${n.type}-node ${n.hit ? "hit" : ""} ${n.anchorOnly ? "anchor-only" : ""}`,
      "data-key": n.key, transform: `translate(${n.x} ${n.y})`, tabindex: 0, role: "button", "aria-label": n.full || n.label });
    g.append(se("rect", { width: n.w, height: n.h, class: "node-body" }));
    g.append(se("rect", { x: 0, y: 16, width: 3, height: n.h - 32, rx: 1.5, class: "node-accent" }));
    g.append(se("title", {}, n.full || n.label));
    if (n.type === "case") {
      text(g, shorten(n.id, n.w - 40, 10), 16, 21, "small");
      titleLines(n.label, n.w - 32).forEach((line, i) => text(g, line, 16, 43 + i * 18, "node-title"));
      text(g, n.sub, 16, n.h - 14, "small");
    } else {
      text(g, n.type === "module" ? "模块" : n.kind === "class" ? "类" : n.kind === "function" ? "函数" : "文件", 16, 20, "node-type");
      text(g, shorten(n.label, n.w - 32, 12, 600), 16, 41, "node-title");
      text(g, shorten(n.sub, n.w - 32, 10), 16, n.h - 12, "small");
    }
    if (n.type !== "function") {
      const expanded = n.type === "module" ? open.has(n.id) : localOpen.has(n.id);
      g.setAttribute("aria-expanded", String(expanded));
      text(g, expanded ? "−" : "+", n.w - 23, 21, "node-action");
    }
    if ($("shared").checked && n.shared) g.append(se("circle", { cx: n.w - 16, cy: 17, r: 4, class: "shared-dot" }));
    g.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault(); activate(n); nodes.get(n.key)?.dom.focus();
      }
    });
    // Assistive technologies may dispatch click without a pointer sequence.
    g.addEventListener("click", event => { if (event.detail === 0) activate(n); });
    n.dom = g;
    return g;
  }

  function renderGraph() {
    nodes = new Map(); edges = [];
    for (const id of ["nodes", "edges", "groups"]) $(id).replaceChildren();
    const chosen = active(), relevant = view === "map" ? chosen : chosen.filter(c => localOpen.has(c.id));
    const union = new Set(relevant.flatMap(c => [...allCaseNodes(c)])), bound = new Set(relevant.flatMap(binding));
    const hitModules = new Set([...bound].map(moduleOf)), wanted = new Map(), counts = new Map();
    for (const u of union) {
      const m = moduleOf(u);
      if (!wanted.has(m)) wanted.set(m, []);
      wanted.get(m).push(u);
    }
    for (const c of relevant) for (const u of allCaseNodes(c)) counts.set(u, (counts.get(u) || 0) + 1);
    const visible = new Set();
    let omitted = 0;
    for (const [m, us] of wanted) {
      if (!open.has(m)) continue;
      const sorted = [...us].sort((a, b) => (counts.get(b) || 0) - (counts.get(a) || 0) || a.localeCompare(b));
      const take = new Set([...sorted.slice(0, limit), ...sorted.filter(u => extra.has(u))]);
      for (const u of take) visible.add(u);
      omitted += sorted.length - take.size;
    }
    if (view === "case" && $("candidates").checked) {
      const seeds = new Set(visible);
      for (const c of relevant) for (const e of c.expanded_edges || []) if (seeds.has(e.s)) visible.add(e.d);
    }
    const relations = new Map();
    for (const c of relevant) {
      const families = [["anchor", anchorEdges(c)], ["call", c.call_edges || []]];
      if (view === "case" && $("candidates").checked) families.push(["candidate", c.expanded_edges || []]);
      for (const [kind, es] of families) for (const e of es) relations.set(kind + pair(e.s, e.d), { ...e, kind });
    }
    const connected = new Set();
    for (const e of relations.values()) if (visible.has(e.s) && visible.has(e.d)) { connected.add(e.s); connected.add(e.d); }
    const put = n => {
      Object.assign(n, positions.get(view + "|" + n.key) || {});
      nodes.set(n.key, n);
    };
    const group = (title, x, y, width) => {
      $("groups").append(se("text", { x, y, class: "group-label" }, title));
      $("groups").append(se("line", { x1: x, x2: x + width, y1: y + 12, y2: y + 12, class: "group-line" }));
    };
    if (!columnCounts.has(view)) columnCounts.set(view, Math.max(1, Math.min(4, Math.floor((svg.clientWidth - 48) / 244))));
    const cols = columnCounts.get(view), gapX = 246, gapY = 102, w = 222, h = 80;
    let y = 28;
    if (view === "case") {
      chosen.forEach((c, i) => put({ key: "C|" + c.id, id: c.id, type: "case", label: c.title, full: c.id + " · " + c.title,
        sub: `${c.tp_count} 测试点 · ${c.metrics.files} 文件 · ${localOpen.has(c.id) ? "已展开" : "未展开"}`,
        x: i % cols * gapX, y: Math.floor(i / cols) * 136 + y, w, h: 114, hit: true }));
      y += Math.ceil(chosen.length / cols) * 136 + 36;
    }
    const allModules = view === "map" ? modules : modules.filter(m => wanted.has(m.id));
    const hit = allModules.filter(m => hitModules.has(m.id)), rest = allModules.filter(m => !hitModules.has(m.id));
    const hitCols = Math.max(1, Math.min(cols, 2)), restCols = hit.length ? 2 : cols;
    const restX = hit.length ? hitCols * gapX + 56 : 0;
    const moduleNode = (m, x, top, isHit) => put({ key: "M|" + m.id, id: m.id, type: "module", label: m.name,
      sub: `${fmt(m.files)} 文件${wanted.has(m.id) ? " · " + wanted.get(m.id).length + " 关联单元" : ""}`,
      x, y: top, w, h, hit: isHit });
    if (hit.length) group(`命中模块  ${hit.length}`, 0, y - 20, hitCols * gapX - 24);
    hit.forEach((m, i) => moduleNode(m, i % hitCols * gapX, y + Math.floor(i / hitCols) * gapY, true));
    if (rest.length) group(hit.length ? `其他索引模块  ${rest.length}` : `全仓索引模块  ${rest.length}`, restX, y - 20, restCols * gapX - 24);
    rest.forEach((m, i) => moduleNode(m, restX + i % restCols * gapX, y + Math.floor(i / restCols) * gapY, false));
    // Related units start below the hit modules, independent of the tall rest group.
    let unitY = y + Math.ceil(hit.length / hitCols) * gapY + 48;
    const unitCols = hit.length ? hitCols : cols;
    const placeUnits = (us, name) => {
      if (!us.length) return;
      group(`${name}  ${us.length}`, 0, unitY - 20, unitCols * gapX - 24);
      us.sort((a, b) => String(moduleOf(a)).localeCompare(String(moduleOf(b))) || idx[a][2].localeCompare(idx[b][2]) || idx[a][4] - idx[b][4]);
      us.forEach((u, i) => {
        const data = idx[u];
        put({ key: "F|" + u, id: u, type: "function", kind: data[1], label: data[0],
          full: `${data[0]} · ${data[2]}:${data[4]}-${data[5]}`, sub: `${data[2].split("/").pop()} : ${data[4]}–${data[5]}`,
          x: i % unitCols * gapX, y: unitY + Math.floor(i / unitCols) * gapY, w, h,
          hit: bound.has(u), anchorOnly: !bound.has(u), shared: (counts.get(u) || 0) > 1 });
      });
      unitY += Math.ceil(us.length / unitCols) * gapY + 48;
    };
    placeUnits([...visible].filter(u => idx[u] && connected.has(u)), "关联单元");
    placeUnits([...visible].filter(u => idx[u] && !connected.has(u)), "未显示关系的单元");
    const addEdge = (s, d, kind, raw) => {
      if (nodes.has(s) && nodes.has(d)) edges.push({ s, d, kind, raw });
    };
    if (view === "map") {
      const pairs = new Set();
      for (const c of D.cases) for (const e of anchorEdges(c)) {
        const a = moduleOf(e.s), b = moduleOf(e.d), key = pair(...[a, b].sort());
        if (a !== b && !pairs.has(key) && nodes.has("M|" + a) && nodes.has("M|" + b)) {
          addEdge("M|" + a, "M|" + b, "anchor", e);
          edges[edges.length - 1].modulePair = key; pairs.add(key);
        }
      }
    }
    for (const u of visible) addEdge("M|" + moduleOf(u), "F|" + u, "belongs");
    for (const e of relations.values()) addEdge("F|" + e.s, "F|" + e.d, e.kind, e);
    if (view === "case") for (const c of relevant) for (const m of new Set([...allCaseNodes(c)].map(moduleOf))) addEdge("C|" + c.id, "M|" + m, "belongs");
    for (const e of edges) {
      e.dom = se("path", { class: "map-edge " + e.kind, d: edgePath(e), "data-source": e.s, "data-target": e.d,
        ...(["call", "candidate"].includes(e.kind) ? { "marker-end": "url(#arrow)" } : {}) });
      $("edges").append(e.dom);
    }
    for (const n of nodes.values()) $("nodes").append(nodeDOM(n));
    if (!cameras.has(view)) fit(true); else transform();
    $("graph-empty").hidden = nodes.size > 0;
    $("scope-label").textContent = view === "map" ? "模块关系" : "用例关系";
    const staticCount = chosen.some(c => !Object.hasOwn(c, "call_edges")) ? "未采集" : new Set(chosen.flatMap(c => (c.call_edges || []).map(e => pair(e.s, e.d)))).size + " 对";
    const anchors = new Set(chosen.flatMap(c => anchorEdges(c).map(e => pair(e.s, e.d)))).size;
    $("statusbar").textContent = `${nodes.size} 个可见节点 · 静态调用候选 ${staticCount} · 锚点顺序 ${anchors} 对 · 展开未显示 ${omitted} 个 · 跳过 ${D.skipped_tasks?.length || 0} 个任务`;
    highlight();
  }
  function highlight() {
    const c = hover ? cases.get(hover) : null, units = c ? allCaseNodes(c) : new Set(), mods = new Set([...units].map(moduleOf));
    const relations = c ? new Set([...anchorEdges(c), ...(c.call_edges || [])].map(e => pair(e.s, e.d))) : new Set();
    const modulePairs = c ? new Set(anchorEdges(c).map(e => pair(...[moduleOf(e.s), moduleOf(e.d)].sort()))) : new Set();
    for (const n of nodes.values()) {
      const yes = !!c && (n.type === "module" ? mods.has(n.id) : n.type === "case" ? n.id === c.id : units.has(n.id));
      n.dom.classList.toggle("is-focus", yes); n.dom.classList.toggle("is-dim", !!c && !yes);
      n.dom.classList.toggle("is-selected", focused?.key === n.key);
    }
    for (const e of edges) {
      const yes = !!c && (e.modulePair ? modulePairs.has(e.modulePair) : e.kind === "belongs" ?
        (e.d.startsWith("F|") ? units.has(e.d.slice(2)) : e.s === "C|" + c.id) : relations.has(pair(e.s.slice(2), e.d.slice(2))));
      e.dom.classList.toggle("is-focus", yes); e.dom.classList.toggle("is-dim", !!c && !yes);
    }
  }
  function detail(n) {
    const pane = $("detail"); pane.replaceChildren();
    const kind = el("div", undefined, "detail-kind");
    kind.append(icon(n?.type === "module" ? "blocks" : n?.type === "function" ? "file-code-2" : "route"),
      el("span", n ? ({ module: "索引模块", case: "绑定用例", function: "源码单元" }[n.type]) : "当前交付"));
    pane.append(kind, el("h2", n ? n.label : "绑定概览"));
    const facts = rows => {
      const dl = el("dl");
      for (const [key, value] of rows) dl.append(el("dt", key), el("dd", String(value)));
      pane.append(dl);
    };
    if (!n) {
      pane.append(el("p", `${D.cases.length} 条用例的源码绑定与关系`));
      facts([["完整测试点", D.selection_metrics?.complete_points ?? "—"], ["绑定函数", D.selection_metrics?.functions ?? "—"],
        ["绑定类", D.selection_metrics?.classes ?? "—"], ["去重引用行", D.selection_metrics?.cited_lines ?? "—"],
        ["共享绑定单元", D.selection_metrics?.shared_units ?? "—"], ["跳过任务", D.skipped_tasks?.length || 0]]);
      pane.append(el("h3", "索引范围"));
      facts([["文件", fmt(D.repo.files)], ["函数", fmt(D.repo.functions)], ["模块", modules.length]]);
      if (D.skipped_tasks?.length) {
        const det = el("details"); det.append(el("summary", "未交付任务"));
        for (const t of D.skipped_tasks) det.append(el("p", t.task_id + " · " + t.reason, "path"));
        pane.append(det);
      }
      const coverage = el("details"); coverage.append(el("summary", "索引采集范围"), el("pre", JSON.stringify(D.repo.index_coverage || {}, null, 2)));
      pane.append(coverage);
    } else if (n.type === "module") {
      const m = modules.find(m => m.id === n.id);
      facts([["索引文件", m.files], ["索引函数", m.functions ?? "—"], ["索引类", m.classes ?? "—"]]);
      const files = new Set(active().flatMap(binding).filter(u => moduleOf(u) === n.id).map(u => idx[u][2]));
      pane.append(el("h3", `已选用例关联文件 (${files.size})`));
      for (const path of [...files].sort()) {
        const item = el("div", undefined, "file-item");
        item.append(el("strong", path.split("/").pop()), el("p", path, "path")); pane.append(item);
      }
    } else if (n.type === "case") {
      const c = cases.get(n.id); pane.append(el("p", c.id, "path"));
      facts([["原测试点", c.tp_count], ["关联文件", c.metrics.files], ["绑定函数", c.metrics.functions ?? "—"]]);
      for (const t of c.tps) { const a = el("article"); a.append(el("h3", t.id), el("p", t.description)); pane.append(a); }
    } else {
      const data = idx[n.id]; pane.append(el("p", `${data[2]}:${data[4]}–${data[5]}`, "path"));
      const matches = active().flatMap(c => c.claims.filter(cl => (cl.us || [cl.u]).includes(n.id)).map(cl => ({ c, cl })));
      pane.append(el("h3", `绑定引文 (${matches.length})`));
      for (const { c, cl } of matches) {
        const a = el("article");
        a.append(el("h3", c.id + " / " + cl.tp), el("p", cl.c), el("p", `${cl.st} · 引用 ${cl.ls}–${cl.le} · 窗口 ${cl.w?.join("–")}`, "path"), el("pre", cl.q));
        pane.append(a);
      }
      if (!matches.length) pane.append(el("p", "锚点或候选关联；无已选测试点的绑定引文。", "path"));
    }
  }
  function render() {
    renderList(); renderMetrics();
    document.querySelectorAll("[data-view]").forEach(b => b.setAttribute("aria-pressed", b.dataset.view === view));
    $("candidates").disabled = view !== "case";
    renderGraph();
    if (focused && !nodes.has(focused.key)) focused = null;
    detail(focused); saveURL();
  }
  function reset() {
    selected.clear(); open.clear(); extra.clear(); localOpen.clear(); positions.clear(); cameras.clear(); columnCounts.clear();
    hover = null; focused = null; view = "map";
    limit = D.display?.functions_per_module || 28; $("limit").value = limit;
    $("search").value = ""; $("status-filter").value = "all";
    $("candidates").checked = false; $("shared").checked = true;
    app.className = "app" + (innerWidth <= 900 ? " hide-left hide-right" : "");
    document.body.classList.remove("top-hidden"); render();
    history.replaceState(null, "", location.pathname + location.search);
  }
  $("search").oninput = renderList; $("status-filter").onchange = renderList;
  $("select-visible").onclick = () => { visibleCases().forEach(c => selected.add(c.id)); hover = null; render(); };
  $("clear").onclick = () => { selected.clear(); hover = null; render(); };
  $("reset").onclick = reset;
  $("limit").onchange = () => { limit = +$("limit").value; render(); };
  $("candidates").onchange = render; $("shared").onchange = render;
  document.querySelectorAll("[data-view]").forEach(b => b.onclick = () => { view = b.dataset.view; hover = null; render(); });
  for (const side of ["left", "right"]) {
    $("toggle-" + side).onclick = () => {
      app.classList.toggle("hide-" + side);
      if (innerWidth <= 900) app.classList.add("hide-" + (side === "left" ? "right" : "left"));
    };
    $("close-" + side).onclick = () => app.classList.add("hide-" + side);
  }
  $("pick-cases").onclick = () => { app.classList.remove("hide-left"); app.classList.add("hide-right"); };
  $("toggle-top").onclick = () => document.body.classList.toggle("top-hidden");
  $("fit").onclick = () => fit();
  $("zoom-in").onclick = () => zoomCenter(1.2); $("zoom-out").onclick = () => zoomCenter(1 / 1.2);
  $("zoom-value").onclick = () => zoomCenter(1, true);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") { hover = null; highlight(); if (innerWidth <= 900) app.classList.add("hide-left", "hide-right"); }
  });
  const identity = $("identity"), snapshot = el("span", `${D.repo_id} / ${D.snapshot}`);
  identity.title = snapshot.textContent; identity.append(icon("git-branch"), snapshot);
  if (innerWidth <= 900) app.classList.add("hide-left", "hide-right");
  restore(); render();
})();
