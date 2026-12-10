// Render the ORIGINAL document (PDF via pdf.js, HWP via hwp.js) and highlight the evidence on top of it.
// renderOriginal(container, {href, kind, hits: [text], page}) → {highlighted: n, pages: [..]}
const norm = (s) => String(s || "").replace(/[\s ·•|※*#>\-–—_.,:;'"“”‘’()[\]{}<>]/g, "").toLowerCase();

function matcher(hits, minLen = 3) {
  const keys = hits.map(norm).filter((h) => h.length >= 4);
  return (text) => {
    const t = norm(text);
    if (t.length < minLen) return false;
    return keys.some((k) => k.includes(t) || (t.length >= 8 && t.includes(k.slice(0, Math.min(k.length, 24)))));
  };
}

let pdfjs = null;
async function loadPdfjs() {
  if (!pdfjs) {
    pdfjs = await import("/static/vendor/pdfjs/pdf.min.mjs");
    pdfjs.GlobalWorkerOptions.workerSrc = "/static/vendor/pdfjs/pdf.worker.min.mjs";
  }
  return pdfjs;
}

async function renderPdf(container, opts) {
  const lib = await loadPdfjs();
  const doc = await lib.getDocument({ url: opts.href, cMapUrl: "/static/vendor/pdfjs/cmaps/", cMapPacked: true,
    standardFontDataUrl: "/static/vendor/pdfjs/standard_fonts/" }).promise;
  const isHit = matcher(opts.hits || []);
  const n = doc.numPages;
  // pick pages: around the hinted page, else the pages whose text matches the evidence
  let pages = [];
  const scan = opts.page ? [opts.page - 1, opts.page, opts.page + 1] : Array.from({ length: Math.min(n, 80) }, (_, i) => i + 1);
  const found = [];
  for (const p of scan.filter((p) => p >= 1 && p <= n)) {
    const tc = await (await doc.getPage(p)).getTextContent();
    const c = tc.items.filter((it) => isHit(it.str)).length;
    if (c) found.push([p, c]);
  }
  pages = found.sort((a, b) => b[1] - a[1]).slice(0, 4).map((x) => x[0]).sort((a, b) => a - b);
  if (!pages.length) pages = opts.page && opts.page <= n ? [opts.page] : [1];
  const width = Math.min(container.clientWidth - 48, 860);
  let total = 0;
  for (const p of pages) {
    const page = await doc.getPage(p);
    const base = page.getViewport({ scale: 1 });
    const vp = page.getViewport({ scale: width / base.width });
    const wrap = document.createElement("div");
    wrap.className = "pdfpage";
    wrap.style.width = vp.width + "px";
    wrap.style.height = vp.height + "px";
    wrap.innerHTML = `<span class="pgtag">p.${p} / ${n}</span>`;
    const canvas = document.createElement("canvas");
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.floor(vp.width * ratio);
    canvas.height = Math.floor(vp.height * ratio);
    canvas.style.width = vp.width + "px";
    canvas.style.height = vp.height + "px";
    wrap.appendChild(canvas);
    container.appendChild(wrap);
    await page.render({ canvas, canvasContext: canvas.getContext("2d"), viewport: vp,
      transform: ratio !== 1 ? [ratio, 0, 0, ratio, 0, 0] : null }).promise;
    const tc = await page.getTextContent();
    for (const it of tc.items) {
      if (!isHit(it.str)) continue;
      const tx = lib.Util.transform(vp.transform, it.transform);
      const h = Math.hypot(tx[2], tx[3]);
      const box = document.createElement("div");
      box.className = "hl";
      Object.assign(box.style, { left: tx[4] - 2 + "px", top: tx[5] - h - 1 + "px",
        width: it.width * vp.scale + 4 + "px", height: h + 4 + "px" });
      box.title = it.str;
      wrap.appendChild(box);
      total++;
    }
  }
  return { highlighted: total, pages, numPages: n };
}

function loadScript(src) {
  return new Promise((ok, fail) => {
    if (document.querySelector(`script[src="${src}"]`)) return ok();
    const s = document.createElement("script");
    s.src = src; s.onload = ok; s.onerror = fail;
    document.head.appendChild(s);
  });
}

async function renderHwp(container, opts) {
  await loadScript("/static/vendor/hwpjs/hwp.bundle.js");
  const buf = new Uint8Array(await (await fetch(opts.href)).arrayBuffer());
  const host = document.createElement("div");
  host.className = "hwphost";
  container.appendChild(host);
  const bytes = window.HWPjs.undistribute(buf); // 배포용 문서(ViewText, AES) → 일반 HWP
  new window.HWPjs.Viewer(host, bytes, { type: "array" });
  const isHit = matcher(opts.hits || [], 5);
  const walker = document.createTreeWalker(host, NodeFilter.SHOW_TEXT);
  const found = [];
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (isHit(node.textContent)) found.push(node);
  }
  // keep only the densest stretch of the document: the evidence is one place, not every "법무부"
  const tops = found.map((n) => { const r = n.parentElement.getBoundingClientRect(); return r.top + window.scrollY; });
  const order = tops.map((t, i) => i).sort((a, b) => tops[a] - tops[b]);
  const span = 1400;
  let best = [0, 0];
  for (let i = 0, j = 0; i < order.length; i++) {
    while (tops[order[i]] - tops[order[j]] > span) j++;
    if (i - j + 1 > best[1] - best[0]) best = [j, i + 1];
  }
  const keep = new Set(order.slice(best[0], best[1]));
  let total = 0;
  found.forEach((node, i) => {
    if (!keep.has(i)) return;
    const m = document.createElement("mark");
    m.className = "hlmark";
    node.parentNode.replaceChild(m, node);
    m.appendChild(node);
    total++;
  });
  return { highlighted: total, pages: [], numPages: host.querySelectorAll(".hwp-page").length };
}

export async function renderOriginal(container, opts) {
  if (opts.kind === "pdf") return renderPdf(container, opts);
  if (opts.kind === "hwp") return renderHwp(container, opts);
  throw new Error("unsupported");
}
