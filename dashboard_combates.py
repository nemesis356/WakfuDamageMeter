"""Dashboard interativo pós-combate (v2.0.0.0) do Wakfu Damage Meter.

Arquitetura isolada sob demanda:
- Executa em processo próprio (`--dashboard` no executável compilado ou script direto),
  garantindo 0% de RAM consumida quando a janela do Dashboard estiver fechada.
- Servidor HTTP loopback estritamente local (`127.0.0.1:0`, 100% nativo Python `http.server`).
- Abre janela nativa limpa em modo aplicativo (`--app=` do Microsoft Edge / Chrome / Brave,
  com fallback automático para navegador padrão) e encerra o processo assim que a janela fecha.
- Zero dependências externas novas além das já existentes no projeto.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser

import historico_combates as hc
import modo_monoconta as mm

BREED_TO_AVATAR = {
    "1": "Feca.png", "2": "Osamodas.png", "3": "Enutrof.png", "4": "Sram.png",
    "5": "Xelor.png", "6": "Ecaflip.png", "7": "Eniripsa.png", "8": "Iop.png",
    "9": "Cra.png", "10": "Sadida.png", "11": "Sacrier.png", "12": "Pandawa.png",
    "13": "Roublard.png", "14": "Zobal.png", "15": "Ouginak.png", "16": "Steamer.png",
    "17": "Eliotrope.png", "18": "Eliotrope.png", "19": "Huppermago.png", "20": "Belefone.png",
}

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Dashboard</title>
<link rel="icon" href="/assets/favicon" type="image/x-icon" />
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<style>
  :root {
    --bg-canvas: #080C12;
    --bg-sidebar: #0B1018;
    --bg-panel: #0E1520;
    --bg-elevated: #141D2C;
    --bg-hover: #182334;
    --border: rgba(255, 255, 255, 0.075);
    --border-strong: rgba(228, 186, 94, 0.36);
    --text-primary: #F1F5F9;
    --text-secondary: #94A3B8;
    --text-muted: #64748B;
    --gold: #E4BA5E;
    --gold-bright: #F6D889;
    --gold-soft: rgba(228, 186, 94, 0.12);
    --teal: #2DD4BF;
    --violet: #A78BFA;
    --amber: #F59E0B;
    --coral: #FB7185;
    --danger: #F43F5E;
    --green: #4ADE80;
    --sky: #38BDF8;

    --el-fogo: #F06449;
    --el-agua: #38BDF8;
    --el-terra: #84CC16;
    --el-ar: #C084FC;
    --el-stasis: #E879F9;
    --el-luz: #FACC15;
    --el-neutro: #94A3B8;

    --font-display: 'Plus Jakarta Sans', 'Segoe UI', system-ui, sans-serif;
    --font-body: 'Inter', 'Segoe UI', system-ui, sans-serif;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100%;
    height: 100%;
    background: var(--bg-canvas);
    color: var(--text-primary);
    font-family: var(--font-body);
    font-size: 14px;
    line-height: 1.4;
    -webkit-font-smoothing: antialiased;
    overflow: hidden;
  }
  .num { font-variant-numeric: tabular-nums; }

  .app-shell {
    display: grid;
    grid-template-columns: 266px minmax(0, 1fr);
    height: 100vh;
    width: 100vw;
    background:
      radial-gradient(900px 420px at 78% -8%, rgba(228, 186, 94, 0.07), transparent 65%),
      radial-gradient(700px 380px at 26% 108%, rgba(45, 212, 191, 0.05), transparent 65%),
      var(--bg-canvas);
  }

  /* ================= SIDEBAR ================= */
  .sidebar {
    background: var(--bg-sidebar);
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    min-height: 0;
  }
  .sidebar-top {
    padding: 16px 15px 12px;
    border-bottom: 1px solid var(--border);
  }
  .brand-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 13px;
  }
  .brand-title {
    display: flex;
    align-items: center;
    gap: 10px;
    font-family: var(--font-display);
    font-weight: 800;
    font-size: 15.5px;
    letter-spacing: -0.02em;
    color: var(--text-primary);
  }
  /* Opção B aprovada: Placa Dourada sólida WDM */
  .wdm-solid {
    padding: 4px 9px;
    border-radius: 7px;
    background: linear-gradient(135deg, #F6D889 0%, #CFA03B 100%);
    font-family: var(--font-display);
    font-weight: 800;
    font-size: 12.5px;
    letter-spacing: 0.06em;
    color: #090D14;
    box-shadow: 0 3px 12px rgba(228, 186, 94, 0.28);
    line-height: 1.25;
  }
  .history-counter {
    font-size: 13px;
    font-weight: 600;
    color: var(--text-secondary);
  }
  .history-counter strong { color: var(--gold); }

  .search-wrap {
    position: relative;
    margin-bottom: 10px;
  }
  .search-wrap svg {
    position: absolute;
    left: 11px;
    top: 50%;
    transform: translateY(-50%);
    width: 15px;
    height: 15px;
    color: var(--text-muted);
    pointer-events: none;
  }
  .search-input {
    width: 100%;
    height: 35px;
    background: #0F1724;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0 12px 0 34px;
    color: var(--text-primary);
    font-family: var(--font-body);
    font-size: 13px;
    outline: none;
    transition: border-color 160ms ease-out;
  }
  .search-input:focus { border-color: var(--gold); }
  .search-input::placeholder { color: var(--text-muted); }

  .segmented {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    background: #0D141F;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 3px;
    gap: 2px;
  }
  .segmented button {
    border: none;
    background: transparent;
    color: var(--text-secondary);
    font-family: var(--font-body);
    font-size: 13px;
    font-weight: 500;
    padding: 5px 4px;
    border-radius: 6px;
    cursor: pointer;
    transition: background-color 160ms ease-out, color 160ms ease-out;
  }
  .segmented button.active {
    background: var(--gold-soft);
    color: var(--gold-bright);
    font-weight: 600;
  }

  /* Controles minimalistas abaixo do filtro */
  .sidebar-controls {
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .ctrl-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    font-size: 13px;
    color: var(--text-secondary);
  }
  .ctrl-label-wrap {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .ctrl-link {
    background: transparent;
    border: none;
    color: var(--text-muted);
    font-family: var(--font-body);
    font-size: 12.5px;
    font-weight: 500;
    cursor: pointer;
    padding: 0;
    white-space: nowrap;
    transition: color 150ms ease-out;
  }
  .ctrl-link:hover { color: var(--gold-bright); }
  .ctrl-link strong { color: var(--text-secondary); font-weight: 600; }

  /* Switch deslizante minimalista (Ouro para Rolha de Poço, Coral sutil para Selecionar) */
  .pill-switch {
    position: relative;
    width: 34px;
    height: 19px;
    border-radius: 99px;
    background: #172031;
    border: 1px solid rgba(255, 255, 255, 0.12);
    cursor: pointer;
    flex-shrink: 0;
    transition: background-color 180ms ease-out, border-color 180ms ease-out;
  }
  .pill-switch::after {
    content: "";
    position: absolute;
    top: 2px;
    left: 2px;
    width: 13px;
    height: 13px;
    border-radius: 50%;
    background: #8B9BB2;
    transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1), background-color 180ms ease-out;
  }
  .pill-switch.on {
    background: rgba(228, 186, 94, 0.24);
    border-color: var(--gold);
  }
  .pill-switch.on::after {
    transform: translateX(15px);
    background: var(--gold-bright);
  }
  .pill-switch.danger.on {
    background: rgba(244, 63, 94, 0.24);
    border-color: rgba(244, 63, 94, 0.72);
  }
  .pill-switch.danger.on::after {
    transform: translateX(15px);
    background: #FDA4AF;
  }

  .fight-list {
    flex: 1;
    overflow-y: auto;
    padding: 8px 10px;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .fight-list::-webkit-scrollbar { width: 6px; }
  .fight-list::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 99px; }

  .fight-item {
    position: relative;
    padding: 10px 12px 10px 13px;
    border-radius: 10px;
    background: transparent;
    border: 1px solid transparent;
    cursor: pointer;
    transition: background-color 160ms ease-out, border-color 160ms ease-out;
  }
  .fight-item:hover { background: rgba(255,255,255,0.032); }
  .fight-item.active {
    background: linear-gradient(90deg, rgba(228, 186, 94, 0.11), rgba(20, 29, 44, 0.72));
    border-color: var(--border-strong);
  }
  .fight-item.active::before {
    content: "";
    position: absolute;
    left: 0;
    top: 9px;
    bottom: 9px;
    width: 3px;
    border-radius: 0 3px 3px 0;
    background: var(--gold);
  }
  .fight-item.checked-row {
    background: rgba(244, 63, 94, 0.08);
    border-color: rgba(244, 63, 94, 0.28);
  }
  .fi-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 3px;
  }
  .fi-title {
    display: flex;
    align-items: center;
    font-weight: 600;
    font-size: 13.5px;
    color: var(--text-primary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    min-width: 0;
  }
  .fi-title-text {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .fi-check {
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1.5px solid rgba(148, 163, 184, 0.45);
    display: inline-grid;
    place-items: center;
    margin-right: 8px;
    flex-shrink: 0;
    font-size: 10px;
    color: transparent;
    transition: background-color 140ms ease-out, border-color 140ms ease-out;
  }
  .fi-check.checked {
    background: var(--danger);
    border-color: var(--coral);
    color: #FFFFFF;
  }
  .fi-id { color: var(--text-muted); font-weight: 500; margin-right: 5px; flex-shrink: 0; }
  .fi-pin { color: var(--gold); font-size: 13px; flex-shrink: 0; }
  .boss-ico-side {
    width: 16px;
    height: 16px;
    object-fit: contain;
    flex-shrink: 0;
    margin-right: 5px;
    filter: drop-shadow(0 1px 2px rgba(0, 0, 0, 0.55));
  }
  .boss-ico-head {
    width: 24px;
    height: 24px;
    object-fit: contain;
    flex-shrink: 0;
    filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.5));
  }
  .fi-metrics {
    display: flex;
    align-items: center;
    gap: 9px;
    font-size: 12.8px;
    color: var(--text-secondary);
    margin-bottom: 4px;
  }
  .fi-type { font-weight: 600; color: var(--teal); }
  .fi-type.pvp { color: var(--coral); }
  .fi-dmg { color: var(--gold-bright); font-weight: 600; }
  .fi-allies {
    font-size: 12.5px;
    color: var(--text-muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .sidebar-footer {
    padding: 11px 14px;
    border-top: 1px solid rgba(244, 63, 94, 0.28);
    background: rgba(244, 63, 94, 0.08);
    display: none;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }
  .sidebar-footer.open {
    display: grid;
  }
  .util-btn {
    height: 34px;
    background: #101826;
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text-secondary);
    font-family: var(--font-body);
    font-size: 13px;
    font-weight: 500;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    cursor: pointer;
    white-space: nowrap;
    transition: border-color 160ms ease-out, color 160ms ease-out, background-color 160ms ease-out;
  }
  .util-btn:hover { border-color: var(--gold); color: var(--text-primary); }
  .util-btn.danger-solid {
    background: rgba(244, 63, 94, 0.22);
    border-color: rgba(244, 63, 94, 0.55);
    color: #FFE4E6;
    font-weight: 600;
  }
  .util-btn.danger-solid:hover { background: rgba(244, 63, 94, 0.34); border-color: var(--coral); }
  .util-btn:disabled { opacity: 0.45; cursor: not-allowed; }

  /* ================= MAIN STAGE ================= */
  .main {
    display: flex;
    flex-direction: column;
    min-width: 0;
    min-height: 0;
    padding: 20px 26px 20px;
    gap: 14px;
    overflow-y: auto;
    background:
      radial-gradient(840px 220px at 18% -6%, rgba(242, 201, 76, 0.065), transparent 68%),
      transparent;
  }

  .empty-state {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    gap: 10px;
    color: var(--text-secondary);
    padding: 40px;
  }
  .empty-state h2 {
    font-family: var(--font-display);
    font-size: 20px;
    color: var(--text-primary);
  }
  .empty-state p { max-width: 44ch; font-size: 14px; }

  .fight-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding-bottom: 12px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  }
  .fh-left { min-width: 0; }
  .fh-title-row {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .fh-title {
    font-family: var(--font-display);
    font-size: 26px;
    font-weight: 800;
    letter-spacing: -0.028em;
    color: var(--text-primary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .fh-num {
    color: var(--gold);
    font-weight: 700;
    font-size: 18px;
  }
  .fh-meta {
    margin-top: 3px;
    font-size: 13.5px;
    color: var(--text-secondary);
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }
  .fh-meta .mode-text { color: var(--teal); font-weight: 600; }
  .fh-meta .mode-text.pvp { color: var(--coral); }
  .fh-meta .sep { color: var(--text-muted); }

  .fh-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
  }
  .action-btn {
    height: 36px;
    padding: 0 14px;
    border-radius: 8px;
    background: var(--bg-panel);
    border: 1px solid var(--border);
    color: var(--text-primary);
    font-family: var(--font-body);
    font-size: 13.5px;
    font-weight: 500;
    display: inline-flex;
    align-items: center;
    gap: 7px;
    cursor: pointer;
    transition: border-color 160ms ease-out, background-color 160ms ease-out;
  }
  .action-btn:hover { border-color: var(--gold); background: var(--bg-elevated); }
  .action-btn.pinned {
    border-color: var(--border-strong);
    background: var(--gold-soft);
    color: var(--gold-bright);
  }
  .collab-wrap {
    position: relative;
  }
  .fh-vsep {
    width: 1px;
    height: 18px;
    background: var(--border);
    margin: 0 2px;
  }
  .support-tip-wrap {
    position: relative;
    display: inline-flex;
  }
  .support-icon-btn {
    width: 34px;
    height: 34px;
    border-radius: 8px;
    background: transparent;
    border: 1px solid transparent;
    color: #8b95a8;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    text-decoration: none;
    cursor: pointer;
    transition: background-color 140ms ease-out, color 140ms ease-out;
  }
  .support-icon-btn:hover {
    background: var(--bg-elevated);
  }
  .support-icon-btn.pix:hover {
    color: #5bd4b5;
  }
  .support-icon-btn.bmc:hover {
    color: var(--gold);
  }
  .support-popover {
    position: absolute;
    top: calc(100% + 8px);
    right: -18px;
    width: 296px;
    background: var(--bg-panel);
    border: 1px solid #2b3448;
    border-radius: 12px;
    padding: 13px 15px;
    box-shadow: 0 18px 42px rgba(0, 0, 0, 0.72);
    z-index: 65;
    opacity: 0;
    visibility: hidden;
    transform: translateY(-4px);
    transition: opacity 150ms ease-out, transform 150ms ease-out, visibility 150ms ease-out;
    pointer-events: none;
    text-align: left;
  }
  .support-tip-wrap:hover .support-popover,
  .support-tip-wrap:focus-within .support-popover {
    opacity: 1;
    visibility: visible;
    transform: translateY(0);
  }
  .sp-lead {
    font-size: 12.5px;
    font-weight: 600;
    color: var(--text-primary);
    line-height: 1.42;
  }
  .sp-body {
    font-size: 12px;
    color: var(--text-secondary);
    line-height: 1.46;
    margin-top: 7px;
  }
  .sp-pix { color: #5bd4b5; font-weight: 600; }
  .sp-bmc { color: var(--gold); font-weight: 600; }
  .collab-caret {
    font-size: 10px;
    color: var(--text-muted);
    transition: transform 150ms ease-out;
  }
  .collab-wrap.open .collab-caret {
    transform: rotate(180deg);
    color: var(--gold);
  }
  .collab-menu {
    position: absolute;
    top: calc(100% + 8px);
    right: 0;
    width: 248px;
    background: var(--bg-panel);
    border: 1px solid #2c3548;
    border-radius: 12px;
    padding: 6px;
    box-shadow: 0 18px 42px rgba(0, 0, 0, 0.65);
    z-index: 60;
    display: none;
  }
  .collab-wrap.open .collab-menu {
    display: block;
  }
  .collab-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 9px 10px;
    border-radius: 8px;
    text-decoration: none;
    color: var(--text-primary);
    transition: background-color 140ms ease-out;
  }
  .collab-item:hover {
    background: var(--bg-elevated);
  }
  .collab-item:hover .collab-name,
  .collab-item:hover .collab-arrow {
    color: var(--gold-bright);
  }
  .collab-left {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }
  .collab-badge {
    width: 28px;
    height: 28px;
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .collab-badge.twitch { background: #9146ff; }
  .collab-badge.youtube { background: #ff0033; }
  .collab-name {
    font-size: 13px;
    font-weight: 600;
    line-height: 1.25;
    transition: color 140ms ease-out;
  }
  .collab-sub {
    font-size: 11px;
    color: var(--text-muted);
    line-height: 1.2;
  }
  .collab-arrow {
    font-size: 12px;
    color: var(--text-muted);
    transition: color 140ms ease-out;
  }

  /* ================= KPI STRIP (FAIXA TÁTICA UNIFICADA SEM CAIXAS) ================= */
  .kpi-grid {
    display: grid;
    grid-template-columns: 1.30fr 1.18fr 1.18fr 0.94fr;
    background: transparent;
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.11);
    padding: 4px 0 16px;
    overflow: visible;
  }
  .kpi-cell {
    padding: 2px 20px 2px 0;
    border-right: 1px solid rgba(255, 255, 255, 0.08);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 5px;
  }
  .kpi-cell + .kpi-cell { padding-left: 20px; }
  .kpi-cell:last-child { padding-right: 0; border-right: none; }
  .kpi-label {
    font-size: 13px;
    font-weight: 500;
    color: var(--text-secondary);
    white-space: nowrap;
  }
  .kpi-cell:first-child .kpi-label {
    color: var(--gold);
    font-weight: 600;
  }
  .kpi-val {
    font-family: var(--font-display);
    font-size: 25px;
    font-weight: 800;
    letter-spacing: -0.025em;
    color: var(--text-primary);
    line-height: 1.12;
  }
  .kpi-cell:first-child .kpi-val {
    font-size: 35px;
    letter-spacing: -0.032em;
    line-height: 1.06;
  }
  .kpi-val.gold { color: var(--gold-bright); }
  .kpi-sub {
    font-size: 13px;
    color: var(--text-muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .kpi-sub strong { color: var(--text-secondary); font-weight: 600; }

  /* ================= WORKSPACE GRID ================= */
  .workspace {
    display: grid;
    grid-template-columns: minmax(0, 1.66fr) minmax(360px, 0.82fr);
    gap: 15px;
    flex: 1;
    min-height: 0;
  }

  .panel {
    background: var(--bg-panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    display: flex;
    flex-direction: column;
    min-height: 0;
  }
  .panel-head {
    padding: 13px 18px 11px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .panel-title {
    font-family: var(--font-display);
    font-size: 16px;
    font-weight: 700;
    letter-spacing: -0.015em;
    color: var(--text-primary);
  }
  .panel-sub {
    font-size: 13px;
    color: var(--text-secondary);
    margin-top: 2px;
  }

  .origin-legend {
    display: flex;
    align-items: center;
    gap: 14px;
    font-size: 13px;
    color: var(--text-secondary);
  }
  .legend-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .swatch {
    width: 11px;
    height: 11px;
    border-radius: 3px;
    display: inline-block;
  }
  .swatch.dir { background: var(--teal); }
  .swatch.inv { background: var(--violet); }
  .swatch.ind {
    background: repeating-linear-gradient(
      -45deg,
      #F59E0B,
      #F59E0B 3px,
      #92400E 3px,
      #92400E 6px
    );
  }

  /* ================= COMBATANTS LIST ================= */
  .combatants-body {
    padding: 4px 0 6px;
    display: flex;
    flex-direction: column;
    gap: 0;
    overflow-y: auto;
    flex: 1;
  }
  .combatants-body::-webkit-scrollbar { width: 6px; }
  .combatants-body::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 99px; }

  .char-row {
    position: relative;
    display: grid;
    grid-template-columns: 40px minmax(0, 1fr) auto;
    align-items: center;
    gap: 10px;
    padding: 11px 18px;
    background: transparent;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    cursor: pointer;
    transition: background-color 150ms ease-out;
  }
  .char-row:last-child { border-bottom: none; }
  .char-row:hover { background: rgba(255, 255, 255, 0.028); }
  .char-row.selected {
    background: linear-gradient(90deg, rgba(228, 186, 94, 0.11) 0%, rgba(228, 186, 94, 0.025) 65%, transparent 100%);
  }
  .char-row.selected::before {
    content: "";
    position: absolute;
    left: 0;
    top: 8px;
    bottom: 8px;
    width: 3px;
    border-radius: 0 3px 3px 0;
    background: var(--gold-bright);
  }

  .avatar-wrap {
    position: relative;
    width: 40px;
    height: 40px;
  }
  .avatar-img {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    object-fit: cover;
    border: 2px solid rgba(255,255,255,0.16);
    background: #141D2C;
  }
  .avatar-fallback {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    border: 2px solid rgba(255,255,255,0.16);
    background: #182334;
    color: var(--gold-bright);
    display: grid;
    place-items: center;
    font-weight: 700;
    font-size: 14px;
  }
  .char-row.rank-1 .avatar-img,
  .char-row.rank-1 .avatar-fallback { border-color: var(--gold); }
  .rank-tag {
    position: absolute;
    right: -3px;
    bottom: -2px;
    min-width: 19px;
    height: 17px;
    padding: 0 4px;
    border-radius: 99px;
    background: #090D14;
    border: 1px solid rgba(255,255,255,0.16);
    color: var(--text-primary);
    font-size: 11px;
    font-weight: 700;
    display: grid;
    place-items: center;
  }
  .char-row.rank-1 .rank-tag {
    background: var(--gold);
    border-color: var(--gold-bright);
    color: #090D14;
  }

  .char-mid { min-width: 0; display: flex; flex-direction: column; gap: 5px; }
  .char-top-line {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 7px;
  }
  .char-name {
    font-family: var(--font-display);
    font-weight: 700;
    font-size: 14.5px;
    color: var(--text-primary);
  }
  .char-row.rank-1 .char-name { color: var(--gold-bright); }
  .char-class {
    font-size: 13px;
    color: var(--text-secondary);
    padding-right: 3px;
  }

  .elem-list {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    margin-left: 4px;
    padding-left: 8px;
    border-left: 1px solid rgba(255, 255, 255, 0.09);
  }
  .el-clean {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 12px;
    font-weight: 500;
    color: var(--text-secondary);
    white-space: nowrap;
    cursor: help;
  }
  .el-clean .el-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--el-color, #94A3B8);
    opacity: 0.42;
    flex-shrink: 0;
  }
  .el-clean.dom {
    color: var(--el-color, var(--text-primary));
    font-weight: 700;
  }
  .el-clean.dom .el-dot {
    width: 7px;
    height: 7px;
    opacity: 1;
    box-shadow: 0 0 8px color-mix(in srgb, var(--el-color, #94A3B8) 55%, transparent);
  }

  .rank-legend-row {
    display: inline-flex;
    align-items: center;
    gap: 11px;
    margin-top: 3px;
    font-size: 12px;
    color: var(--text-secondary);
    flex-wrap: wrap;
  }
  .rank-legend-row .legend-item {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 12px;
  }
  .el-swatch {
    width: 7.5px;
    height: 7.5px;
    border-radius: 50%;
    display: inline-block;
  }
  .chart-legend-inline {
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 11px;
    margin-top: 3px;
    font-size: 12px;
    color: var(--text-secondary);
  }
  .cl-item {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    white-space: nowrap;
    cursor: pointer;
    user-select: none;
    transition: opacity 0.15s ease;
  }
  .cl-item.off {
    opacity: 0.35;
    text-decoration: line-through;
  }
  .cl-dot {
    width: 7.5px;
    height: 7.5px;
    border-radius: 50%;
    flex-shrink: 0;
  }
  .cl-dot.team {
    background: #94A3B8;
    box-shadow: 0 0 0 2px rgba(148, 163, 184, 0.22);
  }
  .cl-dot.char {
    background: #FFE066;
    box-shadow: 0 0 8px rgba(255, 224, 102, 0.45);
  }
  .cl-dot.armor {
    background: #34D399;
    box-shadow: 0 0 8px rgba(52, 211, 153, 0.45);
  }
  .cl-dot.heal {
    background: #38BDF8;
    box-shadow: 0 0 8px rgba(56, 189, 248, 0.45);
  }

  .bar-track {
    width: 100%;
    height: 7px;
    border-radius: 99px;
    background: rgba(255, 255, 255, 0.06);
    overflow: hidden;
    display: flex;
  }
  .bar-seg { height: 100%; }
  .bar-seg.dir { background: var(--teal); }
  .char-row.rank-1 .bar-seg.dir { background: linear-gradient(90deg, #E4BA5E, #F6D889); }
  .bar-seg.inv { background: var(--violet); }
  .bar-seg.ind {
    background: repeating-linear-gradient(
      -45deg,
      #F59E0B,
      #F59E0B 4px,
      #B45309 4px,
      #B45309 8px
    );
  }
  .bar-seg.el-seg {
    background: var(--el-color, #94A3B8);
    border-right: 1px solid rgba(9, 13, 20, 0.55);
  }
  .bar-seg.el-seg:last-child { border-right: none; }

  .char-stats {
    display: flex;
    align-items: center;
    flex-wrap: nowrap;
    gap: 6px;
    font-size: 11.4px;
    color: var(--text-secondary);
    white-space: nowrap;
  }
  .char-stats span { cursor: help; }
  .char-stats strong { color: var(--text-primary); font-weight: 600; }
  .stat-arm { color: var(--green); font-weight: 500; }
  .stat-heal { color: var(--sky); font-weight: 500; }
  .stat-rec { color: #FB923C; font-weight: 500; }

  .char-right {
    text-align: right;
    min-width: 74px;
  }
  .char-dmg {
    font-family: var(--font-display);
    font-size: 16.5px;
    font-weight: 800;
    color: var(--text-primary);
    letter-spacing: -0.02em;
  }
  .char-share {
    font-size: 12.5px;
    color: var(--text-secondary);
  }

  /* ================= RIGHT COLUMN ================= */
  .right-col {
    display: grid;
    grid-template-rows: 292px 1fr;
    gap: 16px;
    min-height: 0;
  }

  .mini-seg {
    display: inline-grid;
    grid-auto-flow: column;
    background: #0B111B;
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 2px;
    gap: 2px;
    flex-shrink: 0;
  }
  .mini-seg button {
    border: none;
    background: transparent;
    color: var(--text-secondary);
    font-family: var(--font-body);
    font-size: 13px;
    font-weight: 500;
    padding: 5px 10px;
    border-radius: 5px;
    cursor: pointer;
    white-space: nowrap;
  }
  .mini-seg button.active {
    background: var(--gold-soft);
    color: var(--gold-bright);
    font-weight: 600;
  }

  .panel-head.chart-panel-head {
    flex-direction: column;
    align-items: stretch;
    gap: 6px;
    padding: 11px 16px 8px;
  }
  .chart-top-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .chart-sub-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    min-height: 22px;
  }
  .chart-sub-row .panel-sub {
    margin-top: 0;
    min-width: 0;
    overflow: hidden;
  }
  .chart-sub-row .chart-legend-inline {
    flex-wrap: nowrap;
    gap: 10px;
    white-space: nowrap;
  }
  .chart-nav {
    display: none;
    align-items: center;
    gap: 1px;
    background: #0B111B;
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 1px 4px;
    font-size: 11px;
    color: var(--text-secondary);
    flex-shrink: 0;
  }
  .chart-nav.visible { display: inline-flex; }
  .chart-nav button {
    border: none;
    background: transparent;
    color: var(--text-secondary);
    font-family: var(--font-body);
    font-size: 12px;
    font-weight: 700;
    padding: 2px 5px;
    border-radius: 999px;
    cursor: pointer;
    line-height: 1;
    transition: background-color 120ms ease, color 120ms ease;
  }
  .chart-nav button:hover:not(:disabled) {
    background: var(--gold-soft);
    color: var(--gold-bright);
  }
  .chart-nav button:disabled {
    opacity: 0.28;
    cursor: default;
  }
  .chart-nav-range {
    font-family: var(--font-mono, Inter, Segoe UI);
    font-size: 11px;
    font-weight: 600;
    color: var(--text-primary);
    padding: 0 4px;
    white-space: nowrap;
  }

  .chart-wrap {
    flex: 1;
    padding: 4px 10px 6px;
    display: flex;
    align-items: stretch;
    justify-content: stretch;
    min-height: 0;
  }
  .chart-wrap svg { width: 100%; height: 100%; display: block; }

  .drill-body {
    padding: 4px 0 6px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 0;
    flex: 1;
  }
  .drill-body::-webkit-scrollbar { width: 6px; }
  .drill-body::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 99px; }

  .skill-row {
    display: grid;
    grid-template-columns: 34px 1fr auto;
    align-items: center;
    gap: 11px;
    padding: 9px 16px;
    background: transparent;
    border-bottom: 1px solid rgba(255, 255, 255, 0.055);
    transition: background-color 150ms ease-out;
  }
  .skill-row:last-child { border-bottom: none; }
  .skill-row:hover { background: rgba(255, 255, 255, 0.024); }
  .skill-ico {
    width: 34px;
    height: 34px;
    border-radius: 6px;
    border: 1px solid rgba(228, 186, 94, 0.45);
    background: #0A0F18;
    object-fit: cover;
  }
  .skill-ico-fallback {
    width: 34px;
    height: 34px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: #141D2C;
    color: var(--gold);
    display: grid;
    place-items: center;
    font-weight: 700;
    font-size: 12px;
  }
  .skill-main { min-width: 0; }
  .skill-name-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 4px;
  }
  .skill-name {
    font-weight: 600;
    font-size: 13.5px;
    color: var(--text-primary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .skill-sub {
    font-size: 12.5px;
    color: var(--text-secondary);
    white-space: nowrap;
  }
  .skill-bar-bg {
    height: 5px;
    border-radius: 99px;
    background: rgba(255,255,255,0.06);
    overflow: hidden;
  }
  .skill-bar-fill {
    height: 100%;
    border-radius: 99px;
    background: linear-gradient(90deg, var(--gold), var(--gold-bright));
  }
  .skill-val {
    text-align: right;
    min-width: 72px;
  }
  .skill-dmg { font-weight: 700; font-size: 14px; color: var(--text-primary); }
  .skill-pct { font-size: 12.5px; color: var(--text-secondary); }

  /* ================= MODALS ================= */
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(4, 7, 12, 0.76);
    backdrop-filter: blur(4px);
    display: none;
    align-items: center;
    justify-content: center;
    z-index: 100;
  }
  .modal-backdrop.open { display: flex; }
  .modal-box {
    width: 440px;
    max-width: calc(100vw - 32px);
    background: #0F1724;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 14px;
    padding: 20px 22px;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .modal-title {
    font-family: var(--font-display);
    font-size: 17px;
    font-weight: 700;
    color: var(--text-primary);
  }
  .modal-desc {
    font-size: 13.5px;
    color: var(--text-secondary);
    line-height: 1.5;
  }
  .modal-input {
    width: 100%;
    height: 38px;
    background: #090E17;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0 12px;
    color: var(--text-primary);
    font-family: var(--font-body);
    font-size: 13.5px;
    outline: none;
  }
  .modal-input:focus { border-color: var(--gold); }
  .modal-actions {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 4px;
  }
  .btn-primary {
    height: 36px;
    padding: 0 16px;
    border-radius: 8px;
    border: none;
    background: linear-gradient(135deg, #F6D889 0%, #CFA03B 100%);
    color: #090D14;
    font-family: var(--font-body);
    font-size: 13.5px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-danger {
    height: 36px;
    padding: 0 16px;
    border-radius: 8px;
    border: 1px solid rgba(244, 63, 94, 0.6);
    background: rgba(244, 63, 94, 0.24);
    color: #FFE4E6;
    font-family: var(--font-body);
    font-size: 13.5px;
    font-weight: 600;
    cursor: pointer;
  }
  .btn-danger:hover { background: rgba(244, 63, 94, 0.36); }

  .ignored-list {
    display: flex;
    flex-direction: column;
    gap: 6px;
    max-height: 180px;
    overflow-y: auto;
  }
  .ignored-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 7px 11px;
    border-radius: 8px;
    background: #0A101B;
    border: 1px solid var(--border);
    font-size: 13px;
  }
  .ignored-rm {
    background: transparent;
    border: none;
    color: var(--coral);
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
  }
  .ignored-add-row {
    display: flex;
    gap: 8px;
  }

  .toast {
    position: fixed;
    right: 22px;
    bottom: 20px;
    padding: 10px 16px;
    border-radius: 10px;
    background: #141E2E;
    border: 1px solid var(--border-strong);
    color: var(--gold-bright);
    font-size: 13px;
    font-weight: 600;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.5);
    opacity: 0;
    transform: translateY(8px);
    pointer-events: none;
    transition: opacity 180ms ease-out, transform 180ms ease-out;
    z-index: 200;
  }
  .toast.show { opacity: 1; transform: translateY(0); }

  .legal-footer {
    margin-top: auto;
    padding-top: 12px;
    border-top: 1px solid var(--border);
    color: var(--text-muted);
    font-size: 11.5px;
    line-height: 1.45;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 6px 16px;
    flex-shrink: 0;
  }

  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { transition: none !important; }
  }
</style>
</head>
<body>
<div class="app-shell">
  <aside class="sidebar">
    <div class="sidebar-top">
      <div class="brand-row">
        <div class="brand-title">
          <span class="wdm-solid">WDM</span>
          <span>Combates</span>
        </div>
        <span class="history-counter num"><strong id="fightCount">0</strong> / 100</span>
      </div>
      <div class="search-wrap">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="11" cy="11" r="7"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line>
        </svg>
        <input id="searchInput" class="search-input" type="text" placeholder="Buscar chefe, monstro ou jogador..." />
      </div>
      <div class="segmented" role="tablist" id="filterSeg">
        <button data-filter="all" class="active">Todos</button>
        <button data-filter="pinned">Fixadas</button>
        <button data-filter="PvM">PvM</button>
        <button data-filter="PvP">PvP</button>
      </div>
      <div class="sidebar-controls">
        <div class="ctrl-row">
          <span class="ctrl-label-wrap">
            <span>Ignorar Rolha de Poço</span>
          </span>
          <button id="swIgnoreDummy" class="pill-switch" role="switch" aria-checked="false" title="Não gravar novas lutas contra Rolha de Poço"></button>
        </div>
        <div class="ctrl-row">
          <button id="btnIgnoredMonsters" class="ctrl-link">Monstros ignorados (<strong id="ignoredCount">0</strong>)</button>
          <span class="ctrl-label-wrap">
            <span style="font-size:12.5px;color:var(--text-muted)">Excluir</span>
            <button id="swSelectMode" class="pill-switch danger" role="switch" aria-checked="false" title="Mostrar caixas para selecionar e excluir lutas"></button>
          </span>
        </div>
      </div>
    </div>

    <div class="fight-list" id="fightList"></div>

    <div class="sidebar-footer" id="sidebarFooter"></div>
  </aside>

  <main class="main" id="mainStage">
    <div class="empty-state" id="emptyState">
      <h2>Nenhum combate registrado ainda</h2>
      <p>Assim que você concluir uma luta no Wakfu, ela aparecerá automaticamente aqui com elementos, origens do dano, críticos, gráficos por turno e feitiços detalhados.</p>
    </div>

    <div id="fightView" style="display:none;flex-direction:column;gap:16px;flex:1;min-height:0;">
      <header class="fight-header">
        <div class="fh-left">
          <div class="fh-title-row">
            <span class="fh-num num" id="hdrNum">#1</span>
            <h1 class="fh-title" id="hdrTitle">Combate</h1>
          </div>
          <div class="fh-meta num" id="hdrMeta"></div>
        </div>
        <div class="fh-actions">
          <div class="support-tip-wrap">
            <a class="support-icon-btn pix" href="https://livepix.gg/nemesisrafa" target="_blank" rel="noopener noreferrer" aria-label="Apoio voluntário via LivePix">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l4.2 4.2a2.5 2.5 0 0 1 0 3.5L12 15l-4.2-4.3a2.5 2.5 0 0 1 0-3.5L12 3z"/><path d="M12 21l4.2-4.2a2.5 2.5 0 0 0 0-3.5L12 9l-4.2 4.3a2.5 2.5 0 0 0 0 3.5L12 21z" opacity="0.65"/></svg>
            </a>
            <div class="support-popover" role="tooltip">
              <div class="sp-lead">O Wakfu Damage Meter é completamente gratuito e sem anúncios.</div>
              <div class="sp-body">Se você quiser apoiar o projeto, cada doação voluntária no <span class="sp-pix">LivePix</span> ajuda muito a manter a ferramenta evoluindo e acessível a todos! (100% opcional, sem benefícios pagos.)</div>
            </div>
          </div>
          <div class="support-tip-wrap">
            <a class="support-icon-btn bmc" href="https://buymeacoffee.com/nemesisrafa" target="_blank" rel="noopener noreferrer" aria-label="Apoio voluntário via Buy Me a Coffee">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 8h1.5a3.5 3.5 0 0 1 0 7H17"/><path d="M4 8h13v7a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5V8z"/><path d="M7.5 4v1.5M11.5 3.5V5.5"/></svg>
            </a>
            <div class="support-popover" role="tooltip">
              <div class="sp-lead">O Wakfu Damage Meter é completamente gratuito e sem anúncios.</div>
              <div class="sp-body">Se você quiser apoiar o projeto, cada doação voluntária no <span class="sp-bmc">Buy Me a Coffee</span> ajuda muito a manter a ferramenta evoluindo e acessível a todos! (100% opcional, sem benefícios pagos.)</div>
            </div>
          </div>
          <div class="fh-vsep"></div>
          <div class="collab-wrap" id="collabWrap">
            <button class="action-btn" id="btnCollab" type="button" aria-haspopup="true" aria-expanded="false">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#E4BA5E" stroke-width="2" aria-hidden="true"><path d="M12 2l2.9 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l7.1-1.01L12 2z"/></svg>
              <span>Colaboradores</span>
              <span class="collab-caret">▾</span>
            </button>
            <div class="collab-menu" id="collabMenu" role="menu">
              <a class="collab-item" href="https://www.twitch.tv/dasnevespt" target="_blank" rel="noopener noreferrer" role="menuitem">
                <div class="collab-left">
                  <div class="collab-badge twitch">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4.2 2L2 5.8V20h5.2v2.8L10 20h4.1L21 13.1V2H4.2z" fill="#fff"/><path d="M19 12.2L15.8 15.4h-4.6l-2.8 2.8v-2.8H4.8V4h14.2v8.2z" fill="#9146ff"/><rect x="14.2" y="6.8" width="2" height="5.2" fill="#fff"/><rect x="9.8" y="6.8" width="2" height="5.2" fill="#fff"/></svg>
                  </div>
                  <div>
                    <div class="collab-name">DasNevesPT</div>
                    <div class="collab-sub">Twitch</div>
                  </div>
                </div>
                <span class="collab-arrow">↗</span>
              </a>
              <a class="collab-item" href="https://www.youtube.com/@Raikyuwakfu" target="_blank" rel="noopener noreferrer" role="menuitem">
                <div class="collab-left">
                  <div class="collab-badge youtube">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M10 8.5L16.5 12 10 15.5V8.5z" fill="#fff"/></svg>
                  </div>
                  <div>
                    <div class="collab-name">Raikyu</div>
                    <div class="collab-sub">YouTube</div>
                  </div>
                </div>
                <span class="collab-arrow">↗</span>
              </a>
            </div>
          </div>
          <button class="action-btn" id="btnPin">Fixar combate</button>
          <button class="action-btn" id="btnRename">Renomear</button>
        </div>
      </header>

      <section class="kpi-grid">
        <div class="kpi-cell">
          <span class="kpi-label">Dano do grupo</span>
          <span class="kpi-val gold num" id="kpiDmg">0</span>
          <span class="kpi-sub num" id="kpiDmgSub"></span>
        </div>
        <div class="kpi-cell">
          <span class="kpi-label">Cura e armadura</span>
          <span class="kpi-val num" id="kpiSup">0</span>
          <span class="kpi-sub num" id="kpiSupSub"></span>
        </div>
        <div class="kpi-cell">
          <span class="kpi-label">Maior golpe</span>
          <span class="kpi-val num" id="kpiMax">0</span>
          <span class="kpi-sub" id="kpiMaxSub"></span>
        </div>
        <div class="kpi-cell">
          <span class="kpi-label">Turnos e críticos</span>
          <span class="kpi-val num" id="kpiTurns">0 turnos</span>
          <span class="kpi-sub num" id="kpiCritSub"></span>
        </div>
      </section>

      <section class="workspace">
        <div class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Ranking de combatentes</h2>
              <div class="panel-sub" id="rankLegend">
                <span class="rank-legend-row">
                  <span class="legend-item" title="Dano direto de feitiços e armas"><span class="swatch dir"></span>Direto</span>
                  <span class="legend-item" title="Dano de invocações e clones com turno próprio"><span class="swatch inv"></span>Invocações</span>
                  <span class="legend-item" title="Venenos, glifos, armadilhas, bombas, torres, Gãodra e sublimações"><span class="swatch ind"></span>Indireto</span>
                </span>
              </div>
            </div>
            <div class="mini-seg">
              <button id="btnBarOrigin" class="active" title="Exibe proporção Direto / Invocações / Indireto">Origem</button>
              <button id="btnBarElements" title="Exibe proporção por elemento (Fogo, Água, Terra, Ar, Stasis, Luz)">Elementos</button>
            </div>
          </div>
          <div class="combatants-body" id="combatantsBody"></div>
        </div>

        <div class="right-col">
          <div class="panel">
            <div class="panel-head chart-panel-head">
              <div class="chart-top-row">
                <h2 class="panel-title">Evolução por turno</h2>
                <div class="mini-seg">
                  <button id="btnBurst" class="active">Por turno</button>
                  <button id="btnCumul">Acumulado</button>
                </div>
              </div>
              <div class="chart-sub-row">
                <div class="panel-sub" id="chartSub">Dano da equipe por turno</div>
                <div class="chart-nav" id="chartNav" aria-label="Navegar turnos">
                  <button id="btnTurnPrevPage" title="Voltar 6 turnos">&laquo;</button>
                  <button id="btnTurnPrev" title="Voltar 1 turno">&lsaquo;</button>
                  <span class="chart-nav-range" id="chartNavRange"></span>
                  <button id="btnTurnNext" title="Avançar 1 turno">&rsaquo;</button>
                  <button id="btnTurnNextPage" title="Avançar 6 turnos">&raquo;</button>
                </div>
              </div>
            </div>
            <div class="chart-wrap" id="chartWrap"></div>
          </div>

          <div class="panel">
            <div class="panel-head">
              <div>
                <h2 class="panel-title" id="drillTitle">Feitiços</h2>
                <div class="panel-sub" id="drillSub">Detalhamento do personagem selecionado</div>
              </div>
              <div class="mini-seg">
                <button id="btnTabSkills" class="active">Feitiços</button>
                <button id="btnTabTargets">Alvos</button>
              </div>
            </div>
            <div class="drill-body" id="drillBody"></div>
          </div>
        </div>
      </section>
    </div>

    <footer class="legal-footer">
      <span>WAKFU é um MMORPG publicado pela Ankama. "Wakfu Damage Meter" é uma ferramenta gratuita, não oficial e sem qualquer vínculo com a Ankama.</span>
      <span>Ícones e marcas do jogo pertencem à Ankama Games.</span>
    </footer>
  </main>
</div>

<!-- Modal Renomear -->
<div class="modal-backdrop" id="modalRename">
  <div class="modal-box">
    <h3 class="modal-title">Renomear combate</h3>
    <p class="modal-desc">Defina um título personalizado (deixe em branco para voltar ao nome automático do chefe).</p>
    <input type="text" class="modal-input" id="renameInput" placeholder="Ex.: Calabouço Sor'Hon S21" />
    <div class="modal-actions">
      <button class="action-btn" id="renameCancel">Cancelar</button>
      <button class="btn-primary" id="renameSave">Salvar</button>
    </div>
  </div>
</div>

<!-- Modal Confirmar Exclusão -->
<div class="modal-backdrop" id="modalDelete">
  <div class="modal-box">
    <h3 class="modal-title">Excluir combates selecionados?</h3>
    <p class="modal-desc" id="deleteConfirmText">Esta ação removerá permanentemente as lutas selecionadas do banco local.</p>
    <div class="modal-actions">
      <button class="action-btn" id="deleteCancel">Cancelar</button>
      <button class="btn-danger" id="deleteConfirm">Excluir permanentemente</button>
    </div>
  </div>
</div>

<!-- Modal Monstros Ignorados -->
<div class="modal-backdrop" id="modalIgnored">
  <div class="modal-box">
    <h3 class="modal-title">Monstros ignorados</h3>
    <p class="modal-desc">Lutas cujo inimigo principal esteja nesta lista não serão salvas no histórico. Lutas antigas continuam disponíveis até você excluí-las.</p>
    <div class="ignored-add-row">
      <input type="text" class="modal-input" id="ignoredInput" placeholder="Nome exato do monstro (ex.: Papatudo)" />
      <button class="btn-primary" id="ignoredAddBtn">Adicionar</button>
    </div>
    <div class="ignored-list" id="ignoredList"></div>
    <div class="modal-actions">
      <button class="action-btn" id="ignoredClose">Fechar</button>
    </div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
const ELEM_COLORS = {
  "Fogo": "var(--el-fogo)",
  "Água": "var(--el-agua)",
  "Terra": "var(--el-terra)",
  "Ar": "var(--el-ar)",
  "Stasis": "var(--el-stasis)",
  "Luz": "var(--el-luz)",
  "Neutro": "var(--el-neutro)"
};

const fmtInt = (n) => Math.round(n || 0).toLocaleString("pt-BR");
const fmtCompact = (n) => {
  n = Math.round(n || 0);
  if (n >= 1000000) return (n / 1000000).toFixed(2).replace(".", ",") + "M";
  if (n >= 1000) return (n / 1000).toFixed(1).replace(".", ",") + "K";
  return String(n);
};
const fmtDur = (sec) => {
  sec = Math.max(0, Math.round(sec || 0));
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return m > 0 ? `${m}m ${String(s).padStart(2, "0")}s` : `${s}s`;
};
const escHtml = (s) => String(s || "").replace(/[&<>"']/g, (m) => (
  {"&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"}[m]
));

let fightsList = [];
let currentFight = null;
let currentFightId = null;
let selectedCharName = null;
let activeFilter = "all";
let searchQuery = "";
let barMode = "origin";
let chartMode = "burst";
let chartVisibleByChar = {};
try {
  const savedVis = JSON.parse(localStorage.getItem("wdm_chart_vis_by_char") || "{}");
  if (savedVis && typeof savedVis === "object") chartVisibleByChar = savedVis;
} catch (e) {}
function getChartVisible(charName) {
  const key = charName || "__default__";
  if (!chartVisibleByChar[key]) {
    chartVisibleByChar[key] = { team: false, char: true, armor: true, heal: true };
  }
  return chartVisibleByChar[key];
}
function saveChartVisible() {
  try {
    localStorage.setItem("wdm_chart_vis_by_char", JSON.stringify(chartVisibleByChar));
  } catch (e) {}
}
const CHART_MAX_TURNS = 6;
let chartWindowEnd = null;
let chartWindowFightId = null;
let drillTab = "skills";

const BOSS_META = {
  dungeon: { url: "/assets/boss/dungeon", label: "Chefe de Calabouço" },
  ultimate: { url: "/assets/boss/ultimate", label: "Chefe Supremo" },
  archmonster: { url: "/assets/boss/archmonster", label: "Arquimonstro" },
};

function bossIconHtml(kind, cls) {
  const info = kind ? BOSS_META[kind] : null;
  if (!info) return "";
  return `<img class="${cls}" src="${info.url}" alt="${info.label}" title="${info.label}" onerror="this.style.display='none'" />`;
}
let selectMode = false;
let selectedIds = new Set();
let prefs = { ignore_training_dummy: false, ignored_monsters: [] };
let lastListSignature = "";

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.remove("show"), 2400);
}

async function apiJson(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return await res.json();
}

async function loadPrefs() {
  try {
    prefs = await apiJson("/api/prefs");
    renderPrefs();
  } catch (e) {}
}

async function savePrefs() {
  prefs = await apiJson("/api/prefs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(prefs),
  });
  renderPrefs();
}

function renderPrefs() {
  const sw = document.getElementById("swIgnoreDummy");
  sw.classList.toggle("on", !!prefs.ignore_training_dummy);
  sw.setAttribute("aria-checked", prefs.ignore_training_dummy ? "true" : "false");
  const count = (prefs.ignored_monsters || []).length;
  document.getElementById("ignoredCount").textContent = String(count);

  const list = document.getElementById("ignoredList");
  list.innerHTML = "";
  if (!count) {
    list.innerHTML = '<div style="font-size:13px;color:var(--text-muted);padding:6px 2px;">Nenhum monstro extra ignorado.</div>';
  } else {
    prefs.ignored_monsters.forEach((m) => {
      const div = document.createElement("div");
      div.className = "ignored-item";
      div.innerHTML = `<span>${escHtml(m)}</span><button class="ignored-rm">Remover</button>`;
      div.querySelector("button").onclick = async () => {
        prefs.ignored_monsters = prefs.ignored_monsters.filter(x => x !== m);
        await savePrefs();
      };
      list.appendChild(div);
    });
  }
}

async function loadFights(silent = false) {
  const params = new URLSearchParams();
  if (searchQuery.trim()) params.set("search", searchQuery.trim());
  if (activeFilter === "pinned") params.set("pinned_only", "1");
  if (activeFilter === "PvM" || activeFilter === "PvP") params.set("fight_type", activeFilter);

  const data = await apiJson("/api/fights?" + params.toString());
  const sig = JSON.stringify([data.total_count, data.fights.map(x => [x.id, x.pinned, x.display_title, x.total_damage])]);
  document.getElementById("fightCount").textContent = String(data.total_count || 0);

  if (silent && sig === lastListSignature) return;
  lastListSignature = sig;
  fightsList = data.fights || [];

  const validIds = new Set(fightsList.map(x => x.id));
  for (const id of [...selectedIds]) {
    if (!validIds.has(id)) selectedIds.delete(id);
  }

  renderSidebar();
  renderSidebarFooter();

  if (!fightsList.length) {
    currentFightId = null;
    currentFight = null;
    renderMain();
    return;
  }

  if (!currentFightId || !validIds.has(currentFightId)) {
    await selectFight(fightsList[0].id);
  } else if (!silent) {
    await selectFight(currentFightId);
  }
}

async function selectFight(id) {
  currentFightId = id;
  renderSidebar();
  currentFight = await apiJson(`/api/fight/${id}`);
  if (currentFight && currentFight.combatants && currentFight.combatants.length) {
    const exists = currentFight.combatants.some(c => c.name === selectedCharName);
    if (!exists) selectedCharName = currentFight.combatants[0].name;
  } else {
    selectedCharName = null;
  }
  renderMain();
}

function renderSidebar() {
  const list = document.getElementById("fightList");
  list.innerHTML = "";
  if (!fightsList.length) {
    list.innerHTML = '<div style="padding:20px 12px;text-align:center;color:var(--text-muted);font-size:13px;">Nenhuma luta encontrada.</div>';
    return;
  }
  fightsList.forEach(f => {
    const isChecked = selectedIds.has(f.id);
    const div = document.createElement("div");
    div.className = "fight-item"
      + (f.id === currentFightId ? " active" : "")
      + (selectMode && isChecked ? " checked-row" : "");
    const allies = (f.allies || []).slice(0, 4).join(" · ");
    const checkHtml = selectMode
      ? `<span class="fi-check ${isChecked ? 'checked' : ''}">${isChecked ? '✓' : ''}</span>`
      : "";
    const bossHtml = bossIconHtml(f.boss_kind, "boss-ico-side");
    div.innerHTML = `
      <div class="fi-head">
        <div class="fi-title">${checkHtml}${bossHtml}<span class="fi-id num">#${f.id}</span><span class="fi-title-text">${escHtml(f.display_title)}</span></div>
        ${f.pinned ? '<span class="fi-pin" title="Combate fixado">★</span>' : ''}
      </div>
      <div class="fi-metrics num">
        <span class="fi-type ${f.fight_type === 'PvP' ? 'pvp' : ''}">${escHtml(f.fight_type)}</span>
        <span class="fi-dmg">${fmtCompact(f.total_damage)}</span>
        <span>${f.total_turns}t</span>
        <span>${fmtDur(f.duration_sec)}</span>
      </div>
      <div class="fi-allies">${escHtml(allies)}</div>
    `;
    div.onclick = () => {
      if (selectMode) {
        if (selectedIds.has(f.id)) selectedIds.delete(f.id);
        else selectedIds.add(f.id);
        renderSidebar();
        renderSidebarFooter();
      } else {
        selectFight(f.id);
      }
    };
    list.appendChild(div);
  });
}

function renderSidebarFooter() {
  const sw = document.getElementById("swSelectMode");
  sw.classList.toggle("on", selectMode);
  sw.setAttribute("aria-checked", selectMode ? "true" : "false");

  const footer = document.getElementById("sidebarFooter");
  if (selectMode) {
    footer.classList.add("open");
    const n = selectedIds.size;
    footer.innerHTML = `
      <button class="util-btn" id="btnSelCancel">Cancelar</button>
      <button class="util-btn danger-solid" id="btnSelDelete" ${n === 0 ? "disabled" : ""}>Excluir (${n})</button>
    `;
    document.getElementById("btnSelCancel").onclick = () => {
      selectMode = false;
      selectedIds.clear();
      renderSidebar();
      renderSidebarFooter();
    };
    document.getElementById("btnSelDelete").onclick = () => {
      if (!selectedIds.size) return;
      const n2 = selectedIds.size;
      document.getElementById("deleteConfirmText").textContent =
        n2 === 1
          ? "Deseja excluir permanentemente 1 combate selecionado do histórico local?"
          : `Deseja excluir permanentemente ${n2} combates selecionados do histórico local?`;
      document.getElementById("modalDelete").classList.add("open");
    };
  } else {
    footer.classList.remove("open");
    footer.innerHTML = "";
  }
}

function renderMain() {
  const emptyEl = document.getElementById("emptyState");
  const viewEl = document.getElementById("fightView");
  if (!currentFight) {
    emptyEl.style.display = "flex";
    viewEl.style.display = "none";
    return;
  }
  emptyEl.style.display = "none";
  viewEl.style.display = "flex";
  renderHeaderAndKpis(currentFight);
  renderCombatants(currentFight);
  renderChart(currentFight);
  renderDrilldown(currentFight);
}

function renderHeaderAndKpis(f) {
  const m = f.meta;
  document.getElementById("hdrNum").textContent = `#${f.id}`;
  const titleRow = document.querySelector(".fh-title-row");
  const hdrTitle = document.getElementById("hdrTitle");
  hdrTitle.textContent = f.display_title;
  if (titleRow) {
    const oldBoss = titleRow.querySelector(".boss-ico-head");
    if (oldBoss) oldBoss.remove();
    const info = f.boss_kind ? BOSS_META[f.boss_kind] : null;
    if (info) {
      const img = document.createElement("img");
      img.className = "boss-ico-head";
      img.src = info.url;
      img.alt = info.label;
      img.title = info.label;
      img.onerror = () => { img.style.display = "none"; };
      hdrTitle.insertAdjacentElement("beforebegin", img);
    }
  }
  document.getElementById("hdrMeta").innerHTML = `
    <span class="mode-text ${m.fight_type === 'PvP' ? 'pvp' : ''}">${escHtml(m.fight_type)}</span>
    <span class="sep">·</span>
    <span>Duração ${fmtDur(m.duration_sec)}</span>
    <span class="sep">·</span>
    <span>${m.total_turns} ${m.total_turns === 1 ? 'turno' : 'turnos'}</span>
    <span class="sep">·</span>
    <span>${f.combatants.length} combatentes aliados</span>
  `;
  const pinBtn = document.getElementById("btnPin");
  pinBtn.className = "action-btn" + (f.pinned ? " pinned" : "");
  pinBtn.textContent = f.pinned ? "★ Combate fixado" : "☆ Fixar combate";

  document.getElementById("kpiDmg").textContent = fmtInt(m.total_damage);
  document.getElementById("kpiDmgSub").innerHTML = `<strong>${fmtInt(m.dpt)}</strong> /turno · ${fmtInt(m.dps)} /seg`;

  const sup = (m.total_healing || 0) + (m.total_armor || 0);
  document.getElementById("kpiSup").textContent = fmtInt(sup);
  document.getElementById("kpiSupSub").innerHTML = `Cura <strong>${fmtInt(m.total_healing)}</strong> · Armadura <strong>${fmtInt(m.total_armor)}</strong>`;

  const mh = m.max_hit_global;
  document.getElementById("kpiMax").textContent = mh ? fmtInt(mh.amount) : "0";
  document.getElementById("kpiMaxSub").innerHTML = mh
    ? `<strong>${escHtml(mh.char)}</strong> · ${escHtml(mh.spell)} em ${escHtml(mh.target)}`
    : "Sem impacto registrado";

  document.getElementById("kpiTurns").textContent = `${m.total_turns} ${m.total_turns === 1 ? 'turno' : 'turnos'}`;
  document.getElementById("kpiCritSub").innerHTML = `<strong>${String(m.crit_rate_pct).replace('.', ',')}%</strong> crítico (${m.crit_casts}/${m.total_casts} lançamentos)`;
}

function renderRankLegend() {
  document.getElementById("btnBarOrigin").className = barMode === "origin" ? "active" : "";
  document.getElementById("btnBarElements").className = barMode === "elements" ? "active" : "";
  const leg = document.getElementById("rankLegend");
  if (!leg) return;
  if (barMode === "elements") {
    leg.innerHTML = `
      <span class="rank-legend-row">
        <span class="legend-item"><span class="el-swatch" style="background:var(--el-fogo)"></span>Fogo</span>
        <span class="legend-item"><span class="el-swatch" style="background:var(--el-agua)"></span>Água</span>
        <span class="legend-item"><span class="el-swatch" style="background:var(--el-terra)"></span>Terra</span>
        <span class="legend-item"><span class="el-swatch" style="background:var(--el-ar)"></span>Ar</span>
        <span class="legend-item"><span class="el-swatch" style="background:var(--el-stasis)"></span>Stasis</span>
        <span class="legend-item"><span class="el-swatch" style="background:var(--el-luz)"></span>Luz</span>
      </span>
    `;
  } else {
    leg.innerHTML = `
      <span class="rank-legend-row">
        <span class="legend-item" title="Dano direto de feitiços e armas"><span class="swatch dir"></span>Direto</span>
        <span class="legend-item" title="Dano de invocações e clones com turno próprio"><span class="swatch inv"></span>Invocações</span>
        <span class="legend-item" title="Venenos, glifos, armadilhas, bombas, torres, Gãodra e sublimações"><span class="swatch ind"></span>Indireto</span>
      </span>
    `;
  }
}

function renderCombatants(f) {
  renderRankLegend();
  const body = document.getElementById("combatantsBody");
  body.innerHTML = "";
  const list = f.combatants || [];
  const maxDmg = Math.max(1, ...list.map(c => c.damage_total || 0));

  list.forEach((c, idx) => {
    const rank = idx + 1;
    const isSel = c.name === selectedCharName;
    const row = document.createElement("div");
    row.className = `char-row ${rank === 1 ? 'rank-1' : ''} ${isSel ? 'selected' : ''}`;

    const avHtml = c.breed_id
      ? `<img class="avatar-img" src="/assets/avatar/${encodeURIComponent(c.breed_id)}" alt="${escHtml(c.class_name)}" onerror="this.style.display='none'" />`
      : `<div class="avatar-fallback">${escHtml((c.name || "?").slice(0, 2).toUpperCase())}</div>`;

    const elemBadges = c.element_badges || [];
    const badges = elemBadges.map((b, bIdx) => {
      const col = ELEM_COLORS[b.element] || "var(--el-neutro)";
      const tip = `${b.element}: ${fmtInt(b.damage)} de dano (${b.pct}% do dano do personagem)`;
      const cls = bIdx === 0 ? "el-clean dom num" : "el-clean num";
      return `<span class="${cls}" style="--el-color:${col}" title="${escHtml(tip)}"><span class="el-dot"></span>${escHtml(b.element)} ${b.pct}%</span>`;
    }).join("");

    const dTotal = c.damage_total || 0;
    const og = c.origins || {};
    let barHtml = "";
    let barTip = "";
    if (barMode === "elements" && dTotal > 0 && elemBadges.length > 0) {
      const totalW = (dTotal / maxDmg) * 100;
      barHtml = elemBadges.map(b => {
        const col = ELEM_COLORS[b.element] || "var(--el-neutro)";
        const segW = totalW * (b.pct / 100);
        return segW > 0 ? `<div class="bar-seg el-seg" style="width:${segW.toFixed(2)}%;--el-color:${col}"></div>` : "";
      }).join("");
      barTip = elemBadges.map(b => `${b.element}: ${b.pct}% (${fmtInt(b.damage)})`).join(" · ");
    } else {
      const dirW = dTotal > 0 ? ((og.direto || 0) / maxDmg) * 100 : 0;
      const invW = dTotal > 0 ? ((og.invocacoes || 0) / maxDmg) * 100 : 0;
      const indW = dTotal > 0 ? ((og.indireto || 0) / maxDmg) * 100 : 0;
      barHtml = `
        ${dirW > 0 ? `<div class="bar-seg dir" style="width:${dirW.toFixed(2)}%"></div>` : ''}
        ${invW > 0 ? `<div class="bar-seg inv" style="width:${invW.toFixed(2)}%"></div>` : ''}
        ${indW > 0 ? `<div class="bar-seg ind" style="width:${indW.toFixed(2)}%"></div>` : ''}
      `;
      barTip = `Direto: ${fmtInt(og.direto || 0)} · Invocações: ${fmtInt(og.invocacoes || 0)} · Indireto: ${fmtInt(og.indireto || 0)}`;
    }

    const ccPct = Math.round(c.crit_rate_pct || 0);
    const statParts = [
      `<span title="Dano médio por turno (DPT): ${fmtInt(c.dpt)} por turno"><strong>${fmtCompact(c.dpt)}</strong>/turno</span>`,
      `<span title="Taxa de golpe crítico: ${c.casts_crit} críticos em ${c.casts_total} lançamentos">CC <strong>${ccPct}%</strong> (${c.casts_crit}/${c.casts_total})</span>`
    ];
    if (c.max_hit && c.max_hit.amount > 0) {
      statParts.push(`<span title="Maior impacto individual: ${fmtInt(c.max_hit.amount)} com ${escHtml(c.max_hit.spell)}">Máx <strong>${fmtInt(c.max_hit.amount)}</strong></span>`);
    }
    if (c.armor_total > 0) {
      statParts.push(`<span class="stat-arm" title="Total de armadura concedida: ${fmtInt(c.armor_total)}">+${fmtCompact(c.armor_total)} arm.</span>`);
    }
    if (c.healing_total > 0) {
      statParts.push(`<span class="stat-heal" title="Total de cura realizada: ${fmtInt(c.healing_total)}">+${fmtCompact(c.healing_total)} cura</span>`);
    }
    if (c.received_total > 0) {
      statParts.push(`<span class="stat-rec" title="Total de dano sofrido pelo personagem nesta luta: ${fmtInt(c.received_total)}">-${fmtCompact(c.received_total)} sofrido</span>`);
    }

    row.innerHTML = `
      <div class="avatar-wrap">
        ${avHtml}
        <span class="rank-tag num">#${rank}</span>
      </div>
      <div class="char-mid">
        <div class="char-top-line">
          <span class="char-name">${escHtml(c.name)}</span>
          <span class="char-class">${escHtml(c.class_name || '')}</span>
          <span class="elem-list">${badges}</span>
        </div>
        <div class="bar-track" title="${escHtml(barTip)}">${barHtml}</div>
        <div class="char-stats num">${statParts.join("")}</div>
      </div>
      <div class="char-right num" title="Dano total causado na luta inteira: ${fmtInt(dTotal)} (${String(c.damage_share_pct).replace('.', ',')}% da equipe)">
        <div class="char-dmg">${fmtInt(dTotal)}</div>
        <div class="char-share">${String(c.damage_share_pct).replace('.', ',')}% do total</div>
      </div>
    `;
    row.onclick = () => {
      selectedCharName = c.name;
      renderCombatants(f);
      renderChart(f);
      renderDrilldown(f);
    };
    body.appendChild(row);
  });
}

function smoothCurvePath(pts) {
  if (!pts.length) return "";
  if (pts.length === 1) return `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
  let d = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[Math.min(pts.length - 1, i + 2)];
    const cp1x = p1.x + (p2.x - p0.x) / 6;
    const cp1y = p1.y + (p2.y - p0.y) / 6;
    const cp2x = p2.x - (p3.x - p1.x) / 6;
    const cp2y = p2.y - (p3.y - p1.y) / 6;
    d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
  }
  return d;
}

function renderChart(f) {
  document.getElementById("btnBurst").className = chartMode === "burst" ? "active" : "";
  document.getElementById("btnCumul").className = chartMode === "cumul" ? "active" : "";
  const series = f.turn_series || [];
  const wrap = document.getElementById("chartWrap");
  const navEl = document.getElementById("chartNav");
  if (f.id !== chartWindowFightId) {
    chartWindowFightId = f.id;
    chartWindowEnd = null;
  }
  if (!series.length) {
    if (navEl) navEl.classList.remove("visible");
    wrap.innerHTML = '<div style="color:var(--text-muted)">Sem dados de turno</div>';
    return;
  }

  const selChar = f.combatants.find(c => c.name === selectedCharName) || f.combatants[0];
  const selTurns = (selChar && selChar.turns) ? selChar.turns : {};
  const isBurst = chartMode === "burst";

  let runChar = 0, runArmor = 0, runHeal = 0;
  const allPoints = series.map(t => {
    const charTurn = selChar ? ((t.by_char && t.by_char[selChar.name]) || 0) : 0;
    const tDetail = selTurns[String(t.turn)] || {};
    const armorTurn = selChar ? (Number(tDetail.armor) || 0) : 0;
    const healTurn = selChar ? (Number(tDetail.healing) || 0) : 0;
    runChar += charTurn;
    runArmor += armorTurn;
    runHeal += healTurn;
    return {
      turn: t.turn,
      teamVal: isBurst ? t.total_damage : t.cumulative_damage,
      charVal: isBurst ? charTurn : runChar,
      armorVal: isBurst ? armorTurn : runArmor,
      healVal: isBurst ? healTurn : runHeal,
    };
  });

  const totalTurns = allPoints.length;
  let startIdx = 0;
  let endIdx = totalTurns;
  if (totalTurns > CHART_MAX_TURNS) {
    endIdx = (chartWindowEnd === null)
      ? totalTurns
      : Math.max(CHART_MAX_TURNS, Math.min(totalTurns, chartWindowEnd));
    startIdx = endIdx - CHART_MAX_TURNS;
  } else {
    chartWindowEnd = null;
  }

  const pointsData = allPoints.slice(startIdx, endIdx);

  if (navEl) {
    if (totalTurns > CHART_MAX_TURNS) {
      navEl.classList.add("visible");
      const firstT = pointsData[0].turn;
      const lastT = pointsData[pointsData.length - 1].turn;
      document.getElementById("chartNavRange").textContent = `T${firstT}–T${lastT}`;
      const atStart = startIdx <= 0;
      const atEnd = endIdx >= totalTurns;
      const btnPrevPage = document.getElementById("btnTurnPrevPage");
      const btnPrev = document.getElementById("btnTurnPrev");
      const btnNext = document.getElementById("btnTurnNext");
      const btnNextPage = document.getElementById("btnTurnNextPage");
      btnPrevPage.disabled = atStart;
      btnPrev.disabled = atStart;
      btnNext.disabled = atEnd;
      btnNextPage.disabled = atEnd;
      btnPrevPage.onclick = () => {
        chartWindowEnd = Math.max(CHART_MAX_TURNS, endIdx - CHART_MAX_TURNS);
        renderChart(f);
      };
      btnPrev.onclick = () => {
        chartWindowEnd = Math.max(CHART_MAX_TURNS, endIdx - 1);
        renderChart(f);
      };
      btnNext.onclick = () => {
        const nextEnd = Math.min(totalTurns, endIdx + 1);
        chartWindowEnd = nextEnd >= totalTurns ? null : nextEnd;
        renderChart(f);
      };
      btnNextPage.onclick = () => {
        const nextEnd = Math.min(totalTurns, endIdx + CHART_MAX_TURNS);
        chartWindowEnd = nextEnd >= totalTurns ? null : nextEnd;
        renderChart(f);
      };
    } else {
      navEl.classList.remove("visible");
    }
  }

  const vis = getChartVisible(selChar ? selChar.name : null);

  const chartSubEl = document.getElementById("chartSub");
  chartSubEl.innerHTML = `
    <span class="chart-legend-inline">
      <span class="cl-item${vis.team ? '' : ' off'}" data-series="team" title="Dano total da equipe (clique para mostrar/ocultar)"><span class="cl-dot team"></span>Equipe</span>
      ${selChar ? `<span class="cl-item${vis.char ? '' : ' off'}" data-series="char" title="Dano causado por ${escHtml(selChar.name)} (clique para mostrar/ocultar)"><span class="cl-dot char"></span>Dano</span>` : ''}
      ${selChar ? `<span class="cl-item${vis.armor ? '' : ' off'}" data-series="armor" title="Armadura gerada por ${escHtml(selChar.name)} (clique para mostrar/ocultar)"><span class="cl-dot armor"></span>Armadura</span>` : ''}
      ${selChar ? `<span class="cl-item${vis.heal ? '' : ' off'}" data-series="heal" title="Vida / Cura realizada por ${escHtml(selChar.name)} (clique para mostrar/ocultar)"><span class="cl-dot heal"></span>Vida</span>` : ''}
    </span>
  `;
  chartSubEl.querySelectorAll(".cl-item[data-series]").forEach(el => {
    el.onclick = () => {
      const k = el.dataset.series;
      if (k in vis) {
        vis[k] = !vis[k];
        saveChartVisible();
        renderChart(f);
      }
    };
  });

  // Determina qual métrica visível possui o maior valor (ela exibe os números por turno)
  const metricCandidates = [];
  if (vis.team) {
    metricCandidates.push({ key: "team", max: Math.max(0, ...pointsData.map(p => p.teamVal)) });
  }
  if (selChar && vis.char) {
    metricCandidates.push({ key: "char", max: Math.max(0, ...pointsData.map(p => p.charVal)) });
  }
  if (selChar && vis.armor) {
    metricCandidates.push({ key: "armor", max: Math.max(0, ...pointsData.map(p => p.armorVal)) });
  }
  if (selChar && vis.heal) {
    metricCandidates.push({ key: "heal", max: Math.max(0, ...pointsData.map(p => p.healVal)) });
  }
  let primaryKey = null;
  if (metricCandidates.length > 0) {
    primaryKey = metricCandidates.reduce((best, cur) => (cur.max > best.max ? cur : best), metricCandidates[0]).key;
  }

  let peakIdx = 0;
  if (primaryKey) {
    const valKey = primaryKey === "team" ? "teamVal" : primaryKey === "char" ? "charVal" : primaryKey === "armor" ? "armorVal" : "healVal";
    pointsData.forEach((p, idx) => {
      if (p[valKey] > pointsData[peakIdx][valKey]) peakIdx = idx;
    });
  }

  const W = 520, H = 198;
  const padL = 44, padR = 16, padT = 22, padB = 26;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const baseY = padT + plotH;

  const visibleVals = [1];
  pointsData.forEach(p => {
    if (vis.team) visibleVals.push(p.teamVal);
    if (selChar && vis.char) visibleVals.push(p.charVal);
    if (selChar && vis.armor) visibleVals.push(p.armorVal);
    if (selChar && vis.heal) visibleVals.push(p.healVal);
  });
  const maxVal = Math.max(...visibleVals) * 1.18;

  let gridHtml = "";
  for (let i = 0; i <= 3; i++) {
    const y = padT + (plotH * i) / 3;
    const v = maxVal * (1 - i / 3);
    gridHtml += `
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}"
            stroke="rgba(255,255,255,0.055)" stroke-width="1" />
      <text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end"
            fill="#64748B" font-size="10.5" font-family="Inter, Segoe UI">${fmtCompact(v)}</text>
    `;
  }

  const insetX = 16;
  const usableW = Math.max(1, plotW - insetX * 2);
  const xFor = (i) =>
    pointsData.length === 1
      ? padL + plotW / 2
      : padL + insetX + (usableW * i) / (pointsData.length - 1);

  const teamPts = pointsData.map((p, i) => ({
    x: xFor(i),
    y: Math.min(baseY, padT + plotH - (p.teamVal / maxVal) * plotH),
    val: p.teamVal,
    turn: p.turn,
  }));
  const charPts = pointsData.map((p, i) => ({
    x: xFor(i),
    y: Math.min(baseY, padT + plotH - (p.charVal / maxVal) * plotH),
    val: p.charVal,
    turn: p.turn,
  }));
  const armorPts = pointsData.map((p, i) => ({
    x: xFor(i),
    y: Math.min(baseY, padT + plotH - (p.armorVal / maxVal) * plotH),
    val: p.armorVal,
    turn: p.turn,
  }));
  const healPts = pointsData.map((p, i) => ({
    x: xFor(i),
    y: Math.min(baseY, padT + plotH - (p.healVal / maxVal) * plotH),
    val: p.healVal,
    turn: p.turn,
  }));

  let bodyHtml = "";

  if (isBurst && primaryKey && teamPts[peakIdx] && teamPts.length > 1) {
    const px = teamPts[peakIdx].x;
    bodyHtml += `
      <line x1="${px.toFixed(1)}" y1="${padT - 4}" x2="${px.toFixed(1)}" y2="${baseY}"
            stroke="rgba(255, 224, 102, 0.28)" stroke-width="1.2" stroke-dasharray="3 3" />
    `;
  }

  if (vis.team) {
    if (teamPts.length >= 2) {
      const tLine = smoothCurvePath(teamPts);
      const tArea = `${tLine} L ${teamPts[teamPts.length - 1].x.toFixed(1)} ${baseY} L ${teamPts[0].x.toFixed(1)} ${baseY} Z`;
      bodyHtml += `<path d="${tArea}" fill="url(#teamAreaGrad)" />`;
      bodyHtml += `<path d="${tLine}" fill="none" stroke="#8FA4C2" stroke-width="2" stroke-linecap="round" />`;
    } else if (teamPts.length === 1) {
      const tp0 = teamPts[0];
      bodyHtml += `<line x1="${tp0.x.toFixed(1)}" y1="${tp0.y.toFixed(1)}" x2="${tp0.x.toFixed(1)}" y2="${baseY}" stroke="rgba(143,164,194,0.45)" stroke-width="3" stroke-linecap="round" />`;
    }
  }

  if (selChar && vis.heal && healPts.length >= 2) {
    const hLine = smoothCurvePath(healPts);
    const hArea = `${hLine} L ${healPts[healPts.length - 1].x.toFixed(1)} ${baseY} L ${healPts[0].x.toFixed(1)} ${baseY} Z`;
    bodyHtml += `<path d="${hArea}" fill="url(#healAreaGrad)" />`;
    bodyHtml += `<path d="${hLine}" fill="none" stroke="#38BDF8" stroke-width="2" stroke-linecap="round" />`;
  }

  if (selChar && vis.armor && armorPts.length >= 2) {
    const aLine = smoothCurvePath(armorPts);
    const aArea = `${aLine} L ${armorPts[armorPts.length - 1].x.toFixed(1)} ${baseY} L ${armorPts[0].x.toFixed(1)} ${baseY} Z`;
    bodyHtml += `<path d="${aArea}" fill="url(#armorAreaGrad)" />`;
    bodyHtml += `<path d="${aLine}" fill="none" stroke="#34D399" stroke-width="2" stroke-linecap="round" />`;
  }

  if (selChar && vis.char && charPts.length >= 2) {
    const cLine = smoothCurvePath(charPts);
    const cArea = `${cLine} L ${charPts[charPts.length - 1].x.toFixed(1)} ${baseY} L ${charPts[0].x.toFixed(1)} ${baseY} Z`;
    bodyHtml += `<path d="${cArea}" fill="url(#goldAreaGrad)" />`;
    bodyHtml += `<path d="${cLine}" fill="none" stroke="#FFE066" stroke-width="2.5" stroke-linecap="round" filter="url(#goldGlow)" />`;
  }

  const primaryColorMap = {
    team: "#CBD5E1",
    char: "#FFE066",
    armor: "#34D399",
    heal: "#38BDF8",
  };
  const primaryPtsMap = {
    team: teamPts,
    char: charPts,
    armor: armorPts,
    heal: healPts,
  };

  teamPts.forEach((tp, i) => {
    const cp = charPts[i];
    const ap = armorPts[i];
    const hp = healPts[i];
    const isPeak = isBurst && primaryKey && i === peakIdx && teamPts.length > 1;
    const tipParts = [`Turno ${tp.turn}: Equipe ${fmtInt(tp.val)}`];
    if (selChar) {
      tipParts.push(`${selChar.name}: ${fmtInt(cp.val)}`);
      tipParts.push(`Armadura: ${fmtInt(ap.val)}`);
      tipParts.push(`Vida: ${fmtInt(hp.val)}`);
    }
    const tip = tipParts.join(" · ");

    bodyHtml += `
      <text x="${tp.x.toFixed(1)}" y="${H - 7}" text-anchor="middle"
            fill="${isPeak ? '#FFE066' : '#94A3B8'}" font-size="11" font-weight="${isPeak ? '700' : '600'}"
            font-family="Inter, Segoe UI">T${tp.turn}${isPeak ? ' ★' : ''}</text>
    `;

    if (vis.team) {
      const peakDot = isPeak && primaryKey === "team";
      bodyHtml += `
        ${peakDot ? `<circle cx="${tp.x.toFixed(1)}" cy="${tp.y.toFixed(1)}" r="8" fill="rgba(255,224,102,0.14)" />` : ''}
        <circle cx="${tp.x.toFixed(1)}" cy="${tp.y.toFixed(1)}" r="${peakDot ? 4.4 : 3.6}"
                fill="#0D1420" stroke="${peakDot ? '#F8FAFC' : '#94A3B8'}" stroke-width="2">
          <title>${escHtml(tip)}</title>
        </circle>
      `;
    }

    if (selChar && vis.heal) {
      const peakDot = isPeak && primaryKey === "heal";
      bodyHtml += `
        ${peakDot ? `<circle cx="${hp.x.toFixed(1)}" cy="${hp.y.toFixed(1)}" r="8" fill="rgba(56,189,248,0.18)" />` : ''}
        <circle cx="${hp.x.toFixed(1)}" cy="${hp.y.toFixed(1)}" r="${peakDot ? 4.4 : 3.4}"
                fill="#0D1420" stroke="#38BDF8" stroke-width="2">
          <title>${escHtml(tip)}</title>
        </circle>
      `;
    }

    if (selChar && vis.armor) {
      const peakDot = isPeak && primaryKey === "armor";
      bodyHtml += `
        ${peakDot ? `<circle cx="${ap.x.toFixed(1)}" cy="${ap.y.toFixed(1)}" r="8" fill="rgba(52,211,153,0.18)" />` : ''}
        <circle cx="${ap.x.toFixed(1)}" cy="${ap.y.toFixed(1)}" r="${peakDot ? 4.4 : 3.4}"
                fill="#0D1420" stroke="#34D399" stroke-width="2">
          <title>${escHtml(tip)}</title>
        </circle>
      `;
    }

    if (selChar && vis.char) {
      const peakDot = isPeak && primaryKey === "char";
      bodyHtml += `
        ${peakDot ? `<circle cx="${cp.x.toFixed(1)}" cy="${cp.y.toFixed(1)}" r="8" fill="rgba(255,224,102,0.18)" />` : ''}
        <circle cx="${cp.x.toFixed(1)}" cy="${cp.y.toFixed(1)}" r="${peakDot ? 4.8 : 4.1}"
                fill="#0D1420" stroke="#FFE066" stroke-width="2.2">
          <title>${escHtml(tip)}</title>
        </circle>
      `;
    }

    // Rótulo principal POR TURNO: sempre exibe a métrica visível de maior valor naquele turno
    const turnVisible = [];
    if (vis.team) turnVisible.push({ key: "team", pt: tp });
    if (selChar && vis.char) turnVisible.push({ key: "char", pt: cp });
    if (selChar && vis.armor) turnVisible.push({ key: "armor", pt: ap });
    if (selChar && vis.heal) turnVisible.push({ key: "heal", pt: hp });

    let turnLeaderKey = null;
    if (turnVisible.length > 0) {
      const bestTurn = turnVisible.reduce((best, cur) => (cur.pt.val > best.pt.val ? cur : best), turnVisible[0]);
      turnLeaderKey = bestTurn.key;
      const pp = bestTurn.pt;
      const lblY = Math.max(padT + 4, pp.y - 10);
      const lblColor = (isPeak && turnLeaderKey === "team") ? "#F8FAFC" : primaryColorMap[turnLeaderKey];
      bodyHtml += `
        <text x="${pp.x.toFixed(1)}" y="${lblY.toFixed(1)}" text-anchor="middle"
              fill="${lblColor}" font-size="11" font-weight="700"
              style="paint-order:stroke;stroke:#0D1420;stroke-width:3.8px;stroke-linejoin:round;"
              font-family="Inter, Segoe UI">${fmtCompact(pp.val)}</text>
      `;
    }

    // Quando Equipe é a maior do turno e Personagem também está visível com folga vertical, mostra ambos
    if (turnLeaderKey === "team" && selChar && vis.char && (cp.y - tp.y) >= 20) {
      const charLblY = Math.min(baseY - 4, cp.y + 16);
      bodyHtml += `
        <text x="${cp.x.toFixed(1)}" y="${charLblY.toFixed(1)}" text-anchor="middle"
              fill="#FFE066" font-size="10.5" font-weight="700"
              style="paint-order:stroke;stroke:#0D1420;stroke-width:3.8px;stroke-linejoin:round;"
              font-family="Inter, Segoe UI">${fmtCompact(cp.val)}</text>
      `;
    }
  });

  wrap.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">
      <defs>
        <linearGradient id="teamAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="rgba(148, 163, 184, 0.24)" />
          <stop offset="100%" stop-color="rgba(148, 163, 184, 0.01)" />
        </linearGradient>
        <linearGradient id="goldAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="rgba(255, 224, 102, 0.26)" />
          <stop offset="100%" stop-color="rgba(255, 224, 102, 0.02)" />
        </linearGradient>
        <linearGradient id="armorAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="rgba(52, 211, 153, 0.18)" />
          <stop offset="100%" stop-color="rgba(52, 211, 153, 0.01)" />
        </linearGradient>
        <linearGradient id="healAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="rgba(56, 189, 248, 0.18)" />
          <stop offset="100%" stop-color="rgba(56, 189, 248, 0.01)" />
        </linearGradient>
        <filter id="goldGlow" x="-10%" y="-20%" width="120%" height="140%">
          <feDropShadow dx="0" dy="0" stdDeviation="2.2" flood-color="#FFE066" flood-opacity="0.38" />
        </filter>
      </defs>
      ${gridHtml}
      ${bodyHtml}
    </svg>
  `;
}

function renderDrilldown(f) {
  document.getElementById("btnTabSkills").className = drillTab === "skills" ? "active" : "";
  document.getElementById("btnTabTargets").className = drillTab === "targets" ? "active" : "";

  const c = f.combatants.find(x => x.name === selectedCharName) || f.combatants[0];
  const body = document.getElementById("drillBody");
  body.innerHTML = "";
  if (!c) return;

  document.getElementById("drillTitle").textContent = `${c.name}${c.class_name ? ' · ' + c.class_name : ''}`;
  const og = c.origins || {};
  document.getElementById("drillSub").textContent =
    `Direto ${fmtCompact(og.direto)} · Invocações ${fmtCompact(og.invocacoes)} · Indireto ${fmtCompact(og.indireto)}`;

  if (drillTab === "skills") {
    const skills = c.skills_summary || [];
    if (!skills.length) {
      body.innerHTML = '<div style="color:var(--text-muted);font-size:13px;padding:10px 2px;">Nenhum feitiço de dano registrado.</div>';
      return;
    }
    const maxSk = Math.max(1, ...skills.map(s => s.damage || 0));
    const totalC = Math.max(1, c.damage_total || 1);
    skills.forEach(sk => {
      const pct = ((sk.damage / totalC) * 100).toFixed(1).replace(".", ",");
      const barW = ((sk.damage / maxSk) * 100).toFixed(1);
      const critTxt = sk.casts > 0 ? ` · CC ${Math.round(sk.crit_rate_pct)}%` : "";
      const icoUrl = `/assets/skill?breed=${encodeURIComponent(c.breed_id || '')}&name=${encodeURIComponent(sk.name)}`;
      const row = document.createElement("div");
      row.className = "skill-row";
      row.innerHTML = `
        <img class="skill-ico" src="${icoUrl}" alt="${escHtml(sk.name)}" onerror="this.outerHTML='<div class=\\'skill-ico-fallback\\'>${escHtml(sk.name.slice(0,2).toUpperCase())}</div>'" />
        <div class="skill-main">
          <div class="skill-name-row">
            <span class="skill-name">${escHtml(sk.name)}</span>
            <span class="skill-sub num">x${sk.hits}${critTxt}</span>
          </div>
          <div class="skill-bar-bg"><div class="skill-bar-fill" style="width:${barW}%"></div></div>
        </div>
        <div class="skill-val num">
          <div class="skill-dmg">${fmtInt(sk.damage)}</div>
          <div class="skill-pct">${pct}%</div>
        </div>
      `;
      body.appendChild(row);
    });
  } else {
    const tgtTotals = {};
    Object.values(c.turns || {}).forEach(td => {
      Object.entries(td.targets || {}).forEach(([tg, val]) => {
        tgtTotals[tg] = (tgtTotals[tg] || 0) + val;
      });
    });
    const list = Object.entries(tgtTotals).sort((a, b) => b[1] - a[1]);
    if (!list.length) {
      body.innerHTML = '<div style="color:var(--text-muted);font-size:13px;padding:10px 2px;">Nenhum alvo registrado.</div>';
      return;
    }
    const maxTg = Math.max(1, ...list.map(x => x[1]));
    const totalC = Math.max(1, c.damage_total || 1);
    list.forEach(([tg, dmg]) => {
      const pct = ((dmg / totalC) * 100).toFixed(1).replace(".", ",");
      const barW = ((dmg / maxTg) * 100).toFixed(1);
      const row = document.createElement("div");
      row.className = "skill-row";
      row.innerHTML = `
        <div class="skill-ico-fallback">${escHtml(tg.slice(0, 2).toUpperCase())}</div>
        <div class="skill-main">
          <div class="skill-name-row"><span class="skill-name">${escHtml(tg)}</span></div>
          <div class="skill-bar-bg"><div class="skill-bar-fill" style="width:${barW}%"></div></div>
        </div>
        <div class="skill-val num">
          <div class="skill-dmg">${fmtInt(dmg)}</div>
          <div class="skill-pct">${pct}%</div>
        </div>
      `;
      body.appendChild(row);
    });
  }
}

// Eventos
document.getElementById("searchInput").addEventListener("input", (e) => {
  searchQuery = e.target.value;
  clearTimeout(window._searchTimer);
  window._searchTimer = setTimeout(() => loadFights(), 160);
});

document.querySelectorAll("#filterSeg button").forEach(btn => {
  btn.onclick = () => {
    document.querySelectorAll("#filterSeg button").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    activeFilter = btn.dataset.filter;
    loadFights();
  };
});

document.getElementById("swIgnoreDummy").onclick = async () => {
  prefs.ignore_training_dummy = !prefs.ignore_training_dummy;
  await savePrefs();
  showToast(prefs.ignore_training_dummy ? "Rolha de Poço ignorada em novas lutas" : "Rolha de Poço liberada para registro");
};

document.getElementById("swSelectMode").onclick = () => {
  selectMode = !selectMode;
  if (!selectMode) selectedIds.clear();
  renderSidebar();
  renderSidebarFooter();
};

document.getElementById("btnIgnoredMonsters").onclick = () => {
  renderPrefs();
  document.getElementById("modalIgnored").classList.add("open");
  document.getElementById("ignoredInput").focus();
};
document.getElementById("ignoredClose").onclick = () => document.getElementById("modalIgnored").classList.remove("open");
document.getElementById("ignoredAddBtn").onclick = async () => {
  const inp = document.getElementById("ignoredInput");
  const val = inp.value.trim();
  if (!val) return;
  if (!prefs.ignored_monsters.some(x => x.toLowerCase() === val.toLowerCase())) {
    prefs.ignored_monsters.push(val);
    await savePrefs();
    showToast(`"${val}" adicionado aos ignorados`);
  }
  inp.value = "";
};

document.getElementById("btnPin").onclick = async () => {
  if (!currentFight) return;
  const nextPin = !currentFight.pinned;
  await apiJson(`/api/fight/${currentFight.id}/pin`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pinned: nextPin }),
  });
  showToast(nextPin ? "Combate fixado" : "Combate desafixado");
  lastListSignature = "";
  await loadFights();
};

document.getElementById("btnRename").onclick = () => {
  if (!currentFight) return;
  const inp = document.getElementById("renameInput");
  inp.value = currentFight.custom_title || "";
  document.getElementById("modalRename").classList.add("open");
  inp.focus();
};
document.getElementById("renameCancel").onclick = () => document.getElementById("modalRename").classList.remove("open");
document.getElementById("renameSave").onclick = async () => {
  if (!currentFight) return;
  const title = document.getElementById("renameInput").value.trim();
  await apiJson(`/api/fight/${currentFight.id}/rename`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  document.getElementById("modalRename").classList.remove("open");
  showToast("Título atualizado");
  lastListSignature = "";
  await loadFights();
};

document.getElementById("deleteCancel").onclick = () => document.getElementById("modalDelete").classList.remove("open");
document.getElementById("deleteConfirm").onclick = async () => {
  const ids = [...selectedIds];
  if (!ids.length) return;
  const res = await apiJson("/api/fights/delete", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids }),
  });
  document.getElementById("modalDelete").classList.remove("open");
  selectMode = false;
  selectedIds.clear();
  showToast(`${res.deleted || 0} combate(s) excluído(s)`);
  lastListSignature = "";
  await loadFights();
};

document.getElementById("btnBarOrigin").onclick = () => { barMode = "origin"; if (currentFight) renderCombatants(currentFight); else renderRankLegend(); };
document.getElementById("btnBarElements").onclick = () => { barMode = "elements"; if (currentFight) renderCombatants(currentFight); else renderRankLegend(); };
document.getElementById("btnBurst").onclick = () => { chartMode = "burst"; if (currentFight) renderChart(currentFight); };
document.getElementById("btnCumul").onclick = () => { chartMode = "cumul"; if (currentFight) renderChart(currentFight); };
document.getElementById("btnTabSkills").onclick = () => { drillTab = "skills"; if (currentFight) renderDrilldown(currentFight); };
document.getElementById("btnTabTargets").onclick = () => { drillTab = "targets"; if (currentFight) renderDrilldown(currentFight); };

// Menu suspenso de Colaboradores
(() => {
  const wrap = document.getElementById("collabWrap");
  const btn = document.getElementById("btnCollab");
  if (!wrap || !btn) return;
  const setOpen = (flag) => {
    wrap.classList.toggle("open", flag);
    btn.setAttribute("aria-expanded", flag ? "true" : "false");
  };
  btn.addEventListener("click", (ev) => {
    ev.stopPropagation();
    setOpen(!wrap.classList.contains("open"));
  });
  document.addEventListener("click", (ev) => {
    if (!wrap.contains(ev.target)) setOpen(false);
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") setOpen(false);
  });
})();

// Heartbeat leve: encerra a janela imediatamente se o Wakfu Damage Meter for fechado
setInterval(async () => {
  try {
    const r = await fetch("/api/heartbeat", { method: "POST" });
    if (!r.ok) { window.close(); return; }
    const d = await r.json();
    if (d && d.shutdown) window.close();
  } catch (e) {
    window.close();
  }
}, 1200);
window.addEventListener("beforeunload", () => {
  try { navigator.sendBeacon("/api/closing"); } catch (e) {}
});

// Sincronização em tempo real com novas lutas salvas no SQLite
setInterval(() => loadFights(true).catch(() => {}), 3000);

renderSidebarFooter();
loadPrefs();
loadFights();
</script>
</body>
</html>
"""


class DashboardServer:
    """Servidor HTTP local (`127.0.0.1:0`) que expõe os dados do SQLite para o Dashboard."""

    def __init__(self, base_dir: str, db_path: str, config_path: str):
        self.base_dir = os.path.abspath(base_dir)
        self.db_path = os.path.abspath(db_path)
        self.config_path = os.path.abspath(config_path) if config_path else ""
        self.store = hc.CombatHistoryStore(self.db_path)
        self.icon_mgr = mm.SkillIconManager(self.base_dir)
        self.last_heartbeat = time.monotonic()
        self.closing_event = threading.Event()
        self.shutdown_event = threading.Event()
        self.httpd = None
        self.port = 0

    def _make_handler(self):
        srv = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def _send_bytes(self, body: bytes, content_type: str, status: int = 200, extra_headers=None):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _send_json(self, obj, status: int = 200):
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self._send_bytes(raw, "application/json; charset=utf-8", status=status)

            def _read_json(self):
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 25 * 1024 * 1024:
                    return {}
                raw = self.rfile.read(length)
                return json.loads(raw.decode("utf-8"))

            def do_GET(self):
                srv.last_heartbeat = time.monotonic()
                parsed = urllib.parse.urlparse(self.path)
                path = parsed.path
                qs = urllib.parse.parse_qs(parsed.query)

                if path == "/" or path == "/index.html":
                    self._send_bytes(DASHBOARD_HTML.encode("utf-8"), "text/html; charset=utf-8")
                    return

                if path == "/api/fights":
                    search = (qs.get("search") or [""])[0]
                    fight_type = (qs.get("fight_type") or [None])[0]
                    pinned_only = (qs.get("pinned_only") or ["0"])[0] == "1"
                    fights = srv.store.list_fights(
                        search=search,
                        fight_type=fight_type,
                        pinned_only=pinned_only,
                        limit=200,
                    )
                    self._send_json({"fights": fights, "total_count": srv.store.count_fights()})
                    return

                if path.startswith("/api/fight/"):
                    try:
                        cid = int(path.rsplit("/", 1)[-1])
                    except ValueError:
                        self._send_json({"error": "invalid_id"}, status=400)
                        return
                    rec = srv.store.get_fight(cid)
                    if rec is None:
                        self._send_json({"error": "not_found"}, status=404)
                        return
                    self._send_json(rec)
                    return

                if path == "/api/prefs":
                    self._send_json(hc.load_dashboard_prefs(srv.config_path))
                    return

                if path == "/api/export":
                    payload = srv.store.export_json_payload()
                    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
                    ts = time.strftime("%Y%m%d_%H%M%S")
                    self._send_bytes(
                        raw,
                        "application/json; charset=utf-8",
                        extra_headers={"Content-Disposition": f'attachment; filename="wakfu_combates_{ts}.json"'},
                    )
                    return

                if path == "/assets/favicon":
                    ico_path = os.path.join(srv.base_dir, "icone.ico")
                    if os.path.isfile(ico_path):
                        with open(ico_path, "rb") as f:
                            self._send_bytes(f.read(), "image/x-icon")
                        return
                    self._send_bytes(b"", "image/x-icon", status=404)
                    return

                if path.startswith("/assets/avatar/"):
                    bid = urllib.parse.unquote(path.rsplit("/", 1)[-1]).strip()
                    fname = BREED_TO_AVATAR.get(bid)
                    if fname:
                        av_path = os.path.join(srv.base_dir, "avatares", fname)
                        if os.path.isfile(av_path):
                            with open(av_path, "rb") as f:
                                self._send_bytes(f.read(), "image/png")
                            return
                    self._send_bytes(b"", "image/png", status=404)
                    return

                if path.startswith("/assets/boss/"):
                    kind = urllib.parse.unquote(path.rsplit("/", 1)[-1]).strip().lower()
                    fname = {
                        "dungeon": "ui_boss_dungeon.png",
                        "ultimate": "ui_boss_ultimate.png",
                        "archmonster": "ui_boss_archmonster.png",
                    }.get(kind)
                    if fname:
                        boss_path = os.path.join(srv.base_dir, "icones_magias", fname)
                        if os.path.isfile(boss_path):
                            with open(boss_path, "rb") as f:
                                self._send_bytes(f.read(), "image/png")
                            return
                    self._send_bytes(b"", "image/png", status=404)
                    return

                if path == "/assets/skill":
                    bid = (qs.get("breed") or [""])[0].strip() or None
                    sk_name = (qs.get("name") or [""])[0].strip()
                    ico_path = srv.icon_mgr.find_icon_path(sk_name, breed_id=bid) if sk_name else None
                    if ico_path and os.path.isfile(ico_path):
                        with open(ico_path, "rb") as f:
                            self._send_bytes(f.read(), "image/png")
                        return
                    self._send_bytes(b"", "image/png", status=404)
                    return

                self._send_json({"error": "not_found"}, status=404)

            def do_POST(self):
                srv.last_heartbeat = time.monotonic()
                parsed = urllib.parse.urlparse(self.path)
                path = parsed.path

                if path == "/api/heartbeat":
                    self._send_json({"ok": True, "shutdown": srv.shutdown_event.is_set()})
                    return

                if path == "/api/closing":
                    srv.closing_event.set()
                    self._send_json({"ok": True})
                    return

                if path == "/api/prefs":
                    try:
                        body = self._read_json()
                        saved = hc.save_dashboard_prefs(
                            srv.config_path,
                            bool(body.get("ignore_training_dummy", False)),
                            body.get("ignored_monsters") or [],
                        )
                        self._send_json(saved)
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, status=400)
                    return

                if path == "/api/fights/delete":
                    try:
                        body = self._read_json()
                        deleted = srv.store.delete_fights(body.get("ids") or [])
                        self._send_json({"deleted": deleted})
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, status=400)
                    return

                if path == "/api/import":
                    try:
                        body = self._read_json()
                        imported = srv.store.import_json_payload(body)
                        self._send_json({"imported": imported})
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, status=400)
                    return

                parts = [p for p in path.split("/") if p]
                if len(parts) == 4 and parts[0] == "api" and parts[1] == "fight":
                    try:
                        cid = int(parts[2])
                        body = self._read_json()
                    except Exception:
                        self._send_json({"error": "bad_request"}, status=400)
                        return
                    if parts[3] == "pin":
                        ok = srv.store.set_pinned(cid, bool(body.get("pinned", False)))
                        self._send_json({"ok": ok})
                        return
                    if parts[3] == "rename":
                        ok = srv.store.rename_fight(cid, str(body.get("title") or ""))
                        self._send_json({"ok": ok})
                        return

                self._send_json({"error": "not_found"}, status=404)

        return Handler

    def start(self) -> int:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self._make_handler())
        self.port = int(self.httpd.server_address[1])
        t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        t.start()
        return self.port

    def stop(self):
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None


def _find_chromium_app_browser() -> str | None:
    """Encontra Chrome/Brave/Edge no Windows para abrir janela limpa em modo aplicativo (--app=)."""
    candidates = [
        os.path.join(os.environ.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def _seed_clean_browser_profile(profile_dir: str):
    """Pré-configura o perfil temporário para bloquear qualquer tela de boas-vindas, login ou sincronização."""
    try:
        default_dir = os.path.join(profile_dir, "Default")
        os.makedirs(default_dir, exist_ok=True)
        with open(os.path.join(profile_dir, "First Run"), "w", encoding="utf-8") as f:
            f.write("")
        prefs = {
            "browser": {
                "has_seen_welcome_page": True,
                "check_default_browser": False,
                "window_placement": {"maximized": True},
            },
            "signin": {"allowed": False, "allowed_on_next_startup": False},
            "sync": {"requested": False, "suppress_start": True},
            "edge": {
                "fre": {"has_completed_fre": True},
                "implicit_signin_enabled": False,
                "sidebar_enabled": False,
            },
        }
        with open(os.path.join(default_dir, "Preferences"), "w", encoding="utf-8") as f:
            json.dump(prefs, f)
    except Exception:
        pass


def _is_pid_alive(pid: int) -> bool:
    """Verifica de forma segura no Windows se o processo pai ainda está em execução."""
    if not pid or pid <= 0:
        return True
    if sys.platform == "win32":
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k32.GetExitCodeProcess.restype = ctypes.c_int
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, int(pid))
        if not h:
            return False
        try:
            code = ctypes.c_uint32(0)
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            return bool(ok and code.value == STILL_ACTIVE)
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _is_dashboard_window_title(title: str) -> bool:
    t = (title or "").strip()
    return t == "Dashboard" or t.startswith("Dashboard —") or t.startswith("Dashboard -")


def _find_dashboard_hwnd(target_pid: int = 0) -> int | None:
    """Localiza o HWND visível da janela da própria Dashboard (Chrome/Brave/Edge)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        user32 = ctypes.windll.user32
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
        user32.EnumWindows.argtypes = [WNDENUMPROC, ctypes.c_void_p]
        user32.EnumWindows.restype = ctypes.c_int
        user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
        user32.IsWindowVisible.restype = ctypes.c_int
        user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.GetWindowThreadProcessId.restype = ctypes.c_uint32

        exact_match = []
        pid_match = []
        cls_buf = ctypes.create_unicode_buffer(64)
        txt_buf = ctypes.create_unicode_buffer(256)

        def _cb(hwnd, _lparam):
            if not hwnd or not user32.IsWindowVisible(hwnd):
                return 1
            user32.GetClassNameW(hwnd, cls_buf, 64)
            if cls_buf.value != "Chrome_WidgetWin_1":
                return 1
            user32.GetWindowTextW(hwnd, txt_buf, 256)
            title = txt_buf.value
            if target_pid:
                pid_val = ctypes.c_uint32(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_val))
                if pid_val.value == target_pid and title:
                    pid_match.append(int(hwnd))
            if _is_dashboard_window_title(title):
                exact_match.append(int(hwnd))
                return 0
            return 1

        cb = WNDENUMPROC(_cb)
        user32.EnumWindows(cb, 0)
        if exact_match:
            return exact_match[0]
        if pid_match:
            return pid_match[0]
    except Exception:
        pass
    return None


def focus_existing_dashboard_window() -> bool:
    """Traz a janela já aberta da Dashboard para primeiro plano e maximizada."""
    if sys.platform != "win32":
        return False
    hwnd = _find_dashboard_hwnd(0)
    if not hwnd:
        return False
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.ShowWindow.restype = ctypes.c_int
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        user32.SetForegroundWindow.restype = ctypes.c_int
        SW_MAXIMIZE = 3
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _maximize_dashboard_window_async(browser_pid: int, stop_event: threading.Event):
    """Garante via Win32 que a janela da Dashboard abra maximizada e em foco."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.ShowWindow.restype = ctypes.c_int
        user32.IsZoomed.argtypes = [ctypes.c_void_p]
        user32.IsZoomed.restype = ctypes.c_int
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        user32.SetForegroundWindow.restype = ctypes.c_int
        SW_MAXIMIZE = 3

        deadline = time.monotonic() + 10.0
        maximized_once = False
        while time.monotonic() < deadline and not stop_event.is_set():
            hwnd = _find_dashboard_hwnd(browser_pid)
            if hwnd:
                if not user32.IsZoomed(hwnd):
                    user32.ShowWindow(hwnd, SW_MAXIMIZE)
                user32.SetForegroundWindow(hwnd)
                if maximized_once:
                    return
                maximized_once = True
                time.sleep(0.35)
                continue
            time.sleep(0.12)
    except Exception:
        pass


def _kill_process_tree(proc):
    """Encerra a janela do navegador e toda sua árvore de processos filhos no Windows."""
    if proc is None:
        return
    try:
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
                timeout=3,
            )
        if proc.poll() is None:
            proc.terminate()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_dashboard_process(base_dir: str, db_path: str, config_path: str, parent_pid: int = 0, watch_stdin: bool = False):
    """Ponto de entrada do processo isolado do Dashboard. Fecha junto com o app principal e libera 100% da RAM."""
    srv = DashboardServer(base_dir=base_dir, db_path=db_path, config_path=config_path)
    port = srv.start()
    url = f"http://127.0.0.1:{port}/"
    browser = _find_chromium_app_browser()
    tmp_profile = None
    proc = None
    parent_closed = threading.Event()

    if watch_stdin:
        def _watch_parent_pipe():
            try:
                while True:
                    chunk = sys.stdin.buffer.read(1) if hasattr(sys.stdin, "buffer") else sys.stdin.read(1)
                    if not chunk:
                        break
            except Exception:
                pass
            srv.shutdown_event.set()
            parent_closed.set()
        threading.Thread(target=_watch_parent_pipe, daemon=True).start()

    try:
        if browser:
            tmp_profile = tempfile.mkdtemp(prefix="wdm_dash_")
            _seed_clean_browser_profile(tmp_profile)
            is_edge = os.path.basename(browser).lower().startswith("msedge")
            cmd = [
                browser,
                f"--app={url}",
                "--start-maximized",
                f"--user-data-dir={tmp_profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                "--disable-extensions",
                "--disable-features=msImplicitSignIn,msAutoSignIn,msEdgeFRE,msEdgeAccountConsistency,msEdgeFirstRunExperience",
                "--proxy-bypass-list=127.0.0.1;localhost",
            ]
            if is_edge:
                # Edge faz auto-login da conta Microsoft em perfis limpos; --inprivate bloqueia o popup de sincronização
                cmd.append("--inprivate")
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(cmd, creationflags=creationflags)
            threading.Thread(
                target=_maximize_dashboard_window_async,
                args=(proc.pid, srv.shutdown_event),
                daemon=True,
            ).start()
            # Aguarda encerramento da janela OU fechamento do Wakfu Damage Meter
            while True:
                if parent_closed.is_set() or (parent_pid and not _is_pid_alive(parent_pid)):
                    srv.shutdown_event.set()
                    break
                if proc.poll() is not None:
                    break
                if srv.closing_event.is_set() and (time.monotonic() - srv.last_heartbeat) > 1.2:
                    break
                time.sleep(0.2)
        else:
            webbrowser.open(url)
            srv.last_heartbeat = time.monotonic() + 20.0
            while True:
                if parent_closed.is_set() or (parent_pid and not _is_pid_alive(parent_pid)):
                    srv.shutdown_event.set()
                    time.sleep(0.5)
                    break
                if srv.closing_event.is_set() and (time.monotonic() - srv.last_heartbeat) > 2.0:
                    break
                if (time.monotonic() - srv.last_heartbeat) > 25.0:
                    break
                time.sleep(0.3)
    finally:
        srv.shutdown_event.set()
        _kill_process_tree(proc)
        srv.stop()
        if tmp_profile and os.path.isdir(tmp_profile):
            for _ in range(8):
                try:
                    shutil.rmtree(tmp_profile, ignore_errors=False)
                    break
                except Exception:
                    time.sleep(0.25)


def launch_dashboard_subprocess(base_dir: str, db_path: str, config_path: str) -> subprocess.Popen | None:
    """Inicia o Dashboard em processo isolado acoplado ao ciclo de vida do app principal."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    ppid = str(os.getpid())
    common = [
        "--base-dir", base_dir,
        "--db-path", db_path,
        "--config-path", config_path,
        "--parent-pid", ppid,
        "--watch-stdin",
    ]
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--dashboard", *common]
    else:
        script_path = os.path.abspath(__file__)
        cmd = [sys.executable, script_path, *common]
    try:
        return subprocess.Popen(cmd, stdin=subprocess.PIPE, creationflags=creationflags)
    except Exception:
        return None


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(base_dir, hc.HISTORY_DB_FILENAME)
    config_path = os.path.join(base_dir, "wakfu_damage_meter_config.json")
    parent_pid = 0
    watch_stdin = False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--base-dir" and i + 1 < len(args):
            base_dir = args[i + 1]
            i += 2
        elif a == "--db-path" and i + 1 < len(args):
            db_path = args[i + 1]
            i += 2
        elif a == "--config-path" and i + 1 < len(args):
            config_path = args[i + 1]
            i += 2
        elif a == "--parent-pid" and i + 1 < len(args):
            try:
                parent_pid = int(args[i + 1])
            except ValueError:
                parent_pid = 0
            i += 2
        elif a == "--watch-stdin":
            watch_stdin = True
            i += 1
        else:
            i += 1
    run_dashboard_process(
        base_dir=base_dir,
        db_path=db_path,
        config_path=config_path,
        parent_pid=parent_pid,
        watch_stdin=watch_stdin,
    )


if __name__ == "__main__":
    main()
