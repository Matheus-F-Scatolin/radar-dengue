// The page language, for the landing page and the demo: English by default, or Brazilian Portuguese.
//
// Which one: ?lang=pt|en in the address (saved), else the last choice (localStorage), else English (owner,
// 14 Dec 2026). The choice is made once per page load; the PT · EN switch saves the new one and reloads, so the
// scripts never re-render text in place.
//
// The markup and the scripts are written in Portuguese, the language the product was built in; English is laid
// over it at load. What gets translated, only when the language is English:
// - the page's own markup: RadarLang.add() takes a table of Portuguese -> English (landing/en.js, demo/en.js) and
//   RadarLang.translate() swaps every match. A key is an element's innerHTML as the browser serialises it, with
//   runs of white space made one space; failing that, a lone text node, or the value of aria-label, placeholder,
//   title, alt, data-agent (the health agent's words, which app.js swaps in) or a <meta>'s content. Matching is exact, so editing Portuguese copy in the markup needs the same
//   edit to the key in en.js, or that text stays in Portuguese (RadarLang.missing() lists what is left).
// - text a script writes: T('pt', 'en') picks one; tr(s) looks s up in the same table (text that comes from the
//   API or the bundled example), returning s unchanged when it has no entry.
(function () {
  var KEY = 'radar-lang';

  function choose() {
    var q = /[?&]lang=(pt|en)(?:&|#|$)/.exec(location.search);
    if (q) { try { localStorage.setItem(KEY, q[1]); } catch (e) {} return q[1]; }
    try { var saved = localStorage.getItem(KEY); if (saved === 'pt' || saved === 'en') return saved; } catch (e) {}
    return 'en';
  }

  var lang = choose();
  var EN = lang === 'en';
  var table = Object.create(null);
  var ATTRS = ['aria-label', 'placeholder', 'title', 'alt', 'data-agent'];
  var SKIP = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEMPLATE: 1, svg: 1, SVG: 1 };

  function norm(s) { return String(s).replace(/\s+/g, ' ').trim(); }
  function look(s) { var v = table[norm(s)]; return v === undefined ? null : v; }

  function walk(el) {
    for (var i = 0; i < ATTRS.length; i++) {
      var a = el.getAttribute(ATTRS[i]);
      if (a) { var va = look(a); if (va !== null) el.setAttribute(ATTRS[i], va); }
    }
    if (el.tagName === 'META') {
      var c = el.getAttribute('content');
      if (c) { var vc = look(c); if (vc !== null) el.setAttribute('content', vc); }
      return;
    }
    if (SKIP[el.tagName]) return;
    if (el.children.length && el !== document.documentElement && el !== document.head && el !== document.body) {
      var vh = look(el.innerHTML);
      if (vh !== null) { el.innerHTML = vh; return; }
    }
    for (var n = el.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 1) walk(n);
      else if (n.nodeType === 3 && /\S/.test(n.nodeValue)) {
        var vt = look(n.nodeValue);
        if (vt !== null) {
          var m = /^(\s*)[\s\S]*?(\s*)$/.exec(n.nodeValue);
          n.nodeValue = m[1] + vt + m[2];
        }
      }
    }
  }

  // Text still in Portuguese after translate(), for checking a translation in the console.
  var PT_WORD = /[ãõçáéíóúâêô]|\b(?:de|do|da|dos|das|que|para|não|com|uma|um|os|as|no|na|em|por|seu|sua|você)\b/i;
  function missing(root) {
    var out = [], w = document.createTreeWalker(root || document.documentElement, NodeFilter.SHOW_TEXT);
    for (var n = w.nextNode(); n; n = w.nextNode()) {
      var p = n.parentElement;
      if (!p || p.closest('script,style,noscript,svg,[lang="pt-BR"],[data-lang-keep]')) continue;
      var s = norm(n.nodeValue);
      if (s && PT_WORD.test(s)) out.push(s);
    }
    return out;
  }

  function set(l) {
    try { localStorage.setItem(KEY, l); } catch (e) {}
    var u = new URL(location.href);
    u.searchParams.delete('lang');
    // the same address (only a #hash at most) does not load again by itself
    if (u.href === location.href) location.reload(); else location.replace(u.href);
  }

  // The PT · EN switch: any [data-lang-set] button or link; aria-pressed / aria-current mark the current one.
  function bindSwitch() {
    var els = document.querySelectorAll('[data-lang-set]');
    for (var i = 0; i < els.length; i++) {
      (function (el) {
        var mine = el.getAttribute('data-lang-set') === lang;
        if (el.tagName === 'A') { if (mine) el.setAttribute('aria-current', 'true'); else el.removeAttribute('aria-current'); }
        else el.setAttribute('aria-pressed', mine ? 'true' : 'false');
        el.addEventListener('click', function (e) {
          e.preventDefault();
          if (!mine) set(el.getAttribute('data-lang-set'));
        });
      })(els[i]);
    }
  }

  window.RadarLang = {
    lang: lang,
    en: EN,
    add: function (o) { for (var k in o) table[norm(k)] = o[k]; },
    T: function (pt, en) { return EN ? en : pt; },
    tr: function (s) { if (!EN || s == null) return s; var v = look(s); return v === null ? s : v; },
    translate: function () {
      if (EN) {
        document.documentElement.lang = 'en';
        walk(document.documentElement);
      }
      bindSwitch();
    },
    missing: missing,
    set: set
  };
})();
