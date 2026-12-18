"""The sealed, slowly rotating black box from the BLACKBOX console landing page.

Pure CSS 3D inside a small iframe (no build step, no dependencies). Used on the dashboard only.

    blackbox_cube(top_right="LOCKED", bottom_left="billing.exe", bottom_right="ELF · 16 KB")
"""

from __future__ import annotations

import html as _html
import json

from frontend.splitflap import embed_html

_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&display=swap">
<style>
  :root {--accent: #f5a524; --accent-bright: #ffc25a; --accent-glow: rgba(245,165,36,.35); --fg-muted: #8a8f9c;
         --font-mono: 'JetBrains Mono', ui-monospace, Consolas, monospace; --cube: min(190px, 48vw);}
  html, body {margin: 0; padding: 0; background: transparent; overflow: hidden; font-family: var(--font-mono);}
  .wrap {width: 100%; max-width: 400px; margin: 0 auto; padding: 4px 2px;}
  .panel {position: relative; border: 1px solid rgba(255,255,255,.08); background: rgba(19,21,28,.4); padding: 20px; box-sizing: border-box;}
  .panel > i {position: absolute; width: 12px; height: 12px; border: 0 solid var(--accent); pointer-events: none;}
  .panel > i:nth-of-type(1) {top: -1px; left: -1px; border-top-width: 1px; border-left-width: 1px;}
  .panel > i:nth-of-type(2) {top: -1px; right: -1px; border-top-width: 1px; border-right-width: 1px;}
  .panel > i:nth-of-type(3) {bottom: -1px; left: -1px; border-bottom-width: 1px; border-left-width: 1px;}
  .panel > i:nth-of-type(4) {bottom: -1px; right: -1px; border-bottom-width: 1px; border-right-width: 1px;}
  .label {font-size: 10px; letter-spacing: .18em; text-transform: uppercase; color: var(--fg-muted); white-space: nowrap;}
  .stage {position: relative; display: grid; place-items: center; width: 100%; aspect-ratio: 1 / 1; perspective: 1200px;}
  .corner {position: absolute; display: flex; align-items: center; gap: 8px; max-width: 48%; overflow: hidden; text-overflow: ellipsis;}
  .tl {left: 0; top: 0;} .tr {right: 0; top: 0;} .bl {left: 0; bottom: 0;} .br {right: 0; bottom: 0;}
  .led {width: 6px; height: 6px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 6px var(--accent); animation: pulse 1.6s ease-in-out infinite;}
  @keyframes pulse {0%,100% {opacity: 1;} 50% {opacity: .3;}}
  .caption {display: flex; justify-content: space-between; margin-top: 12px;}
  .caption .rot {font-size: 9px; letter-spacing: .16em; text-transform: uppercase; color: rgba(245,165,36,.75);}

  .cube {position: relative; width: var(--cube); height: var(--cube); transform-style: preserve-3d; animation: spin 30s linear infinite; will-change: transform;}
  @keyframes spin {0% {transform: rotateX(-18deg) rotateY(0deg);} 100% {transform: rotateX(-18deg) rotateY(360deg);}}
  .face {position: absolute; inset: 0; border: 1px solid rgba(245,165,36,.32); overflow: hidden;
         background: linear-gradient(160deg, rgba(28,31,40,.95), rgba(8,9,13,.98) 72%); box-shadow: inset 0 0 60px rgba(0,0,0,.9);}
  .face::before {content: ""; position: absolute; inset: 8px; opacity: .55; background-size: 14px 14px;
                 background-image: linear-gradient(rgba(245,165,36,.07) 1px, transparent 1px), linear-gradient(90deg, rgba(245,165,36,.07) 1px, transparent 1px);}
  .face::after {content: ""; position: absolute; inset: 0; background: linear-gradient(140deg, rgba(245,165,36,.16), transparent 45%);}
  .tag {position: absolute; left: 10px; bottom: 8px; font-size: 8px; letter-spacing: .16em; color: rgba(245,165,36,.55); z-index: 2;}
  .front  {transform: translateZ(calc(var(--cube) / 2));}
  .back   {transform: rotateY(180deg) translateZ(calc(var(--cube) / 2));}
  .right  {transform: rotateY(90deg) translateZ(calc(var(--cube) / 2));}
  .left   {transform: rotateY(-90deg) translateZ(calc(var(--cube) / 2));}
  .top    {transform: rotateX(90deg) translateZ(calc(var(--cube) / 2));}
  .bottom {transform: rotateX(-90deg) translateZ(calc(var(--cube) / 2));}
  .seam {position: absolute; top: 0; bottom: 0; left: 50%; width: 1px; z-index: 3; background: linear-gradient(180deg, transparent, rgba(245,165,36,.7), transparent);}
  .shadow {position: absolute; bottom: 12%; width: 42%; height: 8%; border-radius: 50%; filter: blur(6px);
           background: radial-gradient(ellipse at center, rgba(245,165,36,.18), transparent 70%);}
  .ring {position: absolute; width: 76%; height: 76%; border: 1px solid rgba(245,165,36,.1); border-radius: 50%; transform: rotateX(72deg); pointer-events: none;}
  .ring.inner {width: 52%; height: 52%; border-style: dashed; border-color: rgba(245,165,36,.16); animation: drift 24s linear infinite;}
  @keyframes drift {from {transform: rotateX(72deg) rotateZ(0deg);} to {transform: rotateX(72deg) rotateZ(360deg);}}
  .face {transition: transform 780ms cubic-bezier(.2,.9,.2,1), opacity 620ms ease;}
  .cube.is-open .front {transform: translateZ(calc(var(--cube) * 0.62));}
  .cube.is-open .back {transform: rotateY(180deg) translateZ(calc(var(--cube) * 0.62));}
  .cube.is-open .right {transform: rotateY(90deg) translateZ(calc(var(--cube) * 0.62));}
  .cube.is-open .left {transform: rotateY(-90deg) translateZ(calc(var(--cube) * 0.62));}
  .cube.is-open .top {transform: rotateX(90deg) translateZ(calc(var(--cube) * 0.62));}
  .cube.is-open .bottom {transform: rotateX(-90deg) translateZ(calc(var(--cube) * 0.62));}
  .cube.is-open .face {background: rgba(245,165,36,.035); border-color: rgba(245,165,36,.85);
         box-shadow: inset 0 0 28px rgba(245,165,36,.14), 0 0 12px rgba(245,165,36,.22);}
  .cube.is-open .face::after {opacity: .5;} .cube.is-open .face::before {opacity: .35;}
  .cube.is-open .tag {color: rgba(255,194,90,.85);}
  .core {position: absolute; inset: 0; margin: auto; width: 34%; height: 34%; border-radius: 50%; pointer-events: none;
         background: radial-gradient(circle, #fffaf0 0%, #ffd27a 14%, rgba(245,165,36,.55) 38%, rgba(245,165,36,.16) 60%, transparent 72%);
         opacity: 0; transform: scale(.3); transition: opacity 500ms ease, transform 700ms cubic-bezier(.16,1,.3,1);}
  .stage.is-open .core {opacity: 1; transform: scale(1.5);}
  .led.ok {background: #3dd68c; box-shadow: 0 0 6px #3dd68c; animation: none;}
  .scan {position: absolute; left: 6%; right: 6%; height: 22%; top: -22%; pointer-events: none; display: none; z-index: 10;}
  .scan.on {display: block; animation: sweep .9s linear 2 forwards;}
  .scan .band {position: absolute; inset: 0; background: linear-gradient(180deg, transparent, rgba(245,165,36,.12), transparent); border-bottom: 1px solid rgba(245,165,36,.35);}
  .scan .line {position: absolute; left: 0; right: 0; bottom: 0; height: 2px; background: linear-gradient(90deg, transparent, var(--accent), transparent);
               box-shadow: 0 0 18px 2px var(--accent), 0 0 48px 10px rgba(245,165,36,.3);}
  @keyframes sweep {from {top: -22%;} to {top: 100%;}}
  .stage {cursor: pointer; overflow: hidden;}
  @media (prefers-reduced-motion: reduce) {.cube, .ring.inner, .led {animation: none;} .scan.on {animation: none; display: none;}}
</style></head>
<body>
<div class="wrap">
  <div class="panel"><i></i><i></i><i></i><i></i>
    <div class="stage" id="stage" title="Click to open / close" aria-hidden="true">
      <div class="shadow"></div><div class="ring"></div><div class="ring inner"></div>
      <div class="core"></div>
      <div class="scan" id="scan"><div class="band"></div><div class="line"></div></div>
      <div class="cube" id="cube">
        <div class="face front"><span class="tag">F-01</span><div class="seam"></div></div>
        <div class="face back"><span class="tag">F-02</span></div>
        <div class="face right"><span class="tag">R-03</span></div>
        <div class="face left"><span class="tag">L-04</span></div>
        <div class="face top"><span class="tag">T-05</span></div>
        <div class="face bottom"><span class="tag">B-06</span></div>
      </div>
      <span class="label corner tl">OBJ / SEALED</span>
      <span class="label corner tr"><span class="led" id="led"></span><span id="state">__TOP_RIGHT__</span></span>
      <span class="label corner bl">__BOTTOM_LEFT__</span>
      <span class="label corner br">__BOTTOM_RIGHT__</span>
    </div>
  </div>
  <div class="caption"><span class="label">__CAPTION__</span><span class="rot">ROT 30s</span></div>
</div>
<script>
(function () {
  var C = __CONFIG__;
  var stage = document.getElementById('stage'), cube = document.getElementById('cube'), scan = document.getElementById('scan');
  var led = document.getElementById('led'), state = document.getElementById('state');
  var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var key = 'bbcube:' + C.key, timer = null;
  function store(get, val) { try { return get ? sessionStorage.getItem(key) : sessionStorage.setItem(key, val); } catch (e) { return null; } }
  function setOpen(open) {
    cube.classList.toggle('is-open', open);
    stage.classList.toggle('is-open', open);
    led.classList.toggle('ok', open);
    state.textContent = open ? 'OPEN' : C.closedLabel;
  }
  function play() {                       // x-ray sweep, then the seal breaks
    clearTimeout(timer);
    if (reduced) { setOpen(true); return; }
    state.textContent = 'X-RAY';
    scan.classList.remove('on'); void scan.offsetWidth; scan.classList.add('on');
    timer = setTimeout(function () { scan.classList.remove('on'); setOpen(true); store(false, '1'); }, 1850);
  }
  if (C.open) { if (store(true)) setOpen(true); else play(); }
  document.getElementById('stage').addEventListener('click', function () {
    clearTimeout(timer); scan.classList.remove('on');
    if (cube.classList.contains('is-open')) setOpen(false); else play();
  });
})();
</script></body></html>"""


def blackbox_cube(
    *,
    top_right: str = "LOCKED",
    bottom_left: str = "NO SPECIMEN",
    bottom_right: str = "AWAITING UPLOAD",
    caption: str = "SPECIMEN 01 · UNKNOWN ORIGIN",
    opened: bool = False,
    key: str = "",
    height: int = 470,
) -> None:
    """Render the rotating sealed box. All label text is HTML-escaped.

    ``opened=True`` plays the x-ray sweep and then cracks the box open (once per ``key`` per browser
    tab; later visits show it already open). Clicking the box also opens / closes it.
    """
    esc = lambda value: _html.escape(str(value))
    config = json.dumps({"open": bool(opened), "key": key, "closedLabel": top_right})
    page = (
        _TEMPLATE.replace("__TOP_RIGHT__", esc(top_right))
        .replace("__BOTTOM_LEFT__", esc(bottom_left))
        .replace("__BOTTOM_RIGHT__", esc(bottom_right))
        .replace("__CAPTION__", esc(caption))
        .replace("__CONFIG__", config.replace("</", "<\\/"))
    )
    embed_html(page, height)