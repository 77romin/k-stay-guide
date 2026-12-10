// K-Stay UI localization (ko / en / vi / zh).
// The dictionary (/static/i18n-dict.json, built by scripts/build_i18n.py with Qwen) is keyed by the
// Korean UI text. This script swaps matching text nodes and attributes, including content rendered
// later (answers, tables, the viewer) via a MutationObserver. Keys with {0}… match interpolated text.
// User data (answers, official excerpts, community posts) never matches a key, so it is left as is.
(function () {
  const LANGS = ["ko", "en", "vi", "zh"];
  const NAMES = { ko: "한국어", en: "English", vi: "Tiếng Việt", zh: "中文" };
  const ATTRS = ["placeholder", "aria-label", "title", "alt"];
  const HANGUL = /[가-힣]/;
  const pick = () => {
    const saved = localStorage.getItem("kstay.lang");
    if (LANGS.includes(saved)) return saved;
    const nav = (navigator.language || "ko").slice(0, 2).toLowerCase();
    return LANGS.includes(nav) ? nav : "en";
  };
  let lang = pick();
  let dict = {};
  let patterns = [];
  const orig = new WeakMap(); // text node -> original Korean text
  const origAttr = new WeakMap(); // element -> {attr: original}

  const esc = (s) => s.replace(/[.*+?^$()|[\]\\{}]/g, "\\$&");
  const norm = (s) => s.replace(/\s+/g, " ").trim();

  function tr(ko) {
    if (lang === "ko" || !ko || !HANGUL.test(ko)) return null;
    const k = norm(ko);
    const i = LANGS.indexOf(lang) - 1;
    if (dict[k]) return dict[k][i] || null;
    for (const p of patterns) {
      const m = k.match(p.re);
      if (m) {
        const t = dict[p.key][i];
        return t ? t.replace(/\{(\d)\}/g, (_, n) => m[+n + 1] ?? "") : null;
      }
    }
    return null;
  }

  function fixText(node) {
    if (!orig.has(node)) {
      if (!HANGUL.test(node.nodeValue)) return;
      orig.set(node, node.nodeValue);
    }
    const base = orig.get(node);
    const t = tr(base);
    const want = t ? base.match(/^\s*/)[0] + t + base.match(/\s*$/)[0] : base;
    if (node.nodeValue !== want) node.nodeValue = want;
  }

  function fixAttrs(el) {
    let saved = origAttr.get(el);
    for (const a of ATTRS) {
      if (!el.hasAttribute(a)) continue;
      if (!saved) { saved = {}; origAttr.set(el, saved); }
      if (!(a in saved)) {
        const v = el.getAttribute(a);
        if (!HANGUL.test(v)) continue;
        saved[a] = v;
      }
      const want = tr(saved[a]) || saved[a];
      if (el.getAttribute(a) !== want) el.setAttribute(a, want);
    }
  }

  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "CODE", "PRE"]);
  function walk(root) {
    if (root.nodeType === 3) {
      if (!SKIP.has(root.parentNode?.nodeName) && !root.parentElement?.closest("[data-no-i18n]")) fixText(root);
      return;
    }
    if (root.nodeType !== 1 || SKIP.has(root.nodeName) || root.closest("[data-no-i18n]")) return;
    fixAttrs(root);
    const tw = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => (n.nodeType === 1 && (SKIP.has(n.nodeName) || n.hasAttribute("data-no-i18n")))
        ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
    });
    for (let n = tw.nextNode(); n; n = tw.nextNode()) n.nodeType === 3 ? fixText(n) : fixAttrs(n);
  }

  let busy = false;
  const mo = new MutationObserver((list) => {
    if (busy) return;
    busy = true;
    for (const m of list) {
      if (m.type === "characterData") { orig.delete(m.target); fixText(m.target); }
      else m.addedNodes.forEach(walk);
    }
    mo.takeRecords();
    busy = false;
  });

  function switcher() {
    const host = document.querySelector("header nav") || document.querySelector("header");
    if (!host || host.querySelector(".lang-switch")) return;
    const sel = document.createElement("select");
    sel.className = "lang-switch";
    sel.setAttribute("data-no-i18n", "");
    sel.setAttribute("aria-label", "Language / 언어 / Ngôn ngữ / 语言");
    sel.innerHTML = LANGS.map((l) => `<option value="${l}">${NAMES[l]}</option>`).join("");
    sel.value = lang;
    sel.style.cssText = "margin-left:12px;height:32px;padding:0 8px;border-radius:8px;border:1px solid rgba(0,0,0,.15);" +
      "background:#fff;color:#111;font:inherit;font-size:13px;cursor:pointer;flex:none;align-self:center";
    sel.addEventListener("change", () => window.setUiLang(sel.value));
    host.appendChild(sel);
  }

  window.UI_LANG = () => lang;
  window.setUiLang = (l) => {
    if (!LANGS.includes(l)) return;
    lang = l;
    localStorage.setItem("kstay.lang", l);
    document.documentElement.lang = l;
    busy = true;
    walk(document.body);
    const root = document.documentElement;
    if (!root.dataset.title) root.dataset.title = document.title;
    document.title = tr(root.dataset.title) || root.dataset.title;
    mo.takeRecords();
    busy = false;
  };

  fetch("/static/i18n-dict.json").then((r) => r.json()).then((d) => {
    dict = d;
    patterns = Object.keys(d).filter((k) => /\{\d\}/.test(k)).sort((a, b) => b.length - a.length).map((key) => ({
      key, re: new RegExp("^" + key.split(/\{\d\}/).map(esc).join("(.+?)") + "$"),
    }));
    const start = () => {
      switcher();
      window.setUiLang(lang);
      mo.observe(document.body, { childList: true, subtree: true, characterData: true });
    };
    document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", start) : start();
  }).catch(() => {});
})();
