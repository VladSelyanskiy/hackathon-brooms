"""Дизайн-система интерфейса: токены, типографика, компоненты.

Один CSS-слой на всё приложение. Страницы не пишут стили инлайн —
только классы отсюда. Так визуал меняется в одном месте, а не в пяти.

Палитра: тёмная «инженерная» тема. Сетка на фоне — метафора игрового поля.
Акцент зелёный (Сбер), игроки — серебро (B) и красный (R).
"""

from __future__ import annotations

from nicegui import ui

# ─────────────────────────── токены ───────────────────────────

BG = "#080A0E"
SURFACE = "#0F131A"
SURFACE_2 = "#151B24"
LINE = "#1E2733"
LINE_SOFT = "#161D27"
TEXT = "#E9EFF7"
MUTED = "#78859A"
DIM = "#4C586B"
ACCENT = "#2FD46B"
RED = "#FF5A5A"
AMBER = "#F5C542"

MONO = "'JetBrains Mono',ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,monospace"
SANS = "'Manrope',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif"


CSS = """
/* ── шрифты ───────────────────────────────────────────────────── */
@font-face{font-family:'Manrope';font-style:normal;font-weight:400;font-display:swap;
  src:url('/ui-static/fonts/Manrope-400-cyrillic.woff2') format('woff2');
  unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:400;font-display:swap;
  src:url('/ui-static/fonts/Manrope-400-latin.woff2') format('woff2');
  unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:500;font-display:swap;
  src:url('/ui-static/fonts/Manrope-500-cyrillic.woff2') format('woff2');
  unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:500;font-display:swap;
  src:url('/ui-static/fonts/Manrope-500-latin.woff2') format('woff2');
  unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:600;font-display:swap;
  src:url('/ui-static/fonts/Manrope-600-cyrillic.woff2') format('woff2');
  unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:600;font-display:swap;
  src:url('/ui-static/fonts/Manrope-600-latin.woff2') format('woff2');
  unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:700;font-display:swap;
  src:url('/ui-static/fonts/Manrope-700-cyrillic.woff2') format('woff2');
  unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:700;font-display:swap;
  src:url('/ui-static/fonts/Manrope-700-latin.woff2') format('woff2');
  unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:800;font-display:swap;
  src:url('/ui-static/fonts/Manrope-800-cyrillic.woff2') format('woff2');
  unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}
@font-face{font-family:'Manrope';font-style:normal;font-weight:800;font-display:swap;
  src:url('/ui-static/fonts/Manrope-800-latin.woff2') format('woff2');
  unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;}
@font-face{font-family:'JetBrains Mono';font-style:normal;font-weight:400;font-display:swap;
  src:url('/ui-static/fonts/JetBrainsMono-400-cyrillic.woff2') format('woff2');
  unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}
@font-face{font-family:'JetBrains Mono';font-style:normal;font-weight:400;font-display:swap;
  src:url('/ui-static/fonts/JetBrainsMono-400-latin.woff2') format('woff2');
  unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;}
@font-face{font-family:'JetBrains Mono';font-style:normal;font-weight:500;font-display:swap;
  src:url('/ui-static/fonts/JetBrainsMono-500-cyrillic.woff2') format('woff2');
  unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}
@font-face{font-family:'JetBrains Mono';font-style:normal;font-weight:500;font-display:swap;
  src:url('/ui-static/fonts/JetBrainsMono-500-latin.woff2') format('woff2');
  unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;}
@font-face{font-family:'JetBrains Mono';font-style:normal;font-weight:600;font-display:swap;
  src:url('/ui-static/fonts/JetBrainsMono-600-cyrillic.woff2') format('woff2');
  unicode-range:U+0301,U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116;}
@font-face{font-family:'JetBrains Mono';font-style:normal;font-weight:600;font-display:swap;
  src:url('/ui-static/fonts/JetBrainsMono-600-latin.woff2') format('woff2');
  unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;}

/* ── база ─────────────────────────────────────────────────────── */
body{
  background:
    radial-gradient(900px 520px at 12% -12%, rgba(47,212,107,.075), transparent 62%),
    radial-gradient(760px 420px at 96% -6%, rgba(255,90,90,.055), transparent 58%),
    #080A0E;
  color:#E9EFF7;
  font-family:'Manrope',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
  -webkit-font-smoothing:antialiased;
}
body::before{
  content:'';position:fixed;inset:0;pointer-events:none;z-index:0;
  background-image:
    linear-gradient(rgba(255,255,255,.021) 1px,transparent 1px),
    linear-gradient(90deg,rgba(255,255,255,.021) 1px,transparent 1px);
  background-size:46px 46px;
  -webkit-mask-image:radial-gradient(ellipse 85% 55% at 50% 0%,#000 25%,transparent 100%);
  mask-image:radial-gradient(ellipse 85% 55% at 50% 0%,#000 25%,transparent 100%);
}
.nicegui-content{padding:0 !important;gap:0 !important;}
.q-page{background:transparent !important;}
.q-field__native,.q-field__input,.q-btn,input,textarea{font-family:inherit;}

/* ── каркас ───────────────────────────────────────────────────── */
.hb-app{position:relative;z-index:1;width:100%;min-height:100vh;display:flex;flex-direction:column;}

.hb-topbar{
  display:flex;align-items:center;justify-content:space-between;gap:24px;
  padding:16px 32px;border-bottom:1px solid #161D27;
  background:rgba(8,10,14,.72);backdrop-filter:blur(12px);
  position:sticky;top:0;z-index:20;
}
.hb-brand{display:flex;align-items:center;gap:12px;}
.hb-brand-mark{
  width:30px;height:30px;border-radius:8px;display:grid;place-items:center;
  background:linear-gradient(145deg,#1B2A20,#0E1512);border:1px solid #24402F;
  box-shadow:0 0 0 1px rgba(47,212,107,.08), 0 6px 18px -8px rgba(47,212,107,.5);
}
.hb-brand-text{display:flex;flex-direction:column;gap:1px;}
.hb-brand-title{font-size:13.5px;font-weight:650;letter-spacing:.01em;line-height:1.1;}
.hb-brand-sub{
  font-family:'JetBrains Mono',monospace;font-size:9.5px;letter-spacing:.16em;
  text-transform:uppercase;color:#4C586B;
}
.hb-topbar-right{display:flex;align-items:center;gap:14px;}
.hb-player-label{
  font-family:'JetBrains Mono',monospace;font-size:9.5px;letter-spacing:.16em;
  text-transform:uppercase;color:#4C586B;
}
.hb-name-field .q-field__control{height:34px;min-height:34px;border-radius:9px;background:#0D1117;}
.hb-name-field .q-field__native{padding:0 10px;font-size:12.5px;font-weight:550;color:#E9EFF7;}

.hb-main{width:100%;max-width:1180px;margin:0 auto;padding:40px 32px 72px;display:flex;flex-direction:column;gap:28px;}

/* ── герой ────────────────────────────────────────────────────── */
.hb-hero{display:flex;align-items:center;justify-content:space-between;gap:40px;}
.hb-hero-left{display:flex;flex-direction:column;gap:14px;max-width:640px;}
.hb-kicker{
  display:inline-flex;align-items:center;gap:8px;align-self:flex-start;
  font-family:'JetBrains Mono',monospace;font-size:10px;letter-spacing:.16em;text-transform:uppercase;
  color:#2FD46B;background:rgba(47,212,107,.07);border:1px solid rgba(47,212,107,.22);
  padding:5px 10px;border-radius:999px;
}
.hb-kicker-dot{width:5px;height:5px;border-radius:50%;background:#2FD46B;box-shadow:0 0 8px #2FD46B;}
.hb-h1{
  font-size:46px;line-height:1.02;font-weight:700;letter-spacing:-.035em;margin:0;
  background:linear-gradient(180deg,#FFFFFF 20%,#9AA9BC 130%);
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;
}
.hb-lead{font-size:14.5px;line-height:1.62;color:#78859A;max-width:520px;margin:0;}
.hb-lead b{color:#C6D2E2;font-weight:600;}
.hb-stats{display:flex;gap:26px;margin-top:6px;}
.hb-stat{display:flex;flex-direction:column;gap:3px;}
.hb-stat-value{font-family:'JetBrains Mono',monospace;font-size:19px;font-weight:600;color:#E9EFF7;line-height:1;}
.hb-stat-key{font-family:'JetBrains Mono',monospace;font-size:9px;letter-spacing:.14em;text-transform:uppercase;color:#4C586B;}
.hb-hero-art{
  flex:0 0 auto;width:250px;height:250px;border-radius:18px;
  border:1px solid #1A2330;background:#0B0F15;
  display:grid;place-items:center;overflow:hidden;
  box-shadow:0 30px 70px -40px rgba(0,0,0,.9), inset 0 1px 0 rgba(255,255,255,.03);
}
@media (max-width:900px){
  .hb-hero{flex-direction:column;align-items:flex-start;gap:24px;}
  .hb-hero-art{width:100%;height:180px;}
  .hb-hero-art svg{height:100%;width:auto;}
  .hb-h1{font-size:38px;}
  .hb-main{padding:28px 20px 56px;}
  .hb-topbar{padding:12px 20px;}
}

/* ── вкладки ──────────────────────────────────────────────────── */
.hb-tabs{
  background:transparent;border-bottom:1px solid #161D27;width:100%;
  box-shadow:none !important;overflow:visible;
}
.hb-tabs .q-tab{min-height:42px;padding:0 20px;}
.hb-tabs .q-tab:first-child{padding-left:0;}
.hb-tabs .q-tab__content{min-width:0;}
.hb-tabs .q-tab__label{
  font-family:'JetBrains Mono',monospace;font-size:10.5px;font-weight:600;
  letter-spacing:.13em;text-transform:uppercase;color:#4C586B;transition:color .15s;
}
.hb-tabs .q-tab:hover .q-tab__label{color:#8A97A8;}
.hb-tabs .q-tab--active .q-tab__label{color:#E9EFF7;}
.hb-tabs .q-tab__indicator{background:#2FD46B;height:2px;box-shadow:0 0 12px rgba(47,212,107,.6);}
.hb-panels{background:transparent;width:100%;}
.hb-panel{padding:26px 0 0;background:transparent;}

/* ── карточки режимов ─────────────────────────────────────────── */
.hb-mode-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;width:100%;}
@media (max-width:1080px){.hb-mode-grid{grid-template-columns:1fr;}}

.hb-mode-card{
  position:relative;display:flex;flex-direction:column;gap:16px;
  padding:22px;border-radius:16px;border:1px solid #1E2733;
  background:linear-gradient(180deg,#10151D 0%,#0C1016 100%);
  transition:border-color .18s ease,transform .18s ease,box-shadow .18s ease;
}
.hb-mode-card::before{
  content:'';position:absolute;left:0;right:0;top:0;height:1px;
  background:linear-gradient(90deg,transparent,rgba(47,212,107,.55),transparent);
  opacity:0;transition:opacity .18s;
}
.hb-mode-card:hover{border-color:#2A3546;transform:translateY(-2px);box-shadow:0 24px 48px -32px rgba(0,0,0,.9);}
.hb-mode-card:hover::before{opacity:1;}

.hb-mode-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;}
.hb-mode-num{font-family:'JetBrains Mono',monospace;font-size:10px;letter-spacing:.16em;color:#39465A;}
.hb-mode-icon{
  width:34px;height:34px;border-radius:10px;display:grid;place-items:center;
  background:#131A23;border:1px solid #1E2733;color:#8A97A8;
}
.hb-mode-title{font-size:17px;font-weight:650;letter-spacing:-.012em;line-height:1.25;margin:0;}
.hb-mode-desc{font-size:12.5px;line-height:1.55;color:#6E7B8E;margin:0;min-height:38px;}
.hb-mode-body{display:flex;flex-direction:column;gap:12px;margin-top:auto;}

.hb-set{display:flex;align-items:center;justify-content:space-between;gap:12px;}
.hb-set-label{
  font-family:'JetBrains Mono',monospace;font-size:9.5px;letter-spacing:.12em;
  text-transform:uppercase;color:#4C586B;white-space:nowrap;
}
.hb-set .q-field{flex:0 0 auto;min-width:118px;}
.hb-set .q-field__control{height:32px;min-height:32px;border-radius:8px;background:#0B0F15;}
.hb-set .q-field__native{padding:0 8px;font-size:12px;color:#D5DEEA;}
.hb-set .q-field--outlined .q-field__control:before{border-color:#1E2733;}
.hb-set .q-slider{min-width:118px;}

.hb-btn.q-btn{
  border-radius:10px;font-weight:600;letter-spacing:.01em;text-transform:none;
  font-size:12.5px;min-height:38px;
}
.hb-btn-ghost.q-btn{
  background:#0B0F15 !important;border:1px solid #1E2733;color:#C6D2E2 !important;
}
.hb-btn-ghost.q-btn:hover{border-color:#2F3D50;background:#111823 !important;}

/* ── сеть: комнаты ────────────────────────────────────────────── */
.hb-section-head{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:16px;}
.hb-section-title{font-size:15px;font-weight:650;letter-spacing:-.01em;margin:0;}
.hb-section-sub{font-size:12px;color:#5C6A7D;margin:2px 0 0;}
.hb-room-list{display:flex;flex-direction:column;gap:10px;width:100%;}
.hb-room{
  display:flex;align-items:center;justify-content:space-between;gap:16px;
  padding:14px 16px;border:1px solid #1E2733;border-radius:12px;background:#0F131A;
  transition:border-color .15s,background .15s;
}
.hb-room:hover{border-color:#2A3546;background:#111720;}
.hb-room-main{display:flex;align-items:center;gap:14px;min-width:0;}
.hb-room-id{font-family:'JetBrains Mono',monospace;font-size:12.5px;font-weight:600;color:#E9EFF7;}
.hb-room-meta{font-family:'JetBrains Mono',monospace;font-size:10px;letter-spacing:.08em;color:#5C6A7D;text-transform:uppercase;}
.hb-room-host{font-size:12.5px;color:#8A97A8;}

.hb-empty{
  padding:46px 20px;text-align:center;border:1px dashed #1E2733;border-radius:12px;
  color:#4C586B;font-size:12.5px;line-height:1.6;
}

/* ── таблицы ──────────────────────────────────────────────────── */
.hb-table{border:1px solid #1E2733;border-radius:12px;overflow:hidden;background:#0F131A;width:100%;}
.hb-table .q-table__container,.hb-table .q-table__middle{background:transparent;}
.hb-table table{background:transparent;}
.hb-table thead tr{background:#0C1016;}
.hb-table th{
  font-family:'JetBrains Mono',monospace !important;font-size:9px !important;
  letter-spacing:.13em;text-transform:uppercase;color:#4C586B !important;
  font-weight:600 !important;padding:11px 14px !important;
}
.hb-table td{font-size:12.5px;color:#C6D2E2;padding:11px 14px !important;border-color:#161D27 !important;}
.hb-table tbody tr:hover{background:rgba(255,255,255,.018);}
.hb-table .q-table__bottom{border-top:1px solid #161D27;color:#4C586B;font-size:11px;}

/* ── экран партии ─────────────────────────────────────────────── */
.hb-center{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;min-height:60vh;}

.hb-wait{
  display:flex;flex-direction:column;align-items:center;gap:12px;
  padding:44px 48px;border:1px solid #1E2733;border-radius:18px;background:#0F131A;
  max-width:440px;text-align:center;
}
.hb-wait-title{font-size:19px;font-weight:650;letter-spacing:-.01em;}
.hb-wait-sub{font-size:12.5px;line-height:1.6;color:#78859A;}
.hb-wait-code{
  margin-top:6px;padding:10px 18px;border-radius:10px;
  background:#0B0F15;border:1px solid #243040;
}
.hb-wait-code .hb-mono{font-size:14px;font-weight:600;letter-spacing:.04em;color:#2FD46B;}

.hb-game{
  display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:22px;width:100%;
  align-items:start;
}
@media (max-width:1020px){.hb-game{grid-template-columns:1fr;}}

.hb-game-board{display:flex;flex-direction:column;gap:12px;min-width:0;}
.hb-game-head{display:flex;align-items:center;justify-content:space-between;gap:12px;}
.hb-game-mode{font-size:14px;font-weight:650;letter-spacing:-.01em;}
.hb-game-room{
  font-family:'JetBrains Mono',monospace;font-size:10px;letter-spacing:.1em;
  color:#4C586B;text-transform:uppercase;
}
.hb-board{
  width:100%;height:auto;border-radius:14px;border:1px solid #1E2733;
  background:#0B0F15;display:block;
  box-shadow:0 30px 60px -40px rgba(0,0,0,.9), inset 0 1px 0 rgba(255,255,255,.03);
}
.hb-board img{border-radius:14px;display:block;width:100%;height:auto;}

.hb-draft{
  display:flex;align-items:center;justify-content:space-between;gap:14px;
  min-height:38px;padding:0 2px;
}
.hb-draft-text{font-size:12px;color:#78859A;line-height:1.45;}

.hb-game-side{display:flex;flex-direction:column;gap:12px;}
.hb-panel-card{
  padding:16px;border:1px solid #1E2733;border-radius:14px;background:#0F131A;
  display:flex;flex-direction:column;gap:10px;
}
.hb-panel-title{
  font-family:'JetBrains Mono',monospace;font-size:9px;letter-spacing:.14em;
  text-transform:uppercase;color:#4C586B;
}

.hb-score-row{display:flex;align-items:center;justify-content:space-between;gap:10px;}
.hb-score-item{display:flex;align-items:center;gap:7px;}
.hb-score-dot{width:7px;height:7px;border-radius:50%;display:inline-block;flex:0 0 auto;}
.hb-score-key{
  font-family:'JetBrains Mono',monospace;font-size:9.5px;letter-spacing:.1em;
  text-transform:uppercase;color:#5C6A7D;
}
.hb-score-val{
  font-family:'JetBrains Mono',monospace;font-size:22px;font-weight:600;
  line-height:1;margin-left:auto;
}
.hb-bar{
  display:flex;height:3px;border-radius:2px;overflow:hidden;background:#161D27;gap:2px;
}
.hb-bar span{display:block;height:100%;border-radius:2px;transition:width .3s ease;}

.hb-turn{font-size:16px;font-weight:650;letter-spacing:-.012em;}
.hb-turn-mine{color:#2FD46B;}
.hb-turn-done{color:#8A97A8;}
.hb-timer{
  font-family:'JetBrains Mono',monospace;font-size:26px;font-weight:600;line-height:1;
  color:#E9EFF7;
}
.hb-timer-low{color:#FF5A5A;}
.hb-timer-off{font-size:11px;color:#4C586B;font-family:'Manrope',sans-serif;font-weight:500;}
.hb-timer-unit{font-size:12px;color:#4C586B;margin-left:2px;}
.hb-extra{
  font-family:'JetBrains Mono',monospace;font-size:9.5px;letter-spacing:.1em;
  text-transform:uppercase;color:#F5C542;
}

.hb-offer{
  padding:11px 12px;border-radius:10px;border:1px solid rgba(245,197,66,.3);
  background:rgba(245,197,66,.07);
}
.hb-offer-text{font-size:12px;line-height:1.5;color:#F5C542;}

.hb-players{display:flex;flex-direction:column;gap:7px;}
.hb-player-row{display:flex;align-items:center;gap:8px;}
.hb-player-name{font-size:12.5px;color:#C6D2E2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.hb-player-tag{
  margin-left:auto;font-family:'JetBrains Mono',monospace;font-size:9px;
  letter-spacing:.1em;text-transform:uppercase;color:#2FD46B;
}

.hb-ai-box{display:flex;flex-direction:column;gap:4px;}
.hb-ai-box .q-field__control{height:32px;min-height:32px;border-radius:8px;background:#0B0F15;}

.hb-overlay{
  position:fixed;inset:0;z-index:60;display:grid;place-items:center;
  background:rgba(6,8,11,.82);backdrop-filter:blur(6px);
}
.hb-result{
  min-width:320px;padding:34px 40px;border-radius:18px;text-align:center;
  border:1px solid #243040;background:#0F131A;
  box-shadow:0 40px 90px -40px rgba(0,0,0,.95);
}
.hb-result-kicker{
  font-family:'JetBrains Mono',monospace;font-size:9.5px;letter-spacing:.16em;
  text-transform:uppercase;color:#4C586B;
}
.hb-result-title{font-size:26px;font-weight:700;letter-spacing:-.025em;margin-top:8px;}
.hb-result-score{
  font-family:'JetBrains Mono',monospace;font-size:17px;color:#78859A;margin-top:10px;
}

/* ── повтор ───────────────────────────────────────────────────── */
.hb-replay-bar{
  display:flex;align-items:center;gap:10px;padding:12px 14px;
  border:1px solid #1E2733;border-radius:14px;background:#0F131A;
}
.hb-replay-slider{flex:1 1 auto;min-width:120px;}
.hb-replay-slider .q-slider__track-container{padding:6px 0;}
.hb-ticks{display:flex;flex-wrap:wrap;gap:3px;}
.hb-tick{
  width:7px;height:7px;border-radius:2px;background:#1E2733;display:inline-block;
}
.hb-tick-now{background:#2FD46B;box-shadow:0 0 8px rgba(47,212,107,.7);}
.hb-tick-end{background:#F5C542;}

/* ── мелочи ───────────────────────────────────────────────────── */
.hb-mono{font-family:'JetBrains Mono',monospace;}
.hb-dim{color:#4C586B;}
.hb-sep{height:1px;background:#161D27;width:100%;}
.q-notification{
  border-radius:10px;background:#151B24 !important;border:1px solid #243040;
  color:#E9EFF7 !important;font-size:12.5px;box-shadow:0 20px 40px -24px rgba(0,0,0,.9);
}
.q-dialog .q-card{border-radius:16px;border:1px solid #243040;background:#0F131A;color:#E9EFF7;}
"""


def install() -> None:
    """Подключить тему. Вызывать в начале каждой страницы."""
    ui.colors(
        primary=ACCENT,
        secondary="#8A97A8",
        accent=AMBER,
        dark="#0F131A",
        positive="#2FD46B",
        negative="#FF5A5A",
        info="#4C8DFF",
        warning="#F5C542",
    )
    ui.add_head_html(f"<style>{CSS}</style>")


# ─────────────────────────── декор ───────────────────────────

def hero_board_svg(cell: int = 24, size: int = 8) -> str:
    """Декоративное поле для шапки: сетка и два захваченных контура."""
    w = cell * size
    parts: list[str] = [
        f'<svg width="{w}" height="{w}" viewBox="0 0 {w} {w}" '
        f'xmlns="http://www.w3.org/2000/svg">'
    ]
    for i in range(size + 1):
        p = i * cell
        parts.append(
            f'<line x1="{p}" y1="0" x2="{p}" y2="{w}" stroke="#18202B" stroke-width="1"/>'
            f'<line x1="0" y1="{p}" x2="{w}" y2="{p}" stroke="#18202B" stroke-width="1"/>'
        )

    def poly(points, fill, stroke):
        pts = " ".join(f"{x * cell},{y * cell}" for x, y in points)
        return (f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" '
                f'stroke-width="1.6" stroke-linejoin="round"/>')

    parts.append(poly([(1, 1), (4, 1), (4, 3), (2, 3), (2, 5), (1, 5)],
                      "rgba(233,239,247,.10)", "rgba(233,239,247,.55)"))
    parts.append(poly([(5, 4), (7, 4), (7, 7), (5, 7)],
                      "rgba(255,90,90,.13)", "rgba(255,90,90,.6)"))

    for x, y in [(1, 1), (4, 1), (4, 3), (2, 3), (2, 5), (1, 5)]:
        parts.append(f'<circle cx="{x * cell}" cy="{y * cell}" r="3.2" fill="#E9EFF7"/>')
    for x, y in [(5, 4), (7, 4), (7, 7), (5, 7)]:
        parts.append(f'<circle cx="{x * cell}" cy="{y * cell}" r="3.2" fill="#FF5A5A"/>')

    parts.append("</svg>")
    return "".join(parts)