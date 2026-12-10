// Shared preview panel: every title/citation opens the copy we hold (not the live site), with
// the evidence lines highlighted. Response shape: {title, lines:[{n,text,hit}], url?, file?, hits?}
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const root = document.createElement("div");
  root.className = "viewer"; root.id = "viewer"; root.setAttribute("aria-hidden", "true");
  root.innerHTML = `<div class="scrim" data-close></div>
    <aside class="panel" role="dialog" aria-modal="true" aria-labelledby="vTitle">
      <header>
        <div class="row"><h3 id="vTitle"></h3><button class="btn sm" data-close>닫기</button></div>
        <div class="meta" id="vMeta"></div>
        <div class="row" style="align-items:center"><span class="legend"><i></i><span id="vLegend"></span></span><a id="vUrl" target="_blank" rel="noopener">외부 원문 ↗</a></div>
      </header>
      <div class="doc" id="vDoc"></div>
    </aside>`;
  document.body.appendChild(root);
  const $ = (id) => document.getElementById(id);
  let lastFocus = null;
  function close() { root.classList.remove("open"); root.setAttribute("aria-hidden", "true"); lastFocus?.focus?.(); }
  root.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) close(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && root.classList.contains("open")) close(); });

  // opts: {url (fetch), title, meta, legend, numbers:Set<string>, fallback}
  window.openPreview = async function (opts) {
    lastFocus = document.activeElement;
    $("vTitle").textContent = opts.title || "미리보기";
    $("vMeta").textContent = opts.meta || "";
    $("vLegend").textContent = opts.legend || "관련 구절";
    $("vUrl").hidden = true;
    $("vDoc").innerHTML = '<div class="skel" style="margin:16px 24px"></div><div class="skel" style="margin:12px 24px;width:70%"></div>';
    root.classList.add("open"); root.setAttribute("aria-hidden", "false");
    root.querySelector("[data-close]").focus?.();
    try {
      const r = await fetch(opts.url);
      if (!r.ok) throw new Error(r.status);
      const d = await r.json();
      if (d.title && !opts.keepTitle) $("vTitle").textContent = d.title;
      if (d.url || opts.external) { $("vUrl").href = d.url || opts.external; $("vUrl").hidden = false; }
      const nums = opts.numbers || new Set();
      const mark = (t) => esc(t).replace(/(?<![\w\-~])(\d{1,3})(시간|일|회|년|개월|%)?(?![\w\-~])/g,
        (m, n, u) => (nums.has(n) && (u || n.length >= 2)) ? `<mark>${m}</mark>` : m);
      const hits = (d.lines || []).filter((l) => l.hit);
      const files = (d.files || (d.raw ? [{ name: "원본 문서", href: d.raw }] : [])).map((f) => ({
        ...f, kind: f.kind || (/\.pdf($|[?&])/i.test(f.href + f.name) ? "pdf" : /\.hwp($|[?&])/i.test(f.href + f.name) ? "hwp" : null) }));
      const lines = d.lines || [];
      let textHtml = "";
      if (d.note) textHtml += `<p class="vnote">${esc(d.note)}</p>`;
      textHtml += lines.map((l) => `<div class="ln ${l.hit ? "hit" : ""} ${l.hit && l === hits[0] ? "first" : ""} ${l.hit && l === hits[hits.length - 1] ? "last" : ""}"><span class="no">${l.n}</span><span>${l.hit ? mark(l.text) : esc(l.text)}</span></div>`).join("");
      textHtml = textHtml.replace(/<span>(?:── |### )p\.(\d+)(?: ──)?<\/span>/g, '<span class="pg">p.$1</span>');
      // page of the first hit: nearest page marker above it, else the server's guess
      let page = d.page || null;
      const firstIdx = lines.findIndex((l) => l.hit);
      for (let i = firstIdx; i >= 0; i--) { const m = /^(?:── |### )p\.(\d+)/.exec(lines[i]?.text || ""); if (m) { page = +m[1]; break; } }
      const orig = files.find((f) => f.kind);
      const fileBtns = files.length ? `<div class="vfiles">${files.map((f) => `<a class="btn sm" href="${esc(f.href)}" target="_blank" rel="noopener">📎 ${esc(f.name)} 새 창</a>`).join("")}</div>` : "";
      if (orig) {
        $("vDoc").innerHTML = `<div class="vtabs seg"><button type="button" class="on" data-vt="orig">원본 문서</button><button type="button" data-vt="text">추출 텍스트</button></div>${fileBtns}
          <div id="vOrig" class="vorig"><div class="skel" style="margin:16px 24px"></div></div><div id="vText" hidden>${textHtml}</div>`;
        $("vDoc").querySelectorAll("[data-vt]").forEach((b) => b.onclick = () => {
          $("vDoc").querySelectorAll("[data-vt]").forEach((x) => x.classList.toggle("on", x === b));
          $("vOrig").hidden = b.dataset.vt !== "orig"; $("vText").hidden = b.dataset.vt !== "text";
          if (b.dataset.vt === "text") $("vText").querySelector(".hit")?.scrollIntoView({ block: "center" });
        });
        try {
          const { renderOriginal } = await import("/static/docview.js");
          const box = $("vOrig"); box.innerHTML = "";
          const res = await renderOriginal(box, { href: orig.href, kind: orig.kind, page, hits: hits.map((l) => l.text) });
          $("vLegend").textContent = res.highlighted
            ? `원본 ${orig.kind.toUpperCase()} 위에 근거 ${res.highlighted}곳 표시${res.pages.length ? ` · p.${res.pages.join(", ")}` : ""}`
            : "원본에서 같은 문장을 찾지 못했습니다 (추출 텍스트 탭에 표시)";
          box.querySelector(".hl, .hlmark")?.scrollIntoView({ block: "center" });
        } catch (err) {
          $("vOrig").innerHTML = `<p class="vnote">원본을 그리지 못했습니다 (${esc(err.message || err)}). 추출 텍스트를 보여 줍니다.</p>`;
          $("vOrig").hidden = true; $("vText").hidden = false;
          $("vDoc").querySelectorAll("[data-vt]").forEach((x) => x.classList.toggle("on", x.dataset.vt === "text"));
        }
        return;
      }
      $("vDoc").innerHTML = fileBtns + (textHtml || '<p class="empty" style="padding:0 24px">표시할 본문이 없습니다.</p>');
      if (!hits.length) $("vLegend").textContent = "하이라이트할 구절을 찾지 못했습니다 (전문 표시)";
      const first = $("vDoc").querySelector(".hit");
      if (first) first.scrollIntoView({ block: "center" });
    } catch (e) {
      $("vDoc").innerHTML = `<p class="empty" style="padding:0 24px">미리보기를 불러오지 못했습니다 (${esc(e.message)}).</p>` +
        (opts.fallback ? `<div class="ln hit"><span class="no"></span><span>${esc(opts.fallback)}</span></div>` : "");
    }
  };
})();
