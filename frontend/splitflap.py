"""Split-flap (flip-board) text animation for Streamlit.

Mirrors the React ``<SplitFlapText />`` used in the BLACKBOX console, so both UIs share
the same look. It renders into a small self-contained iframe (vanilla JS + CSS, no
build step) and auto-resizes itself to its content.

    split_flap(["Open the", "box."], colors=["#e6e8ee", "#f5a524"])
    split_flap(["LAUNCH READY", "SYNC ONLINE"], loop=True)   # cycles through the words
"""

from __future__ import annotations

import json
import textwrap

import streamlit as st
import streamlit.components.v1 as components

def embed_html(page: str, height: int) -> None:
    """Render a self-contained HTML page in an iframe on any Streamlit version.

    Newer Streamlit deprecates ``components.html`` in favour of ``st.iframe``; older versions only
    have ``components.html``. Both give a same-origin iframe, which the auto-resize script needs.
    """
    if hasattr(st, "iframe"):
        st.iframe(page, height=height)
    else:
        components.html(page, height=height, scrolling=False)


POOLS = {
    "alphanumeric": "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    "alpha": "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "numeric": "0123456789",
    "binary": "01",
}

_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@700&display=swap">
<style>
  html, body {margin: 0; padding: 0; background: transparent; overflow: hidden;}
  #wrap {display: inline-block; transform-origin: 0 0; padding: 4px 6px 8px 2px;}
  .line:last-child {margin-bottom: 0;}
  .line {display: flex; gap: var(--gap); margin-bottom: calc(var(--fs) * 0.14);}
  .line.center {justify-content: center;} .line.right {justify-content: flex-end;}
  .row {display: flex; gap: var(--gap); font-family: 'JetBrains Mono', ui-monospace, Consolas, monospace;
        font-size: var(--fs); line-height: 1; perspective: calc(14em - (var(--depth) * 6em));}
  .tile {position: relative; flex: 0 0 auto; width: 0.72em; height: 1.12em; font-weight: 700;
         border-radius: var(--radius); box-shadow: 0 calc(0.06em * var(--depth)) calc(0.18em * var(--depth)) rgba(0,0,0,.55);}
  .half {position: absolute; left: 0; right: 0; height: 50%; overflow: hidden; background: var(--tile);
         backface-visibility: hidden; -webkit-backface-visibility: hidden;}
  .top {top: 0; border-radius: var(--radius) var(--radius) 0 0; transform-origin: 50% 100%;
        background-image: linear-gradient(180deg, rgba(255,255,255,.05), rgba(0,0,0,.18));}
  .bottom {bottom: 0; border-radius: 0 0 var(--radius) var(--radius); transform-origin: 50% 0;
           background-image: linear-gradient(180deg, rgba(0,0,0,.28), rgba(0,0,0,.06));}
  .glyph {position: absolute; left: 0; right: 0; height: 200%; display: flex; align-items: center;
          justify-content: center; font-size: .86em; white-space: pre; color: var(--text);}
  .top .glyph {top: 0;} .bottom .glyph {bottom: 0;}
  .seam {position: absolute; left: 0; right: 0; top: 50%; height: 2px; margin-top: -1px; z-index: 5;
         background: rgba(0,0,0,.75); box-shadow: 0 1px 0 rgba(255,255,255,.05); pointer-events: none;}
  .tile::after {content: ""; position: absolute; inset: 0; border-radius: inherit; z-index: 6; pointer-events: none;
                background: linear-gradient(160deg, rgba(255,255,255,.55), rgba(255,255,255,0) 45%); opacity: var(--glare);}
  .board .tile {outline: 1px solid rgba(255,255,255,.06); outline-offset: -1px;}
  .flat .tile {box-shadow: none;} .flat .half {background-image: none;}
  .glass .half {background-color: color-mix(in srgb, var(--tile) 55%, transparent); backdrop-filter: blur(6px);}
  .glass .tile {outline: 1px solid rgba(255,255,255,.14); outline-offset: -1px;}
  .ft {z-index: 3; animation: fall calc(var(--dur) * .5) ease-in forwards;}
  .fb {z-index: 4; transform: rotateX(90deg); animation: rise calc(var(--dur) * .5) ease-out calc(var(--dur) * .5) both;}
  @keyframes fall {from {transform: rotateX(0); filter: brightness(1);} to {transform: rotateX(-90deg); filter: brightness(.55);}}
  @keyframes rise {from {transform: rotateX(90deg); filter: brightness(.55);} to {transform: rotateX(0); filter: brightness(1);}}
  @media (prefers-reduced-motion: reduce) {.ft, .fb {animation: none !important;} .ft {display: none;} .fb {transform: none;}}
</style></head>
<body>
<div id="wrap"></div>
<script>
(function () {
  var C = __CONFIG__;
  var POOL = Array.from(C.pool);
  var wrap = document.getElementById('wrap');
  var root = document.documentElement.style;
  root.setProperty('--fs', C.fontSize + 'px');
  root.setProperty('--gap', C.gap + 'px');
  root.setProperty('--radius', C.tileRadius + 'px');
  root.setProperty('--tile', C.tileColor);
  root.setProperty('--dur', C.flipDuration + 's');
  root.setProperty('--glare', C.glare);
  root.setProperty('--depth', C.depth);
  var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var sleep = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };

  function pad(word, n) {
    var a = Array.from(word.toUpperCase());
    while (a.length < n) a.push(' ');
    return a.slice(0, n);
  }
  function slots(n, order) {
    var idx = Array.from({length: n}, function (_, i) { return i; });
    if (order === 'right') return idx.map(function (i) { return n - 1 - i; });
    if (order === 'center') return idx.map(function (i) { return Math.round(Math.abs(i - (n - 1) / 2) * 2) / 2; });
    if (order === 'random') { var s = idx.slice().sort(function () { return Math.random() - .5; }); return idx.map(function (i) { return s[i]; }); }
    return idx;
  }

  // ---- build one flip row per line ----
  var rows = C.lines.map(function (line) {
    var count = C.padTo || Math.max.apply(null, line.words.map(function (w) { return Array.from(w).length; }).concat([1]));
    var el = document.createElement('div');
    el.className = 'line ' + C.align;
    var row = document.createElement('div');
    row.className = 'row ' + C.tileStyle;
    row.style.setProperty('--text', line.color || C.textColor);
    el.appendChild(row); wrap.appendChild(el);
    var start = pad(line.words[0] || '', count).map(function (ch) { return (C.intro && !reduced) ? ' ' : ch; });
    var tiles = start.map(function (ch) {
      var t = document.createElement('span'); t.className = 'tile';
      t.innerHTML = '<span class="half top"><span class="glyph"></span></span>' +
                    '<span class="half bottom"><span class="glyph"></span></span><span class="seam"></span>';
      t.querySelector('.top .glyph').textContent = ch;
      t.querySelector('.bottom .glyph').textContent = ch;
      t._cur = ch; row.appendChild(t); return t;
    });
    return {tiles: tiles, count: count, line: line};
  });

  function flipStep(tile, next) {
    var prev = tile._cur;
    tile.querySelector('.top .glyph').textContent = next;
    tile.querySelector('.bottom .glyph').textContent = prev;
    Array.from(tile.querySelectorAll('.ft, .fb')).forEach(function (n) { n.remove(); });
    var ft = document.createElement('span'); ft.className = 'half top ft';
    ft.innerHTML = '<span class="glyph"></span>'; ft.firstChild.textContent = prev;
    var fb = document.createElement('span'); fb.className = 'half bottom fb';
    fb.innerHTML = '<span class="glyph"></span>'; fb.firstChild.textContent = next;
    tile.insertBefore(ft, tile.querySelector('.seam')); tile.insertBefore(fb, tile.querySelector('.seam'));
    tile._cur = next;
  }
  async function flipTile(tile, target) {
    if (tile._cur === target) return;
    for (var s = 0; s < Math.max(1, C.flipsPerChar); s++) {
      var g = target;
      if (s < C.flipsPerChar - 1) { do { g = POOL[Math.floor(Math.random() * POOL.length)]; } while (g === tile._cur && POOL.length > 1); }
      flipStep(tile, g);
      await sleep(C.flipDuration * 1000);
    }
  }
  async function showWord(r, word, offset) {
    var target = pad(word, r.count), order = slots(r.count, C.order);
    await Promise.all(target.map(async function (ch, i) {
      await sleep((offset || 0) + order[i] * C.stagger * 1000);
      await flipTile(r.tiles[i], ch);
    }));
  }

  // ---- keep the iframe exactly as tall as the content, and shrink to fit narrow screens ----
  function fit() {
    wrap.style.transform = 'none';
    var natural = wrap.offsetWidth, avail = document.documentElement.clientWidth;
    var scale = Math.min(1, avail / Math.max(natural, 1));
    wrap.style.transform = 'scale(' + scale + ')';
    var h = Math.ceil(wrap.offsetHeight * scale) + 2;
    try {
      var fe = window.frameElement;
      if (fe) { fe.style.height = h + 'px'; fe.setAttribute('height', h); if (fe.parentElement) fe.parentElement.style.height = h + 'px'; }
    } catch (e) {}
  }
  fit(); window.addEventListener('resize', fit);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);

  // ---- run ----
  async function run() {
    if (reduced) {
      rows.forEach(function (r) { pad(r.line.words[r.line.words.length - 1] || '', r.count).forEach(function (ch, i) { flipStep(r.tiles[i], ch); }); });
      return;
    }
    if (C.intro) {
      await sleep(250);
      await Promise.all(rows.map(function (r, li) { return showWord(r, r.line.words[0] || '', li * C.lineDelay); }));
    }
    var n = 0;
    var cycles = rows.some(function (r) { return r.line.words.length > 1; });
    while (C.loop && cycles) {
      await sleep(C.cycleDelay);
      n += 1;
      await Promise.all(rows.map(function (r, li) { return showWord(r, r.line.words[n % r.line.words.length] || '', li * C.lineDelay); }));
    }
  }
  run();
})();
</script></body></html>"""


def split_flap(
    lines: list[list[str] | str],
    *,
    colors: list[str] | None = None,
    flip_duration: float = 0.12,
    stagger: float = 0.06,
    cycle_delay: int = 2400,
    charset: str = "alphanumeric",
    flips_per_char: int = 8,
    order: str = "left",
    align: str = "left",
    tile_style: str = "board",
    tile_color: str = "#13151c",
    text_color: str = "#e6e8ee",
    glare: float = 0.0,
    depth: float = 0.5,
    tile_radius: int = 4,
    gap: int = 6,
    font_size: int = 52,
    loop: bool = False,
    pad_to: int | None = None,
    intro: bool = True,
    line_delay: int = 450,
) -> None:
    """Render one split-flap row per entry of ``lines``.

    Each entry is a single word/phrase, or a list of phrases that row cycles through when
    ``loop`` is true. ``colors`` optionally gives each row its own text colour.
    """
    rows = []
    for i, entry in enumerate(lines):
        words = [entry] if isinstance(entry, str) else list(entry)
        rows.append({"words": words, "color": (colors[i] if colors and i < len(colors) else None)})
    config = {
        "lines": rows,
        "flipDuration": flip_duration,
        "stagger": stagger,
        "cycleDelay": cycle_delay,
        "pool": POOLS.get(charset, charset.upper()),
        "flipsPerChar": flips_per_char,
        "order": order,
        "align": align,
        "tileStyle": tile_style,
        "tileColor": tile_color,
        "textColor": text_color,
        "glare": glare,
        "depth": depth,
        "tileRadius": tile_radius,
        "gap": gap,
        "fontSize": font_size,
        "loop": loop,
        "padTo": pad_to,
        "intro": intro,
        "lineDelay": line_delay,
    }
    html = _TEMPLATE.replace("__CONFIG__", json.dumps(config))
    # exact content height (tile 1.12em + 0.14em row gap + wrapper padding); the script only has to
    # correct it when the title is scaled down to fit a narrow screen
    rows_n = len(rows)
    height = int(rows_n * 1.12 * font_size + (rows_n - 1) * 0.14 * font_size + 14)
    embed_html(html, height)


def wrap_title(title: str, width: int = 22) -> list[str]:
    """Break a page title into rows of tiles no wider than ``width`` characters."""
    return textwrap.wrap(title.upper(), width=width, break_long_words=False) or [title.upper()]