import os
import json
import logging
import hmac
import hashlib
import time
from urllib.parse import parse_qsl

from aiohttp import web
from datetime import datetime, timedelta
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BotCommand, WebAppInfo
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 8307576276

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден!")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ==================== ДАННЫЕ ====================
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

APPLICATIONS_FILE = DATA_DIR / "applications.json"
USERS_FILE = DATA_DIR / "users.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
BANS_FILE = DATA_DIR / "bans.json"
COOLDOWNS_FILE = DATA_DIR / "cooldowns.json"

COOLDOWN_HOURS = 2
MINI_APP_URL = os.getenv("MINI_APP_URL", "").strip().rstrip("/")
WEBAPP_HOST = os.getenv("WEBAPP_HOST", "0.0.0.0")
WEBAPP_PORT = int(os.getenv("WEBAPP_PORT", "8080"))

# Mini App frontend embedded in this single file; no separate static files required.
MINI_APP_HTML = '<!doctype html>\n<html lang="ru">\n<head>\n  <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n  <meta name="theme-color" content="#100d18"><title>Sakura Mobile</title>\n  <link rel="stylesheet" href="/style.css">\n  <script src="https://telegram.org/js/telegram-web-app.js"></script>\n</head>\n<body>\n  <div class="ambient ambient-a"></div><div class="ambient ambient-b"></div>\n  <main class="shell">\n    <header class="topbar"><div class="brand-mark">桜</div><div class="brand"><b>SAKURA <span>MOBILE</span></b><small>ПАНЕЛЬ СООБЩЕСТВА</small></div><div class="online"><i></i> ONLINE</div></header>\n    <section class="welcome panel"><div><div class="eyebrow">ЛИЧНЫЙ КАБИНЕТ</div><h1>Привет, <span id="user-name">Игрок</span></h1><p>Добро пожаловать в Sakura Mobile</p></div><div class="avatar" id="avatar">🌸</div></section>\n    <nav class="tabs" id="tabs">\n      <button class="tab active" data-page="home">⌂<span>Главная</span></button>\n      <button class="tab" data-page="applications">▤<span>Заявки</span></button>\n      <button class="tab" data-page="organizations">♧<span>Организации</span></button>\n      <button class="tab" data-page="news">◈<span>Новости</span></button>\n      <button class="tab hidden" id="admin-tab" data-page="admin">⚙<span>Управление</span></button>\n    </nav>\n    <div id="notice" class="notice hidden"></div>\n    <section id="page-home" class="page">\n      <div class="section-head"><div><div class="eyebrow">OVERVIEW</div><h2>Твоя панель</h2></div><span class="pill">Sakura ID</span></div>\n      <div class="quick-grid">\n        <button class="quick-card" data-go="applications"><span class="quick-icon pink">▤</span><b>Мои заявки</b><small>Статусы и история</small></button>\n        <button class="quick-card" data-go="organizations"><span class="quick-icon purple">♧</span><b>Организации</b><small>Набор и направления</small></button>\n        <button class="quick-card" data-go="news"><span class="quick-icon blue">◈</span><b>Новости</b><small>Объявления проекта</small></button>\n        <button class="quick-card" data-go="profile"><span class="quick-icon gold">◎</span><b>Мой профиль</b><small>Данные аккаунта</small></button>\n      </div>\n      <div class="section-head compact"><div><div class="eyebrow">RECRUITMENT</div><h2>Открытый набор</h2></div></div>\n      <div id="open-positions" class="stack"></div>\n      <div class="hint">Заявки отправляются напрямую в систему Sakura Mobile. Решение администрации появится в разделе «Заявки».</div>\n    </section>\n    <section id="page-applications" class="page hidden">\n      <div class="section-head"><div><div class="eyebrow">APPLICATION CENTER</div><h2>Мои заявки</h2></div><button class="small-btn" id="new-app">＋ Подать</button></div>\n      <div id="my-applications" class="stack"></div>\n      <div class="divider"></div>\n      <div class="section-head compact"><div><div class="eyebrow">NEW REQUEST</div><h2>Новая заявка</h2></div></div>\n      <form id="application-form" class="panel form-panel">\n        <label>Направление<select id="position" required><option value="admin">Администратор</option><option value="media">Медиа-администратор</option><option value="leader">Лидер организации</option></select></label>\n        <label id="org-wrap" class="hidden">Организация<select id="org"></select></label>\n        <label>Текст заявления<textarea id="application-text" rows="7" maxlength="5000" placeholder="Заполните заявление по форме, указанной в правилах набора..." required></textarea></label>\n        <div class="form-foot"><small>До 5000 символов. Действует кулдаун 2 часа.</small><button class="primary" type="submit">Отправить заявку <span>↗</span></button></div>\n      </form>\n    </section>\n    <section id="page-organizations" class="page hidden">\n      <div class="section-head"><div><div class="eyebrow">FACTIONS</div><h2>Организации</h2></div></div>\n      <div id="organizations-list" class="stack"></div>\n    </section>\n    <section id="page-news" class="page hidden">\n      <div class="section-head"><div><div class="eyebrow">COMMUNITY</div><h2>Новости проекта</h2></div></div>\n      <div id="news-list" class="stack"></div>\n    </section>\n    <section id="page-profile" class="page hidden">\n      <div class="section-head"><div><div class="eyebrow">ACCOUNT</div><h2>Мой профиль</h2></div></div>\n      <div id="profile-card" class="panel profile-card"></div>\n    </section>\n    <section id="page-admin" class="page hidden">\n      <div class="section-head"><div><div class="eyebrow">CONTROL ROOM</div><h2>Управление</h2></div><span class="pill admin-pill">ADMIN</span></div>\n      <div id="admin-stats" class="stats-grid"></div>\n      <div class="section-head compact"><div><div class="eyebrow">RECRUITMENT CONTROL</div><h2>Управление набором</h2></div></div>\n      <div id="admin-toggles" class="stack"></div>\n      <div class="section-head compact"><div><div class="eyebrow">INBOX</div><h2>Заявки пользователей</h2></div></div>\n      <div class="filters"><select id="admin-filter"><option value="pending">Ожидают</option><option value="all">Все</option><option value="approved">Одобрены</option><option value="rejected">Отклонены</option></select></div>\n      <div id="admin-applications" class="stack"></div>\n    </section>\n    <footer>SAKURA MOBILE <span>•</span> COMMUNITY SYSTEM <span class="version">MINI APP 1.0</span></footer>\n  </main>\n  <script src="/app.js"></script>\n</body></html>\n'
MINI_APP_CSS = ':root{color-scheme:dark;--bg:#100d18;--panel:#1a1525;--panel2:#211a30;--line:#332842;--text:#f7f1ff;--muted:#a99bb9;--pink:#efb4df;--pink2:#c78de7;--green:#76dfb1;--red:#ff8c9c;--gold:#e7c58c}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 10% 0%,#30203e 0,transparent 35%),radial-gradient(ellipse at 100% 30%,#251b3b 0,transparent 34%),var(--bg);color:var(--text);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;min-height:100vh}.ambient{position:fixed;width:220px;height:220px;border-radius:50%;filter:blur(100px);opacity:.12;pointer-events:none}.ambient-a{background:#e58ed0;top:15%;left:-150px}.ambient-b{background:#8c6ce5;right:-150px;top:55%}.shell{width:min(100%,760px);margin:auto;padding:calc(18px + env(safe-area-inset-top)) 17px calc(28px + env(safe-area-inset-bottom));position:relative}.topbar{display:flex;align-items:center;gap:11px;margin:2px 2px 20px}.brand-mark{width:42px;height:42px;border-radius:14px;display:grid;place-items:center;background:linear-gradient(145deg,#f1c0e5,#b18bdf);color:#281b35;font-size:25px;box-shadow:0 8px 30px #d89cda35}.brand b{letter-spacing:1.6px;font-size:14px}.brand b span{color:var(--pink)}.brand small{display:block;color:var(--muted);font-size:9px;letter-spacing:2px;margin-top:2px}.online{margin-left:auto;color:#9eebc7;font-size:9px;letter-spacing:1.4px;border:1px solid #335c4c;padding:6px 9px;border-radius:30px}.online i{display:inline-block;width:6px;height:6px;border-radius:50%;background:#79e0ad;margin-right:5px;box-shadow:0 0 10px #79e0ad}.panel{background:linear-gradient(145deg,#211a30ed,#191423f2);border:1px solid var(--line);border-radius:20px;box-shadow:0 12px 35px #0002}.welcome{padding:21px;display:flex;align-items:center;justify-content:space-between;margin-bottom:17px}.eyebrow{font-size:9px;letter-spacing:2px;color:var(--pink2);font-weight:800}.welcome h1{font-size:24px;line-height:1.2;margin:7px 0}.welcome h1 span{color:var(--pink)}.welcome p{color:var(--muted);font-size:12px;margin:0}.avatar{width:57px;height:57px;border-radius:18px;background:linear-gradient(145deg,#3b2b4d,#261e37);display:grid;place-items:center;font-size:29px;border:1px solid #574166}.tabs{display:flex;gap:5px;padding:5px;background:#171221;border:1px solid #2e243b;border-radius:15px;margin-bottom:24px;position:sticky;top:4px;z-index:5;backdrop-filter:blur(16px)}.tab{flex:1;min-width:0;border:0;background:transparent;color:#9c8eaa;border-radius:11px;padding:9px 3px 7px;font-size:19px;display:flex;flex-direction:column;align-items:center;gap:3px}.tab span{font-size:9px}.tab.active{background:#382844;color:#f4c8e7;box-shadow:inset 0 0 0 1px #694d75}.hidden{display:none!important}.page{animation:appear .18s ease}@keyframes appear{from{opacity:.5;transform:translateY(4px)}to{opacity:1;transform:none}}.section-head{display:flex;align-items:center;justify-content:space-between;margin:0 2px 13px}.section-head h2{font-size:20px;margin:3px 0 0}.section-head.compact{margin-top:24px}.pill{font-size:9px;letter-spacing:1px;border:1px solid #4a385b;color:#d9b8e9;padding:6px 9px;border-radius:20px}.quick-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.quick-card{text-align:left;color:var(--text);background:linear-gradient(145deg,#211a30,#191423);border:1px solid var(--line);border-radius:16px;padding:15px;min-height:119px;display:flex;flex-direction:column;align-items:flex-start;gap:5px}.quick-card b{font-size:13px;margin-top:4px}.quick-card small{font-size:10px;color:var(--muted)}.quick-icon{width:31px;height:31px;border-radius:10px;display:grid;place-items:center;font-size:17px}.pink{background:#55334f;color:#ffc9e8}.purple{background:#44345d;color:#d9c0ff}.blue{background:#2c405b;color:#b9d8ff}.gold{background:#51432f;color:#f4d6a1}.stack{display:flex;flex-direction:column;gap:9px}.item{background:linear-gradient(145deg,#211a30,#191423);border:1px solid var(--line);border-radius:15px;padding:14px}.item-top{display:flex;align-items:center;justify-content:space-between;gap:10px}.item b{font-size:13px}.item p{color:var(--muted);font-size:11px;margin:7px 0 0;white-space:pre-wrap;overflow-wrap:anywhere}.status{font-size:9px;border-radius:20px;padding:5px 8px;white-space:nowrap}.status.pending{color:#f3d19a;background:#5b452c}.status.approved{color:#9de8c3;background:#254b3b}.status.rejected{color:#ffabb5;background:#58313c}.hint{margin-top:13px;color:var(--muted);font-size:10px;padding:11px 13px;border-left:2px solid #b98bcf;background:#20182b;border-radius:0 10px 10px 0}.small-btn{background:#352440;border:1px solid #694a75;color:#f4c8e7;border-radius:10px;padding:8px 11px;font-size:11px}.divider{height:1px;background:var(--line);margin:23px 0}.form-panel{padding:16px;display:flex;flex-direction:column;gap:13px}label{font-size:11px;color:#c9bbd4;display:flex;flex-direction:column;gap:7px}input,select,textarea{width:100%;border:1px solid #40334f;border-radius:11px;background:#120f1b;color:var(--text);padding:12px;font:inherit;font-size:12px;outline:none}textarea{resize:vertical;min-height:130px}input:focus,select:focus,textarea:focus{border-color:#b78aca;box-shadow:0 0 0 3px #bd91d51c}.form-foot{display:flex;flex-direction:column;gap:10px}.form-foot small{color:var(--muted);font-size:9px}.primary{border:0;border-radius:12px;padding:13px;background:linear-gradient(100deg,#efb7dc,#c79ce9);color:#291b34;font-weight:800;font-size:12px}.primary span{float:right}.org-row{display:flex;align-items:center;gap:11px}.org-icon{width:38px;height:38px;border-radius:12px;background:#332440;display:grid;place-items:center;color:#e8b9e8;font-size:18px}.org-copy{flex:1}.org-copy small{display:block;color:var(--muted);font-size:10px;margin-top:3px}.open-dot{width:8px;height:8px;border-radius:50%;background:#6c6473}.open-dot.on{background:#7ce1b0;box-shadow:0 0 10px #7ce1b0}.profile-card{padding:18px}.profile-row{display:flex;justify-content:space-between;gap:12px;padding:11px 0;border-bottom:1px solid var(--line);font-size:11px}.profile-row:last-child{border:0}.profile-row span{color:var(--muted)}.stats-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.stat{background:#211a30;border:1px solid var(--line);border-radius:14px;padding:13px}.stat strong{font-size:21px;display:block}.stat small{color:var(--muted);font-size:9px}.toggle-row{display:flex;align-items:center;justify-content:space-between;gap:10px}.switch{border:1px solid #4b3b59;background:#2c2338;color:#cbb9d6;border-radius:20px;padding:7px 10px;font-size:10px}.switch.on{background:#244637;border-color:#42765e;color:#a8f0ca}.filters{margin-bottom:10px}.admin-app{display:flex;flex-direction:column;gap:8px}.admin-actions{display:flex;gap:7px;margin-top:10px}.approve,.reject{flex:1;border:0;border-radius:9px;padding:9px;font-size:10px;font-weight:700}.approve{background:#28533f;color:#aaf0c9}.reject{background:#5b303c;color:#ffb6c0}.notice{padding:11px 13px;margin:-9px 0 15px;border-radius:11px;background:#2d2440;border:1px solid #59436d;color:#e9d8f4;font-size:11px}.notice.error{background:#44252f;border-color:#713b49;color:#ffc0c8}footer{text-align:center;color:#776b84;font-size:8px;letter-spacing:1.4px;padding:27px 0 5px}footer span{color:#c28fd3}.version{float:right;color:#5e5268}\n'
MINI_APP_JS = '(() => {\n  const tg = window.Telegram?.WebApp;\n  tg?.ready(); tg?.expand();\n  const initData = tg?.initData || \'\';\n  const $ = (id) => document.getElementById(id);\n  let state = null;\n  const esc = (v=\'\') => String(v).replace(/[&<>"\']/g, c => ({\'&\':\'&amp;\',\'<\':\'&lt;\',\'>\':\'&gt;\',\'"\':\'&quot;\',"\'":\'&#39;\'}[c]));\n  const date = v => { if(!v) return \'—\'; const d=new Date(v); return Number.isNaN(d.getTime())?v:d.toLocaleString(\'ru-RU\',{dateStyle:\'short\',timeStyle:\'short\'}); };\n  function notice(msg,error=false){$(\'notice\').textContent=msg;$(\'notice\').classList.remove(\'hidden\',\'error\');if(error)$(\'notice\').classList.add(\'error\');window.scrollTo({top:0,behavior:\'smooth\'});setTimeout(()=>$(\'notice\').classList.add(\'hidden\'),5000)}\n  async function api(path,opts={}){const r=await fetch(path,{...opts,headers:{\'Content-Type\':\'application/json\',\'X-Telegram-Init-Data\':initData,...opts.headers}});let data={};try{data=await r.json()}catch{}if(!r.ok)throw new Error(data.error||\'Ошибка запроса\');return data}\n  function go(page){document.querySelectorAll(\'.page\').forEach(x=>x.classList.add(\'hidden\'));$(\'page-\'+page)?.classList.remove(\'hidden\');document.querySelectorAll(\'.tab\').forEach(x=>x.classList.toggle(\'active\',x.dataset.page===page));if(page===\'profile\')renderProfile();}\n  document.querySelectorAll(\'.tab\').forEach(b=>b.addEventListener(\'click\',()=>go(b.dataset.page)));\n  document.querySelectorAll(\'[data-go]\').forEach(b=>b.addEventListener(\'click\',()=>go(b.dataset.go)));\n  function status(s){return `<span class="status ${esc(s)}">${s===\'pending\'?\'На рассмотрении\':s===\'approved\'?\'Одобрена\':\'Отклонена\'}</span>`}\n  function render(){const u=state.user;$(\'user-name\').textContent=u.name.split(\' \')[0]||\'Игрок\';$(\'avatar\').textContent=u.is_admin?\'👑\':\'🌸\';$(\'admin-tab\').classList.toggle(\'hidden\',!u.is_admin);\n    $(\'open-positions\').innerHTML=[[\'admin\',\'Администратор\',state.open_positions.admin],[\'media\',\'Медиа-администратор\',state.open_positions.media]].map(([k,n,on])=>`<div class="item"><div class="org-row"><div class="org-icon">${k===\'admin\'?\'✦\':\'◉\'}</div><div class="org-copy"><b>${n}</b><small>${on?\'Приём заявок открыт\':\'Приём заявок закрыт\'}</small></div><i class="open-dot ${on?\'on\':\'\'}"></i></div></div>`).join(\'\')+state.organizations.map(o=>`<div class="item"><div class="org-row"><div class="org-icon">♧</div><div class="org-copy"><b>${esc(o.name)}</b><small>${o.open?\'Набор лидеров открыт\':\'Набор лидеров закрыт\'}</small></div><i class="open-dot ${o.open?\'on\':\'\'}"></i></div></div>`).join(\'\');\n    $(\'my-applications\').innerHTML=state.applications.length?state.applications.map(a=>`<div class="item"><div class="item-top"><b>${esc(a.label)}</b>${status(a.status)}</div><p>${esc(a.text)}</p><p>Подана: ${date(a.date)} · ID: ${esc(a.id)}</p></div>`).join(\'\'):\'<div class="item"><b>Заявок пока нет</b><p>Здесь появятся твои отправленные анкеты и решения администрации.</p></div>\';\n    $(\'org\').innerHTML=state.organizations.map(o=>`<option value="${esc(o.name)}" ${!o.open?\'disabled\':\'\'}>${esc(o.name)}${o.open?\'\':\' — набор закрыт\'}</option>`).join(\'\');\n    $(\'organizations-list\').innerHTML=state.organizations.map(o=>`<div class="item"><div class="org-row"><div class="org-icon">♧</div><div class="org-copy"><b>${esc(o.name)}</b><small>${o.open?\'Можно подать заявку на лидерство\':\'Набор временно закрыт\'}</small></div><i class="open-dot ${o.open?\'on\':\'\'}"></i></div></div>`).join(\'\');\n    $(\'news-list\').innerHTML=state.news.map(n=>`<div class="item"><div class="eyebrow">${esc(n.date||\'SAKURA NEWS\')}</div><b>${esc(n.title)}</b><p>${esc(n.text)}</p></div>`).join(\'\');\n    $(\'profile-card\').innerHTML=`<div class="org-row" style="padding-bottom:12px"><div class="avatar">${u.is_admin?\'👑\':\'🌸\'}</div><div><b>${esc(u.name)}</b><p style="margin:3px 0;color:var(--muted);font-size:10px">${u.is_admin?\'Администратор проекта\':\'Участник Sakura Mobile\'}</p></div></div><div class="profile-row"><span>Telegram ID</span><b>${u.id}</b></div><div class="profile-row"><span>Username</span><b>${u.username?\'@\'+esc(u.username):\'не указан\'}</b></div><div class="profile-row"><span>Мои заявки</span><b>${state.applications.length}</b></div>`;\n    if(u.is_admin)renderAdmin();\n  }\n  function renderAdmin(){const a=state.admin;$(\'admin-stats\').innerHTML=[[\'total\',\'Всего заявок\'],[\'pending\',\'Ожидают\'],[\'approved\',\'Одобрено\'],[\'rejected\',\'Отклонено\'],[\'users\',\'Пользователи\'],[\'bans\',\'Баны\']].map(([k,n])=>`<div class="stat"><strong>${a[k]??0}</strong><small>${n}</small></div>`).join(\'\');\n    $(\'admin-toggles\').innerHTML=[[\'admin\',\'Администратор\',state.open_positions.admin],[\'media\',\'Медиа-администратор\',state.open_positions.media],...state.organizations.map(o=>[\'leader\',o.name,o.open,o.name])].map(([kind,name,on,org])=>`<div class="item toggle-row"><div><b>${esc(name)}</b><p>${on?\'Набор открыт\':\'Набор закрыт\'}</p></div><button class="switch ${on?\'on\':\'\'}" data-toggle="${kind}" ${org?`data-org="${esc(org)}"`:\'\'}>${on?\'Открыт\':\'Закрыт\'} ↔</button></div>`).join(\'\');\n    document.querySelectorAll(\'[data-toggle]\').forEach(b=>b.addEventListener(\'click\',async()=>{try{await api(\'/api/admin/toggle\',{method:\'POST\',body:JSON.stringify({kind:b.dataset.toggle,org:b.dataset.org})});await refresh();notice(\'Настройки набора обновлены\')}catch(e){notice(e.message,true)}}));\n    const filter=$(\'admin-filter\').value;const list=a.applications.filter(x=>filter===\'all\'||x.status===filter).sort((x,y)=>(y.date||\'\').localeCompare(x.date||\'\'));\n    $(\'admin-applications\').innerHTML=list.length?list.map(x=>`<div class="item"><div class="item-top"><b>${esc(x.label)}</b>${status(x.status)}</div><p>${esc(x.full_name||\'Игрок\')} · ID ${x.user_id}${x.username?\' · @\'+esc(x.username):\'\'}</p><p>${date(x.date)}${x.org?\' · \'+esc(x.org):\'\'}</p><p>${esc(x.text)}</p>${x.status===\'pending\'?`<div class="admin-actions"><button class="approve" data-decision="approve" data-pos="${esc(x.position)}" data-id="${esc(x.id)}">✓ Одобрить</button><button class="reject" data-decision="reject" data-pos="${esc(x.position)}" data-id="${esc(x.id)}">✕ Отклонить</button></div>`:\'\'}</div>`).join(\'\'):\'<div class="item"><b>Заявок в этом разделе нет</b></div>\';\n    document.querySelectorAll(\'[data-decision]\').forEach(b=>b.addEventListener(\'click\',async()=>{const action=b.dataset.decision;const word=action===\'approve\'?\'одобрить\':\'отклонить\';if(!confirm(`Точно ${word} заявку?`))return;try{await api(\'/api/admin/decision\',{method:\'POST\',body:JSON.stringify({action,position:b.dataset.pos,id:b.dataset.id})});await refresh();notice(\'Решение сохранено, пользователь уведомлён\')}catch(e){notice(e.message,true)}}));\n  }\n  function renderProfile(){/* filled by render */}\n  $(\'position\').addEventListener(\'change\',()=>{$(\'org-wrap\').classList.toggle(\'hidden\',$(\'position\').value!==\'leader\')});\n  $(\'new-app\').addEventListener(\'click\',()=>{$(\'application-form\').scrollIntoView({behavior:\'smooth\',block:\'start\'})});\n  $(\'admin-filter\').addEventListener(\'change\',()=>state&&renderAdmin());\n  $(\'application-form\').addEventListener(\'submit\',async e=>{e.preventDefault();const position=$(\'position\').value;const payload={position,org:position===\'leader\'?$(\'org\').value:null,text:$(\'application-text\').value.trim()};try{await api(\'/api/applications\',{method:\'POST\',body:JSON.stringify(payload)});$(\'application-text\').value=\'\';await refresh();go(\'applications\');notice(\'Заявка отправлена! Она появилась в истории.\')}catch(err){notice(err.message,true)}});\n  async function refresh(){state=await api(\'/api/bootstrap\');render()}\n  async function init(){if(!initData){notice(\'Откройте Mini App через кнопку в Telegram, чтобы пройти проверку авторизации.\',true);return}try{await refresh()}catch(e){notice(e.message,true)}}\n  init();\n})();\n'

GOS_ORGS = [
    "Правительство",
    "МВД",
    "ФСБ",
    "Городская больница",
    "Армия России",
    "ГТРК Ритм",
]

OPG_ORGS = [
    "ОПГ Тамбовское",
    "ОПГ Спартак",
    "ОПГ Оффники",
]

ALL_LEADER_ORGS = GOS_ORGS + OPG_ORGS


def load_json(path: Path, default):
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def save_json(path: Path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_applications():
    return load_json(APPLICATIONS_FILE, {"admin": [], "media": [], "leader": []})


def save_applications(data):
    save_json(APPLICATIONS_FILE, data)


def get_users():
    return load_json(USERS_FILE, [])


def save_users(data):
    save_json(USERS_FILE, data)


def get_settings():
    default = {
        "admin": True,
        "media": False,
        "leader": {org: False for org in ALL_LEADER_ORGS}
    }
    data = load_json(SETTINGS_FILE, default)
    # Миграция / дополнение
    if "leader" not in data or not isinstance(data.get("leader"), dict):
        data["leader"] = {org: False for org in ALL_LEADER_ORGS}
    else:
        # Добавляем новые организации если их нет
        for org in ALL_LEADER_ORGS:
            if org not in data["leader"]:
                data["leader"][org] = False
    return data


def save_settings(data):
    save_json(SETTINGS_FILE, data)


def get_bans():
    return load_json(BANS_FILE, {})


def save_bans(data):
    save_json(BANS_FILE, data)


def get_cooldowns():
    return load_json(COOLDOWNS_FILE, {})


def save_cooldowns(data):
    save_json(COOLDOWNS_FILE, data)


def get_cooldown_key(user_id: int, position: str, org: str | None = None) -> str:
    if position == "leader" and org:
        return f"{user_id}:leader:{org}"
    return f"{user_id}:{position}"


def check_cooldown(user_id: int, position: str, org: str | None = None) -> tuple[bool, int]:
    """Возвращает (можно_подавать, секунд_осталось)"""
    cooldowns = get_cooldowns()
    key = get_cooldown_key(user_id, position, org)
    last = cooldowns.get(key)
    if not last:
        return True, 0
    last_dt = datetime.fromisoformat(last)
    elapsed = datetime.now() - last_dt
    if elapsed >= timedelta(hours=COOLDOWN_HOURS):
        return True, 0
    remaining = timedelta(hours=COOLDOWN_HOURS) - elapsed
    return False, int(remaining.total_seconds())


def set_cooldown(user_id: int, position: str, org: str | None = None):
    cooldowns = get_cooldowns()
    key = get_cooldown_key(user_id, position, org)
    cooldowns[key] = datetime.now().isoformat()
    save_cooldowns(cooldowns)


def is_banned(user_id: int) -> bool:
    bans = get_bans()
    ban = bans.get(str(user_id))
    if not ban:
        return False
    if ban.get("until") is None:
        return True
    until = datetime.fromisoformat(ban["until"])
    if datetime.now() > until:
        del bans[str(user_id)]
        save_bans(bans)
        return False
    return True


def add_user(user_id: int, username: str | None, full_name: str):
    users = get_users()
    for u in users:
        if u["id"] == user_id:
            u["username"] = username
            u["full_name"] = full_name
            save_users(users)
            return
    users.append({
        "id": user_id,
        "username": username,
        "full_name": full_name,
        "joined": datetime.now().isoformat()
    })
    save_users(users)


# ==================== СОСТОЯНИЯ ====================
class ApplicationForm(StatesGroup):
    waiting_application = State()


class AdminStates(StatesGroup):
    waiting_ban_username = State()
    waiting_ban_days = State()
    waiting_unban_username = State()


# ==================== КЛАВИАТУРЫ ====================
def get_main_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = []
    if MINI_APP_URL:
        buttons.append([InlineKeyboardButton(text="🌸 Открыть Sakura Mini App", web_app=WebAppInfo(url=MINI_APP_URL))])
    buttons.extend([
        [
            InlineKeyboardButton(text="👑 Лидер", callback_data="apply_leader"),
            InlineKeyboardButton(text="🛡 Администратор", callback_data="apply_admin"),
        ],
        [
            InlineKeyboardButton(text="📸 Медиа-админ", callback_data="apply_media"),
            InlineKeyboardButton(text="📊 Статус заявок", callback_data="view_open_status"),
        ],
    ])
    if is_admin:
        buttons.append([InlineKeyboardButton(text="⚙️ Панель управления", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_leader_orgs_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    all_orgs = GOS_ORGS + OPG_ORGS
    row = []
    for org in all_orgs:
        row.append(InlineKeyboardButton(text=org, callback_data=f"leader_org:{org}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_continue_back_keyboard(continue_data: str, back_data: str = "back_to_main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➡️ Продолжить", callback_data=continue_data)],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=back_data)],
    ])


def get_form_back_keyboard(back_data: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data=back_data)],
    ])


def get_admin_panel_keyboard() -> InlineKeyboardMarkup:
    settings = get_settings()
    admin_status = "Открыто" if settings.get("admin") else "Закрыто"
    media_status = "Открыто" if settings.get("media") else "Закрыто"
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📋 Заявки Лидер", callback_data="admin_view_leader"),
            InlineKeyboardButton(text="📋 Заявки Админ", callback_data="view_apps_admin"),
        ],
        [
            InlineKeyboardButton(text="📋 Заявки Медиа", callback_data="view_apps_media"),
            InlineKeyboardButton(text="👑 Набор Лидеров", callback_data="admin_leader_toggle_menu"),
        ],
        [
            InlineKeyboardButton(text=f"Админка: {admin_status}", callback_data="toggle_admin"),
            InlineKeyboardButton(text=f"Медиа: {media_status}", callback_data="toggle_media"),
        ],
        [
            InlineKeyboardButton(text="🚫 Забанить", callback_data="ban_user"),
            InlineKeyboardButton(text="✅ Разбанить", callback_data="unban_user"),
        ],
        [InlineKeyboardButton(text="◀️ Закрыть панель", callback_data="close_panel")],
    ])


def get_leader_toggle_keyboard() -> InlineKeyboardMarkup:
    settings = get_settings()
    leader_settings = settings.get("leader", {})
    buttons = []
    # Все организации в 2 ряда
    all_orgs = GOS_ORGS + OPG_ORGS
    row = []
    for org in all_orgs:
        status = "🟢" if leader_settings.get(org) else "🔴"
        row.append(InlineKeyboardButton(text=f"{status} {org}", callback_data=f"toggle_leader_org:{org}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="◀️ Назад в панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)



def get_admin_leader_view_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    all_orgs = GOS_ORGS + OPG_ORGS
    row = []
    for org in all_orgs:
        row.append(InlineKeyboardButton(text=org, callback_data=f"view_leader_org:{org}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="📋 Все заявки на Лидера", callback_data="view_apps_leader_all")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_app_action_keyboard(app_id: str, position: str, user_id: int | None = None, username: str | None = None, org: str | None = None) -> InlineKeyboardMarkup:
    from urllib.parse import quote
    buttons = [
        [
            InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve:{position}:{app_id}"),
            InlineKeyboardButton(text="❌ Отказать", callback_data=f"reject:{position}:{app_id}"),
        ]
    ]
    if position == "leader" and org:
        pos_name = f"Лидера ({org})"
    else:
        pos_name = {"admin": "Администратора", "media": "Медиа-админа", "leader": "Лидера"}.get(position, position)

    template = (
        f"Привет, ты прошёл отбор на пост {pos_name}.\n"
        f"Заходи пока что в эту группу — (ссылка будет позже).\n"
        f"Дату и время обзвона сообщу скоро."
    )

    if username:
        url = f"https://t.me/{username}?text={quote(template)}"
        buttons.append([InlineKeyboardButton(text="✉️ Написать игроку", url=url)])
    elif user_id:
        buttons.append([InlineKeyboardButton(text="✉️ Написать игроку", url=f"tg://user?id={user_id}")])

    return InlineKeyboardMarkup(inline_keyboard=buttons)




def get_start_text(full_name: str) -> str:
    return (
        f"<b>Привет, {full_name}!</b>\n\n"
        f"<b>Рады видеть тебя на проекте Sakura Mobile.</b>\n\n"
        f"Здесь ты можешь подать заявление на посты:\n"
        f"• <b>Лидера</b>\n"
        f"• <b>Администратора</b>\n"
        f"• <b>Медиа-админа</b>\n\n"
        f"<b>Выбери нужный раздел ниже:</b>"
    )


ADMIN_INFO_TEXT = (
    "<blockquote><b>В данном разделе вы можете подать заявку на пост Администратора проекта Sakura Mobile.</b></blockquote>\n\n"
    "<blockquote><b>Всего 3 этапа отбора:\n"
    "1. Ваше заявление\n"
    "2. Прохождение обзвона\n"
    "3. Согласование вашей кандидатуры с руководством проекта</b></blockquote>\n\n"
    "<blockquote><b>Критерии для подачи заявления:\n"
    "1. Возраст 14+ лет (есть исключения)\n"
    "2. Адекватность и грамотность\n"
    "3. Знания правил сервера и администрации\n"
    "4. Ориентирование по местности / GPS\n"
    "5. Наличие 3+ уровня в игре\n"
    "6. Возможность отыгрывать игровую норму в день\n"
    "7. В соц. сетях вы не должны быть подписаны на паблики/беседы/группы, которые наносят репутационный вред проекту или занимаются продажей/покупкой игровой валюты/ценностей</b></blockquote>\n\n"
    "<blockquote><b>ВОЗМОЖНЫЕ ПРИЧИНЫ ОТКАЗА:\n"
    "• Возрастная категория составляет ниже условия\n"
    "• Низкий игровой уровень\n"
    "• Заявление составлено не по форме бланка\n"
    "• Копирование информации с других заявлений\n"
    "• Многократное нарушение в процессе игры / недоверие проверяющего / девиантное поведение\n"
    "• Блокировки чата по серьёзным причинам (оскорбление администрации, упоминание родных и тому подобное)\n"
    "• Низкий уровень познаний в игровом моде, системах, событиях, правилах\n"
    "• Активные серьёзные наказания на аккаунте (баны/варны)\n"
    "• В соц. сетях подписаны на паблики/беседы/группы, которые наносят репутационный вред проекту или занимаются продажей/покупкой игровой валюты/ценностей\n"
    "• Ваш профиль должен быть открыт</b></blockquote>\n\n"
    "<blockquote><b>Что нужно выучить для успешного прохождения обзвона на пост Администратора:\n"
    "1. Раздел со всеми правилами проекта\n"
    "2. GPS-навигация\n"
    "3. Команды сервера\n"
    "4. Правила и обязанности администрации проекта</b></blockquote>\n\n"
    "<b>Sakura Mobile</b>"
)


LEADER_INFO_TEXT = (
    "<blockquote><b>Заявка на пост лидера {org}\n\n"
    "Ознакомьтесь с условием подачи:\n\n"
    "Требования:\n"
    "• Адекватность, сдержанность, грамотная письменная речь;\n"
    "• Стабильно отыгрывать норму лидера (Не менее 2 часов);\n"
    "• Отсутствие серьезных наказаний за последний месяц (варны / баны);\n"
    "• Не иметь серьезных причин наказаний за последний месяц (оск.адм / оск.родных | подобные действия с твинк-аккаунтов, аккаунтов с оскорбительными никами)\n"
    "(ВАЖНО — С момента выдачи варна должен пройти 31 день\n"
    "• С момента снятия бана должен пройти 31 день)\n"
    "Если у вас имелись блокировки чата по серьезным причинам (оскорбление администрации, оскорбление родных), то для того, чтобы вы смогли занять пост лидера, с момента их выдачи должно пройти 7 дней.\n"
    "• Наличие телеграмм с рабочим микрофоном;\n"
    "• Иметь 3+ игровой уровень (Обязательно);\n"
    "• Реальный возраст 14 лет; (Есть исключения)\n"
    "• Знание правил и обязанностей лидеров\n"
    "• Знание RP отыгровки и RP терминов\n\n"
    "На данный пост требуется ответственный человек, с хорошим онлайном, который готов уделять данной должности огромное количество времени\n\n"
    "Для успешного прохождения обзвона изучите данные разделы:\n"
    "• Правила и обязанности лидеров\n"
    "• Правила нападения на военную базу\n"
    "• Правила проведения собеседования</b></blockquote>"
)


def get_form_text(position: str) -> str:
    if position == "admin":
        return (
            "<b>Заполните заявление и отправьте его сюда в чат:</b>\n\n"
            "<code>"
            "1. Ваш игровой никнейм:\n"
            "2. Игровой уровень:\n"
            "3. Ваш возраст:\n"
            "4. Ваш часовой пояс:\n"
            "5. Ознакомлены ли вы с правилами проекта?:\n"
            "6. Ознакомлены ли вы с правилами Администрации?:\n"
            "7. Готовы ли выполнять суточную норму администрации?:"
            "</code>\n\n"
            "<b>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</b>"
        )
    elif position == "media":
        return (
            "<b>Заполните заявление и отправьте его сюда в чат:</b>\n\n"
            "<code>"
            "1. Ваш игровой никнейм:\n"
            "2. Игровой уровень:\n"
            "3. Ваш возраст:\n"
            "4. Ваш часовой пояс:\n"
            "5. Ознакомлены ли вы с правилами проекта?:\n"
            "6. Ознакомлены ли вы с правилами Медиа-администратора?:\n"
            "7. Готовы ли выполнять суточную норму Медиа-администратора?:"
            "</code>\n\n"
            "<b>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</b>"
        )
    elif position == "leader":
        return (
            "<b>Заполните заявление и отправьте его сюда в чат:</b>\n\n"
            "<code>"
            "1. Ваш никнейм:\n"
            "2. Игровой уровень:\n"
            "3. Имелись ли Варны / Баны?:\n"
            "4. Ваше имя:\n"
            "5. Ваш возраст:\n"
            "6. Ваш часовой пояс:\n"
            "7. Ваши улучшения:\n"
            "8. Были ли ранее лидером на нашем проекте?:\n"
            "9. Ваш средний суточный онлайн:\n"
            "10. Ссылка на ваш аккаунт телеграмм:"
            "</code>\n\n"
            "<b>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</b>"
        )
    return "<b>Форма не найдена</b>"



def get_open_status_text() -> str:
    settings = get_settings()
    admin_status = "Открыто" if settings.get("admin") else "Закрыто"
    media_status = "Открыто" if settings.get("media") else "Закрыто"
    leader = settings.get("leader", {})

    lines = []
    lines.append("<blockquote><b>Заявления на пост Администратора — " + admin_status + "\n"
                 "Заявления на пост Медиа-администратора — " + media_status + "</b></blockquote>\n")

    lines.append("<blockquote><b>Государственные организации:</b>\n")
    for org in GOS_ORGS:
        st = "Открыто" if leader.get(org) else "Закрыто"
        lines.append(f"<b>{org} — {st}</b>\n")
    lines.append("</blockquote>\n")

    lines.append("<blockquote><b>ОПГ:</b>\n")
    for org in OPG_ORGS:
        st = "Открыто" if leader.get(org) else "Закрыто"
        lines.append(f"<b>{org} — {st}</b>\n")
    lines.append("</blockquote>")

    return "".join(lines)


CLOSED_TEXT = (
    "<b>К сожалению, на данный пост заявки на данный момент закрыты.</b>\n"
    "<b>Мы сообщим при открытии набора.</b>"
)

SUCCESS_TEXT = (
    "<b>✅ Заявление успешно отправлено!</b>\n\n"
    "<b>Ожидайте ответа от старшей администрации проекта.</b>\n"
    "<b>Обычно рассмотрение занимает некоторое время.</b>\n"
    "<b>В случае успешного прохождения отбора вы будете приглашены в группу для дальнейшего прохождения обзвона.</b>\n"
    "<b>Администрация сообщит вам, прошли вы отбор или нет, в личные сообщения бота либо же вам напишут в личку!</b>"
)


async def broadcast_open(position_name: str):
    users = get_users()
    text = (
        f"<b>📢 Всем привет!</b>\n\n"
        f"<b>У нас для вас хорошие новости — открыты заявки на пост {position_name}!</b>\n\n"
        f"<b>Подать заявку можно прямо в этом боте.</b>"
    )
    for u in users:
        try:
            await bot.send_message(u["id"], text)
        except Exception:
            pass


# ==================== ХЕНДЛЕРЫ ====================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    if is_banned(user.id):
        await message.answer("<b>Вы заблокированы в этом боте.</b>")
        return
    add_user(user.id, user.username, user.full_name or "Без имени")
    full_name = user.full_name or user.username or "Игрок"
    is_admin = user.id == ADMIN_ID
    await message.answer(get_start_text(full_name), reply_markup=get_main_keyboard(is_admin))


@dp.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = callback.from_user
    full_name = user.full_name or user.username or "Игрок"
    is_admin = user.id == ADMIN_ID
    await callback.message.edit_text(get_start_text(full_name), reply_markup=get_main_keyboard(is_admin))
    await callback.answer()



@dp.callback_query(F.data == "view_open_status")
async def view_open_status(callback: CallbackQuery):
    text_msg = get_open_status_text()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
    ])
    await callback.message.edit_text(text_msg, reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data == "ignore")
async def ignore_cb(callback: CallbackQuery):
    await callback.answer()


@dp.callback_query(F.data == "apply_admin")
async def apply_admin(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = get_settings()
    if not settings.get("admin", True):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ]))
        await callback.answer()
        return
    await callback.message.edit_text(ADMIN_INFO_TEXT, reply_markup=get_continue_back_keyboard("continue_admin"))
    await callback.answer()


@dp.callback_query(F.data == "continue_admin")
async def continue_admin(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ApplicationForm.waiting_application)
    await state.update_data(position="admin", org=None)
    await callback.message.edit_text(get_form_text("admin"), reply_markup=get_form_back_keyboard("apply_admin"))
    await callback.answer()


@dp.callback_query(F.data == "apply_media")
async def apply_media(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = get_settings()
    if not settings.get("media", False):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ]))
        await callback.answer()
        return
    text = (
        "<blockquote><b>В данном разделе вы можете подать заявку на пост Медиа-администратора проекта Sakura Mobile.</b></blockquote>\n\n"
        "<b>Подробные требования будут добавлены позже.</b>"
    )
    await callback.message.edit_text(text, reply_markup=get_continue_back_keyboard("continue_media"))
    await callback.answer()


@dp.callback_query(F.data == "continue_media")
async def continue_media(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ApplicationForm.waiting_application)
    await state.update_data(position="media", org=None)
    await callback.message.edit_text(get_form_text("media"), reply_markup=get_form_back_keyboard("apply_media"))
    await callback.answer()


@dp.callback_query(F.data == "apply_leader")
async def apply_leader(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = get_settings()
    leader_settings = settings.get("leader", {})
    any_open = any(leader_settings.get(org, False) for org in ALL_LEADER_ORGS)
    if not any_open:
        await callback.message.edit_text(
            CLOSED_TEXT,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
            ])
        )
        await callback.answer()
        return
    await callback.message.edit_text(
        "<b>Выберите организацию, на которую хотите подать заявку:</b>",
        reply_markup=get_leader_orgs_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("leader_org:"))
async def leader_org_selected(callback: CallbackQuery, state: FSMContext):
    org = callback.data.split(":", 1)[1]
    settings = get_settings()
    leader_settings = settings.get("leader", {})
    if not leader_settings.get(org, False):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="apply_leader")]
        ]))
        await callback.answer()
        return
    text = LEADER_INFO_TEXT.format(org=org)
    await callback.message.edit_text(
        text,
        reply_markup=get_continue_back_keyboard(f"continue_leader:{org}", "apply_leader")
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("continue_leader:"))
async def continue_leader(callback: CallbackQuery, state: FSMContext):
    org = callback.data.split(":", 1)[1]
    await state.set_state(ApplicationForm.waiting_application)
    await state.update_data(position="leader", org=org)
    await callback.message.edit_text(
        get_form_text("leader"),
        reply_markup=get_form_back_keyboard(f"leader_org:{org}")
    )
    await callback.answer()


@dp.message(ApplicationForm.waiting_application)
async def process_application(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("<b>Пожалуйста, отправьте текстовое заявление.</b>")
        return
    user = message.from_user
    if is_banned(user.id):
        await message.answer("<b>Вы заблокированы в этом боте.</b>")
        await state.clear()
        return
    data = await state.get_data()
    position = data.get("position", "admin")
    org = data.get("org")

    # Проверка КД (2 часа на один и тот же пост/организацию)
    can_apply, remaining_sec = check_cooldown(user.id, position, org)
    if not can_apply:
        hours = remaining_sec // 3600
        minutes = (remaining_sec % 3600) // 60
        if hours > 0:
            time_str = f"{hours} ч. {minutes} мин."
        else:
            time_str = f"{minutes} мин."
        if position == "leader" and org:
            pos_label = f"Лидера ({org})"
        else:
            pos_label = {
                "admin": "Администратора",
                "media": "Медиа-админа",
                "leader": "Лидера"
            }.get(position, position)
        await message.answer(
            f"<b>⏳ Вы уже подавали заявку на {pos_label}.</b>\n"
            f"<b>Повторная подача будет доступна через {time_str}.</b>\n\n"
            f"<b>На другие посты/организации можно подавать без ограничений.</b>"
        )
        await state.clear()
        return

    apps = get_applications()
    app_id = f"{user.id}_{int(datetime.now().timestamp())}"
    application = {
        "id": app_id,
        "user_id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "text": message.text,
        "date": datetime.now().isoformat(),
        "status": "pending",
        "org": org
    }
    if position not in apps:
        apps[position] = []
    apps[position].append(application)
    save_applications(apps)
    set_cooldown(user.id, position, org)
    await message.answer(SUCCESS_TEXT)
    await state.clear()

    if position == "leader" and org:
        pos_name = f"Лидера ({org})"
    else:
        pos_names = {"admin": "Администратора", "media": "Медиа-админа", "leader": "Лидера"}
        pos_name = pos_names.get(position, position)
    username_str = f"@{user.username}" if user.username else "нет юзера"
    notify = (
        f"<b>📩 Новая заявка на {pos_name}</b>\n\n"
        f"<b>От:</b> {user.full_name} ({username_str})\n"
        f"<b>ID:</b> <code>{user.id}</code>\n\n"
        f"<b>Заявление:</b>\n"
        f"<b>{message.text}</b>"
    )
    try:
        await bot.send_message(ADMIN_ID, notify, reply_markup=get_app_action_keyboard(app_id, position, user.id, user.username, org))
    except Exception as e:
        logger.error(f"Не удалось уведомить админа: {e}")


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("<b>Действие отменено. Нажми /start чтобы начать заново.</b>")


@dp.message(Command("panel"))
async def cmd_panel(message: Message, state: FSMContext):
    await state.clear()
    if message.from_user.id != ADMIN_ID:
        await message.answer("<b>Нет доступа.</b>")
        return
    await message.answer(
        "<b>⚙️ Панель управления Sakura Mobile</b>\n\nВыберите действие:",
        reply_markup=get_admin_panel_keyboard()
    )


@dp.callback_query(F.data == "admin_panel")
async def admin_panel(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(
        "<b>⚙️ Панель управления Sakura Mobile</b>\n\nВыберите действие:",
        reply_markup=get_admin_panel_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data == "close_panel")
async def close_panel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = callback.from_user
    full_name = user.full_name or user.username or "Игрок"
    await callback.message.edit_text(get_start_text(full_name), reply_markup=get_main_keyboard(True))
    await callback.answer()


@dp.callback_query(F.data == "admin_view_leader")
async def admin_view_leader(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.edit_text(
        "<b>📋 Заявки на Лидера — выберите организацию:</b>",
        reply_markup=get_admin_leader_view_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("view_leader_org:"))
async def view_leader_org(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    org = callback.data.split(":", 1)[1]
    apps = get_applications()
    leader_apps = [a for a in apps.get("leader", []) if a.get("status") == "pending" and a.get("org") == org]
    if not leader_apps:
        await callback.answer(f"Нет активных заявок на {org}", show_alert=True)
        return
    await callback.message.answer(f"<b>📋 Заявки на Лидера ({org}) — {len(leader_apps)} шт.:</b>")
    for app in leader_apps:
        username_str = f"@{app['username']}" if app.get("username") else "нет юзера"
        text = (
            f"<b>Заявка ID:</b> <code>{app['id']}</code>\n"
            f"<b>От:</b> {app.get('full_name', '—')} ({username_str})\n"
            f"<b>User ID:</b> <code>{app['user_id']}</code>\n"
            f"<b>Организация:</b> {org}\n"
            f"<b>Дата:</b> {app.get('date', '—')[:19].replace('T', ' ')}\n\n"
            f"<b>Текст заявления:</b>\n<b>{app['text']}</b>"
        )
        await callback.message.answer(text, reply_markup=get_app_action_keyboard(app["id"], "leader", app.get("user_id"), app.get("username"), app.get("org")))
    await callback.answer()


@dp.callback_query(F.data == "view_apps_leader_all")
async def view_apps_leader_all(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    apps = get_applications()
    leader_apps = [a for a in apps.get("leader", []) if a.get("status") == "pending"]
    if not leader_apps:
        await callback.answer("Нет активных заявок на Лидера", show_alert=True)
        return
    await callback.message.answer(f"<b>📋 Все заявки на Лидера — {len(leader_apps)} шт.:</b>")
    for app in leader_apps:
        username_str = f"@{app['username']}" if app.get("username") else "нет юзера"
        org = app.get("org", "—")
        text = (
            f"<b>Заявка ID:</b> <code>{app['id']}</code>\n"
            f"<b>От:</b> {app.get('full_name', '—')} ({username_str})\n"
            f"<b>User ID:</b> <code>{app['user_id']}</code>\n"
            f"<b>Организация:</b> {org}\n"
            f"<b>Дата:</b> {app.get('date', '—')[:19].replace('T', ' ')}\n\n"
            f"<b>Текст заявления:</b>\n<b>{app['text']}</b>"
        )
        await callback.message.answer(text, reply_markup=get_app_action_keyboard(app["id"], "leader", app.get("user_id"), app.get("username"), app.get("org")))
    await callback.answer()


@dp.callback_query(F.data.in_({"view_apps_admin", "view_apps_media"}))
async def view_apps_simple(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    position = "admin" if "admin" in callback.data else "media"
    apps = get_applications()
    pos_apps = [a for a in apps.get(position, []) if a.get("status") == "pending"]
    pos_names = {"admin": "Администратора", "media": "Медиа-админа"}
    if not pos_apps:
        await callback.answer(f"Нет активных заявок на {pos_names[position]}", show_alert=True)
        return
    await callback.message.answer(f"<b>📋 Заявки на {pos_names[position]} — {len(pos_apps)} шт.:</b>")
    for app in pos_apps:
        username_str = f"@{app['username']}" if app.get("username") else "нет юзера"
        text = (
            f"<b>Заявка ID:</b> <code>{app['id']}</code>\n"
            f"<b>От:</b> {app.get('full_name', '—')} ({username_str})\n"
            f"<b>User ID:</b> <code>{app['user_id']}</code>\n"
            f"<b>Дата:</b> {app.get('date', '—')[:19].replace('T', ' ')}\n\n"
            f"<b>Текст заявления:</b>\n<b>{app['text']}</b>"
        )
        await callback.message.answer(text, reply_markup=get_app_action_keyboard(app["id"], position, app.get("user_id"), app.get("username"), app.get("org")))
    await callback.answer()


@dp.callback_query(F.data.startswith("approve:") | F.data.startswith("reject:"))
async def process_decision(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    parts = callback.data.split(":")
    action = parts[0]
    position = parts[1]
    app_id = parts[2]
    apps = get_applications()
    position_apps = apps.get(position, [])
    app = next((a for a in position_apps if a["id"] == app_id), None)
    if not app or app.get("status") != "pending":
        await callback.answer("Заявка не найдена или уже обработана.", show_alert=True)
        return
    org = app.get("org")
    if position == "leader" and org:
        pos_name = f"Лидера ({org})"
    else:
        pos_names = {"admin": "Администратора", "media": "Медиа-админа", "leader": "Лидера"}
        pos_name = pos_names.get(position, position)

    if action == "approve":
        app["status"] = "approved"
        user_text = (
            f"<b>Привет!</b>\n\n"
            f"<b>Ты прошёл отбор на пост {pos_name}.</b>\n"
            f"<b>Ожидай, с тобой свяжется старшая Администрация сервера для дальнейшего прохождения обзвона.</b>"
        )
        admin_note = f"✅ Заявка <b>одобрена</b>."
    else:
        app["status"] = "rejected"
        user_text = (
            f"<b>Привет!</b>\n\n"
            f"<b>Твоя заявка на {pos_name} не соответствует критериям.</b>\n"
            f"<b>Отказано. Попробуй в следующий раз подать новую заявку.</b>"
        )
        admin_note = f"❌ Заявка <b>отклонена</b>."

    save_applications(apps)

    try:
        await bot.send_message(app["user_id"], user_text)
    except Exception as e:
        logger.error(f"Не удалось отправить сообщение пользователю: {e}")
        admin_note += "\n⚠️ Не удалось отправить сообщение пользователю."

    # После решения оставляем кнопку "Написать игроку"
    new_text = callback.message.html_text + f"\n\n{admin_note}"
    kb = None
    if action == "approve":
        kb = get_app_action_keyboard(
            app_id, position,
            app.get("user_id"), app.get("username"), app.get("org")
        )
        # Убираем кнопки Одобрить/Отказать, оставляем только "Написать"
        from urllib.parse import quote
        only_write = []
        if app.get("username"):
            template = (
                f"Привет, ты прошёл отбор на пост {pos_name}.\n"
                f"Заходи пока что в эту группу — (ссылка будет позже).\n"
                f"Дату и время обзвона сообщу скоро."
            )
            url = f"https://t.me/{app['username']}?text={quote(template)}"
            only_write = [[InlineKeyboardButton(text="✉️ Написать игроку", url=url)]]
        elif app.get("user_id"):
            only_write = [[InlineKeyboardButton(text="✉️ Написать игроку", url=f"tg://user?id={app['user_id']}")]]
        kb = InlineKeyboardMarkup(inline_keyboard=only_write) if only_write else None

    try:
        await callback.message.edit_text(new_text, reply_markup=kb)
    except Exception:
        await callback.message.answer(admin_note)
    await callback.answer("Готово!")


@dp.callback_query(F.data == "toggle_admin")
async def toggle_admin(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    settings = get_settings()
    settings["admin"] = not settings.get("admin", True)
    save_settings(settings)
    if settings["admin"]:
        await broadcast_open("Администратора")
        await callback.answer("Набор на Администратора открыт + рассылка", show_alert=True)
    else:
        await callback.answer("Набор на Администратора закрыт", show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=get_admin_panel_keyboard())


@dp.callback_query(F.data == "toggle_media")
async def toggle_media(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    settings = get_settings()
    settings["media"] = not settings.get("media", False)
    save_settings(settings)
    if settings["media"]:
        await broadcast_open("Медиа-администратора")
        await callback.answer("Набор на Медиа открыт + рассылка", show_alert=True)
    else:
        await callback.answer("Набор на Медиа закрыт", show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=get_admin_panel_keyboard())


@dp.callback_query(F.data == "admin_leader_toggle_menu")
async def admin_leader_toggle_menu(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.edit_text(
        "<b>👑 Управление набором на Лидера</b>\n\n"
        "Нажми на организацию, чтобы открыть/закрыть набор.\n"
        "При открытии всем уйдёт уведомление.",
        reply_markup=get_leader_toggle_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("toggle_leader_org:"))
async def toggle_leader_org(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    org = callback.data.split(":", 1)[1]
    settings = get_settings()
    if "leader" not in settings or not isinstance(settings["leader"], dict):
        settings["leader"] = {o: False for o in ALL_LEADER_ORGS}
    current = settings["leader"].get(org, False)
    settings["leader"][org] = not current
    save_settings(settings)
    if settings["leader"][org]:
        await broadcast_open(f"Лидера ({org})")
        await callback.answer(f"Набор на {org} открыт + рассылка", show_alert=True)
    else:
        await callback.answer(f"Набор на {org} закрыт", show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=get_leader_toggle_keyboard())


@dp.callback_query(F.data == "ban_user")
async def ban_user_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminStates.waiting_ban_username)
    await callback.message.answer(
        "<b>🚫 Бан пользователя</b>\n\nОтправь юзернейм (без @) или ID.\n/cancel — отмена."
    )
    await callback.answer()


@dp.message(AdminStates.waiting_ban_username)
async def ban_username_received(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    text = message.text.strip().lstrip("@")
    await state.update_data(ban_target=text)
    await state.set_state(AdminStates.waiting_ban_days)
    await message.answer(
        f"<b>Цель:</b> {text}\n\nОтправь количество дней бана.\nИли 0 / перм для перманентного.\n/cancel — отмена."
    )


@dp.message(AdminStates.waiting_ban_days)
async def ban_days_received(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    data = await state.get_data()
    target = data.get("ban_target")
    days_text = message.text.strip().lower()
    if days_text in ("0", "перм", "perm", "permanent", "навсегда"):
        until = None
        days_str = "навсегда"
    else:
        try:
            days = int(days_text)
            if days <= 0:
                raise ValueError
            until = (datetime.now() + timedelta(days=days)).isoformat()
            days_str = f"{days} дн."
        except ValueError:
            await message.answer("<b>Некорректное число. Попробуй ещё раз или /cancel</b>")
            return
    user_id = None
    username = None
    users = get_users()
    if target.isdigit():
        user_id = int(target)
        for u in users:
            if u["id"] == user_id:
                username = u.get("username")
                break
    else:
        for u in users:
            if u.get("username") and u["username"].lower() == target.lower():
                user_id = u["id"]
                username = u["username"]
                break
    if not user_id:
        await message.answer(f"<b>Пользователь «{target}» не найден. Он должен хотя бы раз написать /start.</b>")
        await state.clear()
        return
    bans = get_bans()
    bans[str(user_id)] = {"username": username, "until": until, "date": datetime.now().isoformat()}
    save_bans(bans)
    await message.answer(f"<b>✅ Забанен</b>\nID: <code>{user_id}</code>\nЮзер: @{username or '—'}\nСрок: {days_str}")
    await state.clear()
    try:
        await bot.send_message(user_id, "<b>Вы были заблокированы в боте Sakura Mobile.</b>")
    except Exception:
        pass


@dp.callback_query(F.data == "unban_user")
async def unban_user_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminStates.waiting_unban_username)
    await callback.message.answer("<b>✅ Разбан</b>\n\nОтправь юзернейм (без @) или ID.\n/cancel — отмена.")
    await callback.answer()


@dp.message(AdminStates.waiting_unban_username)
async def unban_username_received(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    target = message.text.strip().lstrip("@")
    bans = get_bans()
    users = get_users()
    user_id = None
    if target.isdigit():
        user_id = target
    else:
        for u in users:
            if u.get("username") and u["username"].lower() == target.lower():
                user_id = str(u["id"])
                break
        if not user_id:
            for uid, info in bans.items():
                if info.get("username") and info["username"].lower() == target.lower():
                    user_id = uid
                    break
    if not user_id or user_id not in bans:
        await message.answer(f"<b>Пользователь «{target}» не найден в банах.</b>")
        await state.clear()
        return
    del bans[user_id]
    save_bans(bans)
    await message.answer(f"<b>✅ Пользователь <code>{user_id}</code> разбанен.</b>")
    await state.clear()
    try:
        await bot.send_message(int(user_id), "<b>Вы были разблокированы в боте Sakura Mobile.</b>")
    except Exception:
        pass


# ==================== TELEGRAM MINI APP ====================
def validate_webapp_init_data(init_data: str) -> dict:
    """Проверяет подпись Telegram WebApp initData и возвращает проверенные поля."""
    if not init_data or not BOT_TOKEN:
        raise ValueError("Отсутствуют данные авторизации Telegram")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise ValueError("Нет подписи Telegram")
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    calculated = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        raise ValueError("Неверная подпись Telegram")
    auth_date = int(pairs.get("auth_date", "0"))
    age = int(time.time()) - auth_date
    if not auth_date or age > 86400 or age < -60:
        raise ValueError("Срок авторизации истёк. Закройте и снова откройте Mini App")
    user_data = json.loads(pairs.get("user", "{}"))
    if not user_data.get("id"):
        raise ValueError("Не удалось определить пользователя Telegram")
    return user_data


def webapp_user(request):
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    return validate_webapp_init_data(init_data)


@web.middleware
async def miniapp_auth_middleware(request, handler):
    if request.path.startswith("/api/"):
        try:
            request["tg_user"] = webapp_user(request)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=401)
        uid = int(request["tg_user"]["id"])
        if is_banned(uid):
            return web.json_response({"error": "Доступ к боту заблокирован"}, status=403)
    return await handler(request)


def _position_label(position, org=None):
    if position == "leader" and org:
        return f"Лидер — {org}"
    return {"admin": "Администратор", "media": "Медиа-администратор", "leader": "Лидер"}.get(position, position)


async def miniapp_index(request):
    return web.Response(text=MINI_APP_HTML, content_type="text/html", charset="utf-8")


async def miniapp_asset(request):
    name = request.match_info.get("name", "")
    # Frontend assets are embedded in bot.py; no external files are read.
    assets = {
        "app.js": (MINI_APP_JS, "application/javascript"),
        "style.css": (MINI_APP_CSS, "text/css"),
    }
    if name not in assets:
        raise web.HTTPNotFound()
    content, content_type = assets[name]
    return web.Response(text=content, content_type=content_type, charset="utf-8")


async def miniapp_bootstrap(request):
    tg = request["tg_user"]
    uid = int(tg["id"])
    add_user(uid, tg.get("username"), tg.get("first_name", "Игрок") + (" " + tg.get("last_name", "") if tg.get("last_name") else ""))
    apps_data = get_applications()
    mine = []
    for position, items in apps_data.items():
        for app in items:
            if int(app.get("user_id", 0)) == uid:
                mine.append({"id": app.get("id"), "position": position, "label": _position_label(position, app.get("org")), "org": app.get("org"), "text": app.get("text", ""), "date": app.get("date"), "status": app.get("status", "pending")})
    mine.sort(key=lambda a: a.get("date") or "", reverse=True)
    settings = get_settings()
    orgs = [{"name": org, "open": bool(settings.get("leader", {}).get(org, False))} for org in ALL_LEADER_ORGS]
    result = {
        "user": {"id": uid, "username": tg.get("username"), "name": (tg.get("first_name", "") + " " + tg.get("last_name", "")).strip() or "Игрок", "is_admin": uid == ADMIN_ID},
        "applications": mine,
        "open_positions": {"admin": bool(settings.get("admin")), "media": bool(settings.get("media")), "leader": orgs},
        "organizations": orgs,
        "news": [{"title": "Добро пожаловать в Sakura Mobile", "text": "Следите за объявлениями проекта. Новые новости будут публиковаться здесь.", "date": datetime.now().date().isoformat()}],
    }
    if uid == ADMIN_ID:
        all_apps = [(pos, a) for pos, items in apps_data.items() for a in items]
        result["admin"] = {
            "total": len(all_apps),
            "pending": sum(1 for _, a in all_apps if a.get("status") == "pending"),
            "approved": sum(1 for _, a in all_apps if a.get("status") == "approved"),
            "rejected": sum(1 for _, a in all_apps if a.get("status") == "rejected"),
            "users": len(get_users()),
            "bans": len(get_bans()),
            "applications": [{"id": a.get("id"), "user_id": a.get("user_id"), "full_name": a.get("full_name"), "username": a.get("username"), "position": pos, "label": _position_label(pos, a.get("org")), "org": a.get("org"), "text": a.get("text", ""), "date": a.get("date"), "status": a.get("status", "pending")} for pos, a in all_apps],
        }
    return web.json_response(result)


async def miniapp_submit_application(request):
    tg = request["tg_user"]
    uid = int(tg["id"])
    payload = await request.json()
    position = str(payload.get("position", ""))
    org = payload.get("org")
    text_value = str(payload.get("text", "")).strip()
    if position not in {"admin", "media", "leader"}:
        return web.json_response({"error": "Неизвестная должность"}, status=400)
    if not text_value or len(text_value) > 5000:
        return web.json_response({"error": "Заполните заявление (до 5000 символов)"}, status=400)
    settings = get_settings()
    if position == "admin" and not settings.get("admin", True):
        return web.json_response({"error": "Набор на администратора закрыт"}, status=400)
    if position == "media" and not settings.get("media", False):
        return web.json_response({"error": "Набор на медиа-администратора закрыт"}, status=400)
    if position == "leader" and (org not in ALL_LEADER_ORGS or not settings.get("leader", {}).get(org, False)):
        return web.json_response({"error": "Набор в выбранную организацию закрыт"}, status=400)
    can_apply, remaining = check_cooldown(uid, position, org)
    if not can_apply:
        return web.json_response({"error": f"Повторная подача будет доступна через {remaining // 3600} ч. {(remaining % 3600) // 60} мин."}, status=429)
    apps = get_applications()
    app_id = f"{uid}_{int(datetime.now().timestamp())}"
    username = tg.get("username")
    full_name = (tg.get("first_name", "") + " " + tg.get("last_name", "")).strip() or "Игрок"
    app = {"id": app_id, "user_id": uid, "username": username, "full_name": full_name, "text": text_value, "date": datetime.now().isoformat(), "status": "pending", "org": org}
    apps.setdefault(position, []).append(app)
    save_applications(apps)
    set_cooldown(uid, position, org)
    notify = (f"<b>📩 Новая заявка на {_position_label(position, org)}</b>\n\n<b>От:</b> {full_name} (@{username or 'нет юзера'})\n<b>ID:</b> <code>{uid}</code>\n\n<b>Заявление:</b>\n{ text_value }")
    try:
        await bot.send_message(ADMIN_ID, notify, reply_markup=get_app_action_keyboard(app_id, position, uid, username, org))
    except Exception as exc:
        logger.error("Не удалось уведомить админа о Mini App заявке: %s", exc)
    return web.json_response({"ok": True, "id": app_id})


async def miniapp_admin_decision(request):
    tg = request["tg_user"]
    if int(tg["id"]) != ADMIN_ID:
        return web.json_response({"error": "Нет доступа"}, status=403)
    payload = await request.json()
    action, position, app_id = payload.get("action"), payload.get("position"), payload.get("id")
    if action not in {"approve", "reject"} or position not in {"admin", "media", "leader"}:
        return web.json_response({"error": "Некорректное действие"}, status=400)
    apps = get_applications()
    app = next((a for a in apps.get(position, []) if a.get("id") == app_id), None)
    if not app or app.get("status") != "pending":
        return web.json_response({"error": "Заявка не найдена или уже обработана"}, status=404)
    app["status"] = "approved" if action == "approve" else "rejected"
    app["decision_date"] = datetime.now().isoformat()
    save_applications(apps)
    label = _position_label(position, app.get("org"))
    message = (f"<b>Привет!</b>\n\n<b>Ты прошёл отбор на пост {label}.</b>\nОжидай дальнейшей связи от старшей администрации." if action == "approve" else f"<b>Привет!</b>\n\n<b>Твоя заявка на {label} отклонена.</b>")
    try:
        await bot.send_message(int(app["user_id"]), message)
    except Exception as exc:
        logger.warning("Не удалось уведомить пользователя о решении: %s", exc)
    return web.json_response({"ok": True, "status": app["status"]})


async def miniapp_admin_toggle(request):
    tg = request["tg_user"]
    if int(tg["id"]) != ADMIN_ID:
        return web.json_response({"error": "Нет доступа"}, status=403)
    payload = await request.json()
    kind, org = payload.get("kind"), payload.get("org")
    settings = get_settings()
    if kind == "admin":
        settings["admin"] = not bool(settings.get("admin", True))
        opened = settings["admin"]
        label = "Администратора"
    elif kind == "media":
        settings["media"] = not bool(settings.get("media", False))
        opened = settings["media"]
        label = "Медиа-администратора"
    elif kind == "leader" and org in ALL_LEADER_ORGS:
        settings.setdefault("leader", {})[org] = not bool(settings.get("leader", {}).get(org, False))
        opened = settings["leader"][org]
        label = f"Лидера ({org})"
    else:
        return web.json_response({"error": "Неизвестный тип набора"}, status=400)
    save_settings(settings)
    if opened:
        await broadcast_open(label)
    return web.json_response({"ok": True, "open": opened})


def create_miniapp_server():
    app = web.Application(middlewares=[miniapp_auth_middleware])
    app.router.add_get("/", miniapp_index)
    app.router.add_get("/{name}", miniapp_asset)
    app.router.add_get("/api/bootstrap", miniapp_bootstrap)
    app.router.add_post("/api/applications", miniapp_submit_application)
    app.router.add_post("/api/admin/decision", miniapp_admin_decision)
    app.router.add_post("/api/admin/toggle", miniapp_admin_toggle)
    return app


async def main():
    logger.info("Бот Sakura Mobile запускается...")
    # Кнопка меню (три полоски) рядом с полем ввода
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню / Начать"),
        BotCommand(command="panel", description="Панель управления (только админ)"),
        BotCommand(command="cancel", description="Отменить текущее действие"),
    ])
    runner = None
    if MINI_APP_URL:
        runner = web.AppRunner(create_miniapp_server())
        await runner.setup()
        site = web.TCPSite(runner, WEBAPP_HOST, WEBAPP_PORT)
        await site.start()
        logger.info("Sakura Mini App API запущен на %s:%s", WEBAPP_HOST, WEBAPP_PORT)
    else:
        logger.warning("MINI_APP_URL не задан: кнопка Mini App не будет показана")
    try:
        await dp.start_polling(bot)
    finally:
        if runner:
            await runner.cleanup()


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
