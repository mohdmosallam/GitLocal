"""
================================================================
AEB CAD-TO-ETABS WEB APP — STANDALONE EDITION
Version  : 2.2
Date     : 2026-05-04
Firm     : AEB Engineering, Doha, Qatar
----------------------------------------------------------------
Uses Python standard library ONLY.
No pip install required. Just run:  python app.py
Then open: http://localhost:8000

v2.2 changes vs v2.1 (R2-5):
  - SVG preview renders rotated columns using SVG transform=rotate
    so a 1100x300 column at +45 deg shows as the actual 1100x300
    rectangle, not its AABB envelope.
  - SVG preview renders walls as oriented rectangles built from
    centerline endpoints + thickness, instead of AABB envelopes.
    Rotated walls now display correctly.

v2.1 changes vs v2.0:
  - /generate routes per-floor DXFs through writer's floors_data
    path when DXF bytes differ between floors.

v2.0 changes vs v1.1:
  - Story table: per-row DXF upload, 👁 per-floor preview,
    "Apply to all floors" master DXF shortcut, "Copy to range"
    collapsible panel, X/N DXF count indicator.
================================================================"""

import http.server
import json
import os
import sys
import uuid
import shutil
import traceback
from pathlib import Path
from urllib.parse import urlparse

# ── Paths ────────────────────────────────────────────────────────
BASE_DIR      = Path(__file__).parent
UPLOAD_DIR    = BASE_DIR / "uploads"
OUTPUT_DIR    = BASE_DIR / "outputs"
TEMPLATE_XLSM = BASE_DIR / "AEB_ETABS_Master_Builder_v2_6.xlsm"

for d in [UPLOAD_DIR, OUTPUT_DIR]:
    d.mkdir(exist_ok=True)

sys.path.insert(0, str(BASE_DIR))
from aeb_dxf_parser import AEBDXFParser
from aeb_excel_writer import AEBExcelWriter


# ── SVG builder ──────────────────────────────────────────────────
def build_svg(result) -> str:
    g      = result.grids
    all_x  = g.x_positions_m
    all_y  = g.y_positions_m

    all_vx = [v[0] for s in result.slabs for v in s.vertices] if result.slabs else all_x or [0, 10]
    all_vy = [v[1] for s in result.slabs for v in s.vertices] if result.slabs else all_y or [0, 10]

    min_x = min(all_vx + (all_x or [0]))
    max_x = max(all_vx + (all_x or [10]))
    min_y = min(all_vy + (all_y or [0]))
    max_y = max(all_vy + (all_y or [10]))

    PAD   = max((max_x - min_x), (max_y - min_y)) * 0.08
    W_m   = (max_x - min_x) + 2 * PAD
    H_m   = (max_y - min_y) + 2 * PAD
    SVG_W = 600
    SVG_H = max(int(SVG_W * H_m / W_m), 200)
    SCALE = SVG_W / W_m

    def tx(x): return (x - min_x + PAD) * SCALE
    def ty(y): return SVG_H - (y - min_y + PAD) * SCALE

    ln = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SVG_W} {SVG_H}" style="background:#1a1a2e;border-radius:8px;width:100%">']
    ln.append(f'<rect width="{SVG_W}" height="{SVG_H}" fill="#1a1a2e"/>')

    for x in all_x:
        ln.append(f'<line x1="{tx(x):.1f}" y1="0" x2="{tx(x):.1f}" y2="{SVG_H}" stroke="#378ADD" stroke-width="0.5" stroke-dasharray="4 4" opacity="0.6"/>')
    for y in all_y:
        ln.append(f'<line x1="0" y1="{ty(y):.1f}" x2="{SVG_W}" y2="{ty(y):.1f}" stroke="#378ADD" stroke-width="0.5" stroke-dasharray="4 4" opacity="0.6"/>')

    for slab in result.slabs:
        pts = " ".join(f"{tx(v[0]):.1f},{ty(v[1]):.1f}" for v in slab.vertices)
        if slab.is_opening:
            ln.append(f'<polygon points="{pts}" fill="#888780" fill-opacity="0.5" stroke="#888780" stroke-width="1.5"/>')
        else:
            ln.append(f'<polygon points="{pts}" fill="#1D9E75" fill-opacity="0.15" stroke="#1D9E75" stroke-width="1.5"/>')

    # Walls: render as oriented rectangles from centerline endpoints + thickness.
    # SCALE is in svg-pixels per metre; thickness_mm/1000 converts to metres.
    import math as _math
    for w in result.walls:
        x1p = tx(w.x1_m); y1p = ty(w.y1_m)
        x2p = tx(w.x2_m); y2p = ty(w.y2_m)
        dx = x2p - x1p;   dy = y2p - y1p
        length_px = _math.hypot(dx, dy)
        if length_px < 1e-6:
            continue
        thick_px = max(w.thickness_mm / 1000.0 * SCALE, 2.0)
        # Unit vector along centerline (in screen coords)
        ux = dx / length_px;  uy = dy / length_px
        # Perpendicular vector (offset half-thickness either side)
        px = -uy * thick_px / 2.0
        py =  ux * thick_px / 2.0
        # Four corners of the wall footprint
        pts = [
            (x1p + px, y1p + py),
            (x2p + px, y2p + py),
            (x2p - px, y2p - py),
            (x1p - px, y1p - py),
        ]
        pts_str = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in pts)
        ln.append(f'<polygon points="{pts_str}" fill="#D4537E" fill-opacity="0.6" stroke="#D4537E" stroke-width="1.5"/>')

    for b in result.beams:
        ln.append(f'<line x1="{tx(b.x1_m):.1f}" y1="{ty(b.y1_m):.1f}" x2="{tx(b.x2_m):.1f}" y2="{ty(b.y2_m):.1f}" stroke="#BA7517" stroke-width="2.5"/>')

    # Columns: render the OBB as a rectangle and rotate via SVG transform.
    # Rotation in DXF is CCW from +X measured in the engineering frame
    # (y up); SVG y is inverted, so the on-screen rotation is the negation.
    for col in result.columns:
        cw = max(col.d1_mm / 1000.0 * SCALE, 5)
        ch = max(col.d2_mm / 1000.0 * SCALE, 5)
        cxp = tx(col.cx_m);  cyp = ty(col.cy_m)
        rot_screen = -getattr(col, "rotation_deg", 0.0)
        if abs(rot_screen) < 0.05:
            ln.append(f'<rect x="{cxp-cw/2:.1f}" y="{cyp-ch/2:.1f}" width="{cw:.1f}" height="{ch:.1f}" fill="#E24B4A" stroke="#E24B4A" stroke-width="1"/>')
        else:
            ln.append(
                f'<rect x="{cxp-cw/2:.1f}" y="{cyp-ch/2:.1f}" width="{cw:.1f}" height="{ch:.1f}"'
                f' fill="#E24B4A" stroke="#E24B4A" stroke-width="1"'
                f' transform="rotate({rot_screen:.2f} {cxp:.1f} {cyp:.1f})"/>')

    legend = [("#378ADD","Grid"),("#E24B4A","Column"),("#BA7517","Beam"),("#D4537E","Wall"),("#1D9E75","Slab"),("#888780","Opening")]
    for idx, (colour, label) in enumerate(legend):
        lx = 10 + idx * 95
        ln.append(f'<rect x="{lx}" y="{SVG_H-22}" width="12" height="12" fill="{colour}" rx="2"/>')
        ln.append(f'<text x="{lx+16}" y="{SVG_H-12}" font-size="10" fill="#ffffff" font-family="monospace">{label}</text>')

    ln.append("</svg>")
    return "\n".join(ln)


# ── HTML page ────────────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>AEB CAD-to-ETABS</title>
<style>
:root{--navy:#0d1b2a;--dark:#1a2940;--panel:#1e3250;--border:#2a4a6b;--blue:#378ADD;--teal:#1D9E75;--red:#E24B4A;--amber:#BA7517;--pink:#D4537E;--grey:#888780;--text:#e8edf4;--muted:#8a9bb5}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--navy);color:var(--text);font-family:'Segoe UI',system-ui,sans-serif;min-height:100vh}
header{background:var(--dark);border-bottom:1px solid var(--border);padding:16px 32px;display:flex;align-items:center;gap:16px}
.logo{width:40px;height:40px;background:var(--blue);border-radius:8px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:18px;color:#fff}
header h1{font-size:18px;font-weight:600}
header p{font-size:12px;color:var(--muted);margin-top:2px}
.badge{margin-left:auto;background:rgba(55,138,221,.15);border:1px solid var(--blue);color:var(--blue);padding:4px 12px;border-radius:20px;font-size:11px;font-weight:600}
main{max-width:1200px;margin:0 auto;padding:32px 24px;display:grid;grid-template-columns:420px 1fr;gap:24px}
.card{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:24px;margin-bottom:0}
.card-title{font-size:13px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:16px;display:flex;align-items:center;gap:8px}
.card-title::before{content:'';display:block;width:3px;height:16px;background:var(--blue);border-radius:2px}
label{display:block;font-size:13px;color:var(--muted);margin-bottom:5px}
.fg{margin-bottom:16px}
input[type=text],input[type=number]{background:var(--dark);border:1px solid var(--border);border-radius:6px;color:var(--text);padding:9px 12px;font-size:13px}
.fg input[type=text],.fg input[type=number]{width:100%}
input:focus{outline:none;border-color:var(--blue)}
/* ── master drop zone ── */
.drop-zone{border:2px dashed var(--border);border-radius:10px;padding:16px 12px;text-align:center;cursor:pointer;transition:all .2s;position:relative;margin-bottom:8px}
.drop-zone:hover{border-color:var(--blue);background:rgba(55,138,221,.05)}
.drop-zone input[type=file]{position:absolute;inset:0;opacity:0;cursor:pointer;width:100%;height:100%}
.drop-icon{font-size:24px;margin-bottom:4px}
.drop-zone p{font-size:12px;color:var(--muted)}
.fn{font-size:11px;color:var(--teal);margin-top:3px;font-weight:600}
/* ── story table ── */
.story-table{width:100%;border-collapse:collapse}
.story-table th{font-size:11px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--muted);padding:5px 4px;text-align:left;border-bottom:1px solid var(--border)}
.story-table td{padding:2px 2px;vertical-align:middle}
.story-table .name-input{background:var(--dark);border:1px solid var(--border);border-radius:4px;color:var(--text);padding:5px 6px;font-size:12px;width:100%}
.story-table .height-input{background:var(--dark);border:1px solid var(--border);border-radius:4px;color:var(--text);padding:5px 6px;font-size:12px;width:62px}
.num-cell{color:var(--muted);font-size:11px;padding:4px 3px;width:18px;text-align:center}
/* ── per-row DXF cell ── */
.dxf-cell{white-space:nowrap;padding:2px 3px}
.rdname{font-size:10px;color:var(--muted);display:inline-block;max-width:88px;overflow:hidden;text-overflow:ellipsis;vertical-align:middle}
.rdname.ok{color:var(--teal)}
.lbl-file{display:inline-block;cursor:pointer;font-size:13px;padding:2px 4px;border-radius:4px;border:1px solid var(--border);background:var(--dark);vertical-align:middle;margin-left:3px;line-height:1.4;transition:border-color .15s}
.lbl-file:hover{border-color:var(--blue)}
.rprev{background:none;border:1px solid var(--border);border-radius:4px;color:var(--muted);cursor:pointer;font-size:12px;padding:2px 5px;margin-left:3px;vertical-align:middle;transition:all .15s}
.rprev:not(:disabled):hover{border-color:var(--teal);color:var(--teal)}
.rprev:disabled{opacity:.35;cursor:default}
/* ── range panel ── */
.range-summary{font-size:11px;color:var(--muted);cursor:pointer;padding:4px 0;user-select:none}
.range-summary:hover{color:var(--blue)}
.range-body{display:none;padding:6px 0 2px 0;display:flex;gap:5px;align-items:center;flex-wrap:wrap}
.range-body span{font-size:11px;color:var(--muted)}
.range-body input{width:40px;padding:4px 5px;font-size:11px;background:var(--dark);border:1px solid var(--border);border-radius:4px;color:var(--text)}
.btn-xs{padding:4px 9px;font-size:11px;background:rgba(55,138,221,.15);border:1px solid var(--blue);color:var(--blue);border-radius:5px;cursor:pointer}
.btn-xs:hover{background:rgba(55,138,221,.3)}
/* ── main buttons ── */
.add-btn{width:100%;margin-top:6px;padding:7px;background:none;border:1px dashed var(--border);border-radius:6px;color:var(--muted);font-size:12px;cursor:pointer;transition:all .2s}
.add-btn:hover{border-color:var(--blue);color:var(--blue)}
.btn{display:block;width:100%;padding:11px;border:none;border-radius:8px;font-size:14px;font-weight:600;cursor:pointer;transition:all .2s;margin-bottom:8px}
.btn-p{background:rgba(55,138,221,.15);border:1px solid var(--blue);color:var(--blue)}
.btn-p:hover{background:rgba(55,138,221,.25)}
.btn-p:disabled{opacity:.4;cursor:not-allowed}
.btn-g{background:var(--teal);color:#fff}
.btn-g:hover{background:#17876a}
.btn-g:disabled{background:var(--border);color:var(--muted);cursor:not-allowed}
.btn-d{background:var(--blue);color:#fff;display:none}
.btn-d:hover{background:#2a72c7}
#status{font-size:12px;color:var(--muted);text-align:center;min-height:18px;margin-top:4px}
/* ── right column ── */
.right-col{display:flex;flex-direction:column;gap:20px}
#preview-wrap{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:20px;min-height:280px;display:flex;align-items:center;justify-content:center}
.placeholder{text-align:center;color:var(--muted)}
.placeholder .icon{font-size:44px;margin-bottom:10px;opacity:.4}
#summary{display:none;display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.stat{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:14px;text-align:center}
.stat .n{font-size:26px;font-weight:700}
.stat .l{font-size:11px;color:var(--muted);margin-top:3px;text-transform:uppercase;letter-spacing:.05em}
#warn-box{display:none}
.wi{background:rgba(186,117,23,.1);border:1px solid var(--amber);border-radius:6px;padding:8px 12px;font-size:12px;color:var(--amber);margin-bottom:5px}
.spin{display:inline-block;width:14px;height:14px;border:2px solid rgba(255,255,255,.3);border-top-color:#fff;border-radius:50%;animation:spin .7s linear infinite;margin-right:6px;vertical-align:middle}
@keyframes spin{to{transform:rotate(360deg)}}
</style></head>
<body>
<header>
  <div class="logo">AEB</div>
  <div><h1>CAD-to-ETABS Builder</h1><p>AEB Engineering · Doha, Qatar · ACI 318-25 · ASCE 7-22</p></div>
  <span class="badge">v2.1</span>
</header>
<main>
  <div>
    <div class="card">
      <div class="card-title">Project Setup</div>
      <div class="fg"><label>Project name</label><input type="text" id="pname" value="AEB_Project"/></div>
      <div class="fg"><label>ETABS save path</label><input type="text" id="spath" value="C:\AEB_Projects\Model.edb"/></div>

      <div class="card-title">Typical Floor DXF</div>
      <div class="drop-zone" id="dz">
        <input type="file" id="fi" accept=".dxf" onchange="onMasterFile(this)"/>
        <div class="drop-icon">📐</div>
        <p>Drop typical floor DXF here or click to browse</p>
        <div class="fn" id="fnl"></div>
      </div>
      <div style="display:flex;gap:6px;margin-bottom:14px">
        <button class="btn btn-p" onclick="doPreview()" id="bp" style="flex:1;margin-bottom:0" disabled>👁 Preview</button>
        <button class="btn btn-p" id="btnapply" onclick="applyMasterToAll()" style="flex:1;margin-bottom:0" disabled>↓ Apply to all floors</button>
      </div>

      <div class="card-title">Story Heights &amp; DXF Assignment</div>
      <table class="story-table">
        <thead>
          <tr>
            <th style="width:18px">#</th>
            <th>Floor name</th>
            <th style="width:66px">Ht (m)</th>
            <th>DXF</th>
            <th style="width:18px"></th>
          </tr>
        </thead>
        <tbody id="stb">
          <tr>
            <td class="num-cell">1</td>
            <td><input class="name-input" type="text" value="GF"/></td>
            <td><input class="height-input" type="number" value="4" step="0.1" min="0.1"/></td>
            <td class="dxf-cell">
              <span class="rdname" id="rdname-0">—</span>
              <label class="lbl-file" title="Upload DXF for this floor">📁<input type="file" class="row-dxf" accept=".dxf" onchange="onRowFile(this)" style="display:none"/></label>
              <button class="rprev" onclick="doFloorPreview(this)" disabled title="Preview this floor">👁</button>
            </td>
            <td><button onclick="rmStory(this)" style="background:none;border:none;color:var(--muted);cursor:pointer;font-size:13px">✕</button></td>
          </tr>
        </tbody>
      </table>
      <button class="add-btn" onclick="addStory()">+ Add floor</button>

      <div style="margin-top:6px">
        <div id="dxf-count" style="font-size:11px;color:var(--muted);margin-bottom:4px">0 / 1 floors have DXF assigned</div>
        <!-- copy-to-range panel (collapsible) -->
        <div id="range-wrap" style="margin-bottom:10px">
          <div class="range-summary" onclick="toggleRange(this)">▸ Copy one floor&apos;s DXF to a range of floors</div>
          <div class="range-body" id="range-body" style="display:none">
            <span>Copy floor</span>
            <input id="range-src" type="number" min="1" value="1"/>
            <span>→ floors</span>
            <input id="range-from" type="number" min="1" value="1"/>
            <span>to</span>
            <input id="range-to" type="number" min="1" value="1"/>
            <button class="btn-xs" onclick="applyRange()">Apply</button>
          </div>
        </div>
      </div>

      <div style="margin-top:8px">
        <button class="btn btn-g" onclick="doGenerate()" id="bg" disabled>Generate Excel</button>
        <button class="btn btn-d" id="bd" onclick="doDownload()">⬇ Download populated Excel</button>
        <div id="status"></div>
      </div>
    </div>
  </div>
  <div class="right-col">
    <div id="preview-wrap">
      <div class="placeholder"><div class="icon">🏗</div><p>Upload DXF and click Preview</p></div>
    </div>
    <div id="summary" style="display:none">
      <div class="stat"><div class="n" id="sg" style="color:var(--blue)">—</div><div class="l">Grid lines</div></div>
      <div class="stat"><div class="n" id="sc" style="color:var(--red)">—</div><div class="l">Columns</div></div>
      <div class="stat"><div class="n" id="sb" style="color:var(--amber)">—</div><div class="l">Beams</div></div>
      <div class="stat"><div class="n" id="sw" style="color:var(--pink)">—</div><div class="l">Walls</div></div>
      <div class="stat"><div class="n" id="ss" style="color:var(--teal)">—</div><div class="l">Slabs</div></div>
      <div class="stat"><div class="n" id="so" style="color:var(--grey)">—</div><div class="l">Openings</div></div>
    </div>
    <div id="warn-box" class="card"><div class="card-title">Warnings</div><div id="wlist"></div></div>
  </div>
</main>
<script>
let masterFile = null;
let dlUrl = null;

// ── master DXF ──────────────────────────────────────────────────
function onMasterFile(inp) {
  masterFile = inp.files[0] || null;
  document.getElementById('fnl').textContent = masterFile ? masterFile.name : '';
  document.getElementById('btnapply').disabled = !masterFile;
  document.getElementById('bp').disabled = !masterFile;
}

function applyMasterToAll() {
  if (!masterFile) return;
  document.querySelectorAll('.row-dxf').forEach(inp => assignFile(inp, masterFile));
  updateDXFCount();
  checkGenerateReady();
}

// ── per-row DXF ─────────────────────────────────────────────────
function onRowFile(inp) {
  if (!inp.files[0]) return;
  assignFile(inp, inp.files[0]);
  updateDXFCount();
  checkGenerateReady();
}

function assignFile(inp, file) {
  if (inp.files[0] !== file) {
    const dt = new DataTransfer();
    dt.items.add(file);
    inp.files = dt.files;
  }
  const tr = inp.closest('tr');
  const span = tr.querySelector('.rdname');
  const n = file.name;
  span.textContent = n.length > 17 ? n.substring(0,15)+'\u2026' : n;
  span.className = 'rdname ok';
  tr.querySelector('.rprev').disabled = false;
}

// ── story table management ───────────────────────────────────────
function addStory() {
  const tb = document.getElementById('stb');
  const n = tb.rows.length + 1;
  const tr = document.createElement('tr');
  tr.innerHTML =
    `<td class="num-cell">${n}</td>` +
    `<td><input class="name-input" type="text" value="L${String(n-1).padStart(2,'0')}"/></td>` +
    `<td><input class="height-input" type="number" value="3.5" step="0.1" min="0.1"/></td>` +
    `<td class="dxf-cell"><span class="rdname">\u2014</span>` +
    `<label class="lbl-file" title="Upload DXF for this floor">\uD83D\uDCC1<input type="file" class="row-dxf" accept=".dxf" onchange="onRowFile(this)" style="display:none"/></label>` +
    `<button class="rprev" onclick="doFloorPreview(this)" disabled title="Preview this floor">\uD83D\uDC41\uFE0F</button></td>` +
    `<td><button onclick="rmStory(this)" style="background:none;border:none;color:var(--muted);cursor:pointer;font-size:13px">\u2715</button></td>`;
  tb.appendChild(tr);
  renum();
  updateDXFCount();
  checkGenerateReady();
}

function rmStory(b) { b.closest('tr').remove(); renum(); updateDXFCount(); checkGenerateReady(); }
function renum() { document.querySelectorAll('#stb tr').forEach((r,i) => r.cells[0].textContent = i+1); }

function getStories() {
  return Array.from(document.querySelectorAll('#stb tr')).map(r => [
    r.querySelector('.name-input').value,
    parseFloat(r.querySelector('.height-input').value) || 3.5
  ]);
}

// ── DXF count + generate readiness ──────────────────────────────
function updateDXFCount() {
  const inputs = document.querySelectorAll('.row-dxf');
  const total = inputs.length;
  const assigned = Array.from(inputs).filter(i => i.files.length > 0).length;
  const el = document.getElementById('dxf-count');
  el.textContent = assigned + ' / ' + total + ' floors have DXF assigned';
  el.style.color = (assigned === total && total > 0) ? 'var(--teal)' : 'var(--amber)';
  // Update range-to default to total
  const rto = document.getElementById('range-to');
  if (rto) rto.max = total;
}

function checkGenerateReady() {
  const inputs = Array.from(document.querySelectorAll('.row-dxf'));
  const allOk = inputs.length > 0 && inputs.every(i => i.files.length > 0);
  document.getElementById('bg').disabled = !allOk;
}

// ── copy-to-range panel ──────────────────────────────────────────
function toggleRange(el) {
  const body = document.getElementById('range-body');
  const open = body.style.display !== 'none';
  body.style.display = open ? 'none' : 'flex';
  el.textContent = open ? '\u25B8 Copy one floor\u2019s DXF to a range of floors'
                        : '\u25BE Copy one floor\u2019s DXF to a range of floors';
}

function applyRange() {
  const src  = parseInt(document.getElementById('range-src').value)  - 1;
  const from = parseInt(document.getElementById('range-from').value) - 1;
  const to   = parseInt(document.getElementById('range-to').value)   - 1;
  const inputs = Array.from(document.querySelectorAll('.row-dxf'));
  if (src < 0 || src >= inputs.length || !inputs[src].files[0]) {
    setStatus('Floor ' + (src+1) + ' has no DXF assigned.'); return;
  }
  const srcFile = inputs[src].files[0];
  for (let i = Math.max(0,from); i <= Math.min(inputs.length-1, to); i++) {
    assignFile(inputs[i], srcFile);
  }
  updateDXFCount();
  checkGenerateReady();
  setStatus('Copied ' + srcFile.name.split(/[\\/]/).pop() + ' to floors ' + (from+1) + '\u2013' + (to+1) + '.');
}

// ── drag-drop on master zone ─────────────────────────────────────
const dz = document.getElementById('dz');
dz.addEventListener('dragover', e => { e.preventDefault(); dz.style.borderColor='var(--blue)'; });
dz.addEventListener('dragleave', () => { dz.style.borderColor=''; });
dz.addEventListener('drop', e => {
  e.preventDefault(); dz.style.borderColor='';
  const f = e.dataTransfer.files[0];
  if (f && f.name.endsWith('.dxf')) {
    const dt = new DataTransfer(); dt.items.add(f);
    document.getElementById('fi').files = dt.files;
    onMasterFile(document.getElementById('fi'));
  }
});

// ── status helper ────────────────────────────────────────────────
function setStatus(msg, spin=false) {
  document.getElementById('status').innerHTML =
    spin ? `<span class="spin"></span>${msg}` : msg;
}

// ── preview helpers ──────────────────────────────────────────────
function showPreviewResult(d) {
  if (d.svg) document.getElementById('preview-wrap').innerHTML = d.svg;
  document.getElementById('summary').style.display = 'grid';
  document.getElementById('sg').textContent = d.grids_x + d.grids_y;
  document.getElementById('sc').textContent = d.columns;
  document.getElementById('sb').textContent = d.beams;
  document.getElementById('sw').textContent = d.walls;
  document.getElementById('ss').textContent = d.slabs;
  document.getElementById('so').textContent = d.openings;
  if (d.warnings && d.warnings.length) {
    document.getElementById('warn-box').style.display = 'block';
    document.getElementById('wlist').innerHTML = d.warnings.map(w => `<div class="wi">\u26A0 ${w}</div>`).join('');
  } else {
    document.getElementById('warn-box').style.display = 'none';
  }
}

// Main preview button — uses masterFile (or first row with a DXF)
async function doPreview() {
  let file = masterFile;
  if (!file) {
    const first = Array.from(document.querySelectorAll('.row-dxf')).find(i => i.files[0]);
    file = first ? first.files[0] : null;
  }
  if (!file) { setStatus('Upload a DXF file first.'); return; }
  document.getElementById('bp').disabled = true;
  setStatus('Parsing DXF\u2026', true);
  const fd = new FormData(); fd.append('dxf', file);
  try {
    const r = await fetch('/preview', {method:'POST', body:fd});
    const d = await r.json();
    if (!r.ok) { setStatus('Error: ' + (d.error||'Parse failed')); return; }
    showPreviewResult(d);
    setStatus('Preview ready.');
  } catch(e) { setStatus('Error: ' + e.message); }
  finally { document.getElementById('bp').disabled = false; }
}

// Per-row preview button — uses that row's DXF
async function doFloorPreview(btn) {
  const tr = btn.closest('tr');
  const inp = tr.querySelector('.row-dxf');
  if (!inp.files[0]) return;
  const rowNum = Array.from(tr.closest('tbody').rows).indexOf(tr) + 1;
  btn.disabled = true;
  setStatus('Parsing floor ' + rowNum + '\u2026', true);
  const fd = new FormData(); fd.append('dxf', inp.files[0]);
  try {
    const r = await fetch('/preview', {method:'POST', body:fd});
    const d = await r.json();
    if (!r.ok) { setStatus('Error: ' + (d.error||'Parse failed')); return; }
    showPreviewResult(d);
    setStatus('Floor ' + rowNum + ' preview ready.');
  } catch(e) { setStatus('Error: ' + e.message); }
  finally { btn.disabled = false; }
}

// ── generate ────────────────────────────────────────────────────
async function doGenerate() {
  const inputs = Array.from(document.querySelectorAll('.row-dxf'));
  const missing = inputs.map((inp,i) => inp.files[0] ? null : i+1).filter(x => x !== null);
  if (missing.length) {
    setStatus('\u26A0 Missing DXF for floor' + (missing.length>1?'s ':' ') + missing.join(', '));
    return;
  }
  document.getElementById('bg').disabled = true;
  document.getElementById('bd').style.display = 'none';
  setStatus('Generating Excel\u2026', true);
  const fd = new FormData();
  inputs.forEach((inp, i) => fd.append('dxf_floor_' + i, inp.files[0]));
  fd.append('stories', JSON.stringify(getStories()));
  fd.append('project', document.getElementById('pname').value);
  fd.append('save_path', document.getElementById('spath').value);
  try {
    const r = await fetch('/generate', {method:'POST', body:fd});
    const d = await r.json();
    if (!r.ok) { setStatus('Error: '+(d.error||'Generation failed')); return; }
    dlUrl = d.url;
    document.getElementById('bd').style.display = 'block';
    const wc = (d.warnings||[]).length;
    setStatus('\u2713 Excel generated' + (wc?' \u2014 '+wc+' warning'+(wc>1?'s':''):'') + ' \u2014 click Download.');
    if (d.warnings && d.warnings.length) {
      document.getElementById('warn-box').style.display = 'block';
      document.getElementById('wlist').innerHTML = d.warnings.map(w => `<div class="wi">\u26A0 ${w}</div>`).join('');
    }
  } catch(e) { setStatus('Error: '+e.message); }
  finally { checkGenerateReady(); }
}

function doDownload() { if (dlUrl) window.location.href = dlUrl; }

// Init
updateDXFCount();
</script>
</body></html>"""


# ── Request handler ───────────────────────────────────────────────
class Handler(http.server.BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        print(f"  {self.address_string()} — {fmt % args}")

    def send_json(self, code: int, data: dict):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, html: str):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/":
            self.send_html(HTML)

        elif parsed.path.startswith("/download/"):
            fname = parsed.path.split("/download/")[-1]
            fpath = OUTPUT_DIR / fname
            if not fpath.exists():
                self.send_json(404, {"error": "File not found"})
                return
            data = fpath.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type",
                "application/vnd.ms-excel.sheet.macroEnabled.12")
            self.send_header("Content-Disposition",
                f'attachment; filename="{fname}"')
            self.send_header("Content-Length", len(data))
            self.end_headers()
            self.wfile.write(data)

        else:
            self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)

        # Parse multipart form data
        ctype = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)

        fields = self._parse_multipart(ctype, raw)

        if parsed.path == "/preview":
            self._handle_preview(fields)
        elif parsed.path == "/generate":
            self._handle_generate(fields)
        else:
            self.send_json(404, {"error": "Not found"})

    def _parse_multipart(self, ctype: str, raw: bytes) -> dict:
        """Parse multipart/form-data into dict of {name: value_or_bytes}."""
        import email
        from email import policy as ep

        if "boundary=" not in ctype:
            return {}

        boundary = ctype.split("boundary=")[-1].strip().encode()
        parts = {}

        # Split on boundary
        delimiter = b"--" + boundary
        chunks = raw.split(delimiter)

        for chunk in chunks[1:]:  # skip preamble
            if chunk.strip() in (b"--", b"--\r\n", b""):
                continue
            if chunk.startswith(b"--"):
                continue
            # Separate headers from body
            if b"\r\n\r\n" in chunk:
                header_part, body = chunk.split(b"\r\n\r\n", 1)
            elif b"\n\n" in chunk:
                header_part, body = chunk.split(b"\n\n", 1)
            else:
                continue

            # Remove trailing boundary marker
            body = body.rstrip(b"\r\n")

            # Parse Content-Disposition
            header_str = header_part.decode("utf-8", errors="replace")
            name = None
            filename = None
            for line in header_str.split("\r\n"):
                if "Content-Disposition" in line:
                    for item in line.split(";"):
                        item = item.strip()
                        if item.startswith("name="):
                            name = item.split("=", 1)[1].strip('"')
                        elif item.startswith("filename="):
                            filename = item.split("=", 1)[1].strip('"')

            if name:
                if filename:
                    parts[name] = {"filename": filename, "data": body}
                else:
                    parts[name] = body.decode("utf-8", errors="replace")

        return parts

    def _handle_preview(self, fields: dict):
        try:
            dxf_field = fields.get("dxf")
            if not dxf_field or not isinstance(dxf_field, dict):
                self.send_json(400, {"error": "No DXF file uploaded"})
                return

            sid = str(uuid.uuid4())[:8]
            dxf_path = UPLOAD_DIR / f"{sid}.dxf"
            dxf_path.write_bytes(dxf_field["data"])

            parser = AEBDXFParser(str(dxf_path))
            result = parser.parse()
            svg    = build_svg(result)

            self.send_json(200, {
                "svg":      svg,
                "grids_x":  len(result.grids.x_positions_m),
                "grids_y":  len(result.grids.y_positions_m),
                "columns":  len(result.columns),
                "beams":    len(result.beams),
                "walls":    len(result.walls),
                "slabs":    sum(1 for s in result.slabs if not s.is_opening),
                "openings": sum(1 for s in result.slabs if s.is_opening),
                "warnings": result.warnings,
                "sid":      sid,
            })

        except Exception as e:
            self.send_json(500, {"error": str(e), "trace": traceback.format_exc()})

    def _handle_generate(self, fields: dict):
        try:
            if not TEMPLATE_XLSM.exists():
                self.send_json(500, {"error":
                    "Template workbook not found. Place AEB_ETABS_Master_Builder_v2_6.xlsm in the app folder."})
                return

            # ── Collect per-floor DXFs (Phase 2 multi-floor mode) ──
            # Keys: dxf_floor_0, dxf_floor_1, …, dxf_floor_N-1
            floor_dxfs = []
            idx = 0
            while True:
                key = f"dxf_floor_{idx}"
                if key not in fields:
                    break
                floor_dxfs.append(fields[key])
                idx += 1

            # Backward compat: v1.x clients send single 'dxf' field
            if not floor_dxfs:
                dxf_field = fields.get("dxf")
                if not dxf_field or not isinstance(dxf_field, dict):
                    self.send_json(400, {"error": "No DXF file uploaded"})
                    return
                floor_dxfs = [dxf_field]

            # Validate all per-floor fields are file uploads
            for i, f in enumerate(floor_dxfs):
                if not isinstance(f, dict) or "data" not in f:
                    self.send_json(400, {"error": f"Floor {i+1}: invalid DXF upload"})
                    return

            # Parse story list and validate floor count matches
            import json as _json
            floors = []
            stories_str = fields.get("stories", "")
            if isinstance(stories_str, str) and stories_str.strip():
                try:
                    floors = _json.loads(stories_str)
                except Exception:
                    pass
            print(f"DEBUG floors received: {floors}")

            if floors and len(floor_dxfs) > 1 and len(floor_dxfs) != len(floors):
                self.send_json(400, {"error":
                    f"Mismatch: {len(floor_dxfs)} DXFs submitted but story table has {len(floors)} rows."})
                return

            sid = str(uuid.uuid4())[:8]
            out_name = f"AEB_ETABS_{sid}.xlsm"
            out_path = OUTPUT_DIR / out_name

            # ── Save each floor's DXF and decide call mode ───────
            # Parse-once optimization: if all floor DXFs are byte
            # identical, parse one and reuse — equivalent to legacy
            # single-DXF mode and ~N× faster for typical-tower cases.
            ref_bytes = floor_dxfs[0]["data"]
            all_same = all(f["data"] == ref_bytes for f in floor_dxfs)

            if all_same or len(floor_dxfs) == 1:
                # Legacy single-DXF call: writer replicates across stories
                dxf_path = UPLOAD_DIR / f"{sid}.dxf"
                dxf_path.write_bytes(ref_bytes)
                writer = AEBExcelWriter(
                    template_path=str(TEMPLATE_XLSM),
                    dxf_path=str(dxf_path),
                    output_path=str(out_path),
                    floors=floors,
                )
            else:
                # Per-floor call: writer parses each and runs grid
                # clustering + column dedup
                floors_data = []
                for i, f in enumerate(floor_dxfs):
                    fp = UPLOAD_DIR / f"{sid}_f{i}.dxf"
                    fp.write_bytes(f["data"])
                    name   = floors[i][0] if i < len(floors) else f"F{i+1}"
                    height = floors[i][1] if i < len(floors) else 3.5
                    floors_data.append({
                        "name": name,
                        "height_m": float(height),
                        "dxf_path": str(fp),
                    })
                writer = AEBExcelWriter(
                    template_path=str(TEMPLATE_XLSM),
                    output_path=str(out_path),
                    floors_data=floors_data,
                )

            warnings = writer.write()

            self.send_json(200, {
                "url":      f"/download/{out_name}",
                "filename": out_name,
                "warnings": warnings,
            })

        except Exception as e:
            self.send_json(500, {"error": str(e), "trace": traceback.format_exc()})


# ── Main ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    HOST = "0.0.0.0"
    PORT = 8000

    print("=" * 50)
    print("  AEB CAD-to-ETABS Web App  v2.1")
    print("  AEB Engineering — Doha, Qatar")
    print("=" * 50)
    print(f"  Server : http://localhost:{PORT}")
    print(f"  Press Ctrl+C to stop")
    print("=" * 50)

    if not TEMPLATE_XLSM.exists():
        print(f"\n  WARNING: Template workbook not found!")
        print(f"  Place AEB_ETABS_Master_Builder_v2_6.xlsm")
        print(f"  in the same folder as this script.\n")

    server = http.server.HTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Server stopped.")
