from __future__ import annotations

import html as html_lib
import unicodedata
from collections import defaultdict
from datetime import date, datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from .netia import Channel, Program, WARSAW

GROUP_DEFS = [
    ("sport", "SPORT", ("Sport",)),
    ("wiadomosci", "WIADOMOŚCI", ("News",)),
    ("filmy", "FILMY I SERIALE", ("Filmy i seriale",)),
    ("dzieci", "DZIECI I RODZINA", ("Familijny",)),
    ("dokument", "DOKUMENT", ("Dokument",)),
    ("lifestyle", "LIFESTYLE", ("Lifestyle",)),
    ("kulinaria", "KULINARIA", ("Kulinaria",)),
    ("muzyka", "MUZYKA", ("Muzyczny",)),
    ("rozrywka", "ROZRYWKA", ("Rozrywka",)),
    ("ogolne", "OGÓLNE", ("Ogólny",)),
    ("inne", "INNE", ()),
]

WEEKDAYS = [
    "poniedziałek",
    "wtorek",
    "środa",
    "czwartek",
    "piątek",
    "sobota",
    "niedziela",
]
MONTHS = [
    "stycznia",
    "lutego",
    "marca",
    "kwietnia",
    "maja",
    "czerwca",
    "lipca",
    "sierpnia",
    "września",
    "października",
    "listopada",
    "grudnia",
]


def esc(value: object) -> str:
    return html_lib.escape(str(value), quote=True)


def polish_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold().replace("ł", "l"))
    return "".join(char for char in normalized if not unicodedata.combining(char))


def polish_date(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]} {day.year}"


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold().replace("ł", "l"))
    ascii_value = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    parts = []
    last_was_separator = True
    for char in ascii_value:
        if char.isalnum():
            parts.append(char)
            last_was_separator = False
        elif not last_was_separator:
            parts.append("-")
            last_was_separator = True
    return "".join(parts).strip("-")


def netia_channel_url(channel: Channel) -> str:
    slug = slugify(channel.title) or "kanal"
    return (
        f"https://go.netia.pl/kanaly-tv/{slug}/{channel.id}/ogladaj"
        "?autoplay=true"
    )


def channel_group(channel: Channel) -> tuple[str, str]:
    genres = set(channel.genres)
    for key, label, markers in GROUP_DEFS:
        if markers and any(marker in genres for marker in markers):
            return key, label
    return "inne", "INNE"


def grouped_channels(channels: list[Channel]) -> dict[str, list[Channel]]:
    groups: dict[str, list[Channel]] = defaultdict(list)
    for channel in sorted(channels, key=lambda item: polish_key(item.title)):
        key, _ = channel_group(channel)
        groups[key].append(channel)
    return dict(groups)


def local_time(value: datetime) -> str:
    return value.astimezone(WARSAW).strftime("%H:%M")


def render_program(program: Program, *, archive: bool = False, day: date | None = None) -> str:
    start = program.start.astimezone(WARSAW)
    end = program.end.astimezone(WARSAW)
    day = day or start.date()
    start_minutes = (start.date() - day).days * 1440 + start.hour * 60 + start.minute
    end_minutes = (end.date() - day).days * 1440 + end.hour * 60 + end.minute
    end_minutes = max(end_minutes, start_minutes + 1)
    minutes = max(1, round((program.end - program.start).total_seconds() / 60))
    badges = []
    if program.live:
        badges.append('<span class="badge live">na żywo</span>')
    if program.catch_up:
        badges.append('<span class="badge catchup">catch-up</span>')
    badges.append(f'<span class="badge duration">{minutes} min</span>')

    search = polish_key(f"{program.title} {program.description}")
    description = esc(program.description).replace("\n", "<br>")
    description_html = f"<p>{description}</p>" if program.description else "<p class=\"muted\">Brak opisu.</p>"
    title = esc(program.title)
    if archive:
        catch_up_id = quote(program.raw['catchUpId'], safe='')
        url = f'https://go.netia.pl/powtorki/{catch_up_id}/ogladaj?autoplay=true'
        title = f'<a class="channel-title-link" href="{esc(url)}" title="Ctrl+klik: otwórz w nowej karcie">{title}</a>'
    return (
        f'<details class="program" data-start="{esc(program.start.isoformat())}" '
        f'data-end="{esc(program.end.isoformat())}" data-start-minute="{start_minutes}" '
        f'data-end-minute="{end_minutes}" data-search="{esc(search)}">'
        f"<summary>"
        f'<span class="time">{local_time(program.start)}–{local_time(program.end)}</span>'
        f'<span class="program-title">{title}</span>'
        f'<span class="badges">{"".join(badges)}</span>'
        f"</summary>"
        f"{description_html}"
        f"</details>"
    )


def render_channel(channel: Channel, programs: list[Program], *, archive: bool = False, day: date | None = None) -> str:
    _, group_label = channel_group(channel)
    logo = (
        f'<img src="{esc(channel.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer">'
        if channel.logo
        else '<span class="logo-placeholder">TV</span>'
    )
    genres = ", ".join(channel.genres) if channel.genres else group_label
    search = polish_key(f"{channel.title} {genres}")
    if programs:
        programs_html = "".join(render_program(program, archive=archive, day=day) for program in programs)
    else:
        programs_html = '<div class="empty-program">Brak danych ramówki dla tego kanału.</div>'

    channel_url = netia_channel_url(channel)
    return (
        f'<article class="channel" data-search="{esc(search)}">'
        f'<header class="channel-header">{logo}'
        f'<div><h3><a class="channel-title-link" href="{esc(channel_url)}" '
        f'target="_blank" rel="noopener noreferrer" '
        f'title="Otwórz {esc(channel.title)} w Netia GO">{esc(channel.title)}</a></h3>'
        f'<p>{esc(genres)}</p></div>'
        f"</header>"
        f'<div class="programs">{programs_html}</div>'
        f"</article>"
    )


def render_day(
    day: date,
    day_key: str,
    groups: dict[str, list[Channel]],
    epg_for_day: dict[str, list[Program]],
    *,
    active: bool,
    archive: bool = False,
) -> str:
    if archive:
        epg_for_day = {
            channel_id: [
                program
                for program in programs
                if program.catch_up
                and isinstance(program.raw.get('catchUpId'), str)
                and program.raw['catchUpId'].strip()
            ]
            for channel_id, programs in epg_for_day.items()
        }
    parts = [
        f'<section class="day-panel{" active" if active else ""}" id="day-{esc(day_key)}" data-day="{esc(day_key)}">'
    ]
    for group_key, group_label, _ in GROUP_DEFS:
        channels = groups.get(group_key) or []
        if archive:
            channels = [channel for channel in channels if epg_for_day.get(channel.id)]
        if not channels:
            continue
        parts.append(
            f'<section class="group" data-group="{esc(group_key)}">'
            f'<h2><span>{esc(group_label)}</span><small>{len(channels)} kanałów</small></h2>'
            f'<div class="channel-grid">'
        )
        for channel in channels:
            parts.append(
                render_channel(
                    channel, epg_for_day.get(channel.id) or [], archive=archive, day=day
                )
            )
        parts.append("</div></section>")
    if archive and len(parts) == 1:
        parts.append('<p class="empty-state">Brak audycji Catch Up w tym dniu.</p>')
    parts.append("</section>")
    return "".join(parts)


CSS = r"""
:root{color-scheme:dark;--bg:#0b0d12;--panel:#151923;--panel2:#1d2330;--text:#f4f6fb;--muted:#aab2c3;--line:#2c3547;--accent:#ffcf33;--accent2:#65d6ff;--live:#ff5d73;--shadow:0 12px 32px rgba(0,0,0,.28)}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:radial-gradient(circle at top left,#1d2940 0,#0b0d12 36rem),var(--bg);color:var(--text);font-family:Inter,Segoe UI,Roboto,Arial,sans-serif;line-height:1.45}.page{width:min(1720px,100%);margin:auto;padding:28px clamp(14px,2.5vw,42px) 60px}.hero{padding:26px 0 18px}.eyebrow{color:var(--accent);font-size:.8rem;font-weight:800;letter-spacing:.14em;text-transform:uppercase}h1{font-size:clamp(2rem,4vw,4rem);line-height:1.02;margin:.25rem 0 .65rem}.subtitle{max-width:980px;color:var(--muted);font-size:1.05rem}.meta{display:flex;flex-wrap:wrap;gap:10px;margin-top:18px}.meta span,.notice{border:1px solid var(--line);border-radius:999px;background:rgba(255,255,255,.045);padding:7px 12px;color:#dbe2f0;font-size:.9rem}.notice{display:block;border-radius:14px;margin-top:14px;border-color:#7a5c22;color:#ffe2a1}.controls{position:sticky;top:0;z-index:20;margin:10px calc(clamp(14px,2.5vw,42px)*-1);padding:12px clamp(14px,2.5vw,42px);background:rgba(11,13,18,.9);backdrop-filter:blur(14px);border-block:1px solid rgba(255,255,255,.08)}.controls-row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.tabs{display:flex;flex-wrap:wrap;gap:8px}.tabs button,.group-filter button,.time-filter button{border:1px solid var(--line);background:var(--panel);color:var(--text);border-radius:999px;padding:9px 14px;font-weight:750;cursor:pointer}.tabs button.active,.group-filter button.active,.time-filter button.active{background:var(--accent);border-color:var(--accent);color:#191300}.search{flex:1 1 280px;min-width:220px}.search input{width:100%;border:1px solid var(--line);background:#0f131c;color:var(--text);border-radius:999px;padding:11px 16px;font-size:1rem}.archive-note{margin:9px 0 0;color:var(--muted);font-size:.82rem}.group-filter,.time-filter{display:flex;gap:7px;flex-wrap:wrap;margin-top:11px}.group-filter button,.time-filter button{font-size:.82rem;padding:7px 10px;color:#dbe2f0}.group-filter button.active,.time-filter button.active{color:#191300}.day-panel{display:none}.day-panel.active{display:block}.group{margin-top:30px}.group.is-hidden{display:none}.group>h2{display:flex;align-items:end;gap:12px;border-bottom:1px solid var(--line);padding-bottom:9px;margin:0 0 15px;font-size:1.35rem;letter-spacing:.04em}.group>h2 small{color:var(--muted);font-size:.82rem;font-weight:600}.channel-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(440px,100%),1fr));gap:15px}.channel{background:linear-gradient(180deg,rgba(255,255,255,.045),rgba(255,255,255,.018)),var(--panel);border:1px solid rgba(255,255,255,.09);border-radius:18px;box-shadow:var(--shadow);overflow:hidden}.channel.hidden-by-search{display:none}.channel-header{display:flex;align-items:center;gap:14px;min-height:84px;padding:15px 16px;background:rgba(0,0,0,.16);border-bottom:1px solid rgba(255,255,255,.07)}.channel-header img{width:96px;height:46px;object-fit:contain;flex:0 0 auto}.logo-placeholder{display:grid;place-items:center;width:76px;height:42px;border-radius:8px;background:var(--panel2);color:var(--muted);font-weight:900}.channel-header h3{margin:0;font-size:1.08rem}.channel-title-link{color:inherit;text-decoration:none}.channel-title-link:hover{color:var(--accent);text-decoration:underline;text-underline-offset:3px}.channel-header p{margin:2px 0 0;color:var(--muted);font-size:.83rem}.programs{padding:6px 8px 10px}.program{border-radius:11px;margin:4px 0;background:rgba(255,255,255,.025)}.program.hidden-by-search,.program.hidden-by-time{display:none}.program summary{display:grid;grid-template-columns:92px minmax(0,1fr) auto;gap:10px;align-items:center;list-style:none;cursor:pointer;padding:9px 10px}.program summary::-webkit-details-marker{display:none}.program summary:hover{border-radius:11px;background:rgba(255,255,255,.045)}.program.current{outline:1px solid rgba(255,207,51,.7);background:rgba(255,207,51,.065)}.program.current .program-title::after{content:"TERAZ";color:#151000;background:var(--accent);border-radius:5px;font-size:.62rem;font-weight:900;letter-spacing:.05em;margin-left:8px;padding:2px 5px;vertical-align:1px}.time{font-variant-numeric:tabular-nums;color:var(--accent2);font-weight:800;font-size:.91rem}.program-title{font-weight:700}.badges{display:flex;gap:4px;align-items:center;justify-content:end;flex-wrap:wrap}.badge{border-radius:999px;padding:2px 6px;background:#293144;color:#aeb8cc;font-size:.66rem;font-weight:800;text-transform:uppercase;white-space:nowrap}.badge.live{background:rgba(255,93,115,.17);color:#ff9aad}.badge.catchup{background:rgba(101,214,255,.14);color:#91e2ff}.badge.duration{background:transparent;border:1px solid #303a4f}.program p{margin:0;padding:2px 12px 12px 112px;color:#c4ccdb;font-size:.9rem}.empty-program{padding:14px 12px;color:var(--muted);font-style:italic}.muted{color:var(--muted)}footer{margin-top:34px;color:var(--muted);font-size:.84rem;border-top:1px solid var(--line);padding-top:16px}.empty-state{color:var(--muted);padding:24px}@media(max-width:720px){.program summary{grid-template-columns:78px 1fr}.badges{grid-column:2;justify-content:start}.program p{padding-left:12px}.channel-grid{grid-template-columns:1fr}.controls{position:static}}@media print{body{background:#fff;color:#000}.controls,.search,.group-filter{display:none!important}.day-panel{display:block}.channel{break-inside:avoid;box-shadow:none}.program p{color:#333}}
"""

JS = r"""
let activeGroup=document.querySelector('[data-group-button="filmy"]')?'filmy':'all';
const warsawHour=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Warsaw',hour:'numeric',hourCycle:'h23'});
const hour=Number(warsawHour.format(new Date()));
let activeTimeRange=hour<6?'night':hour<12?'morning':hour<18?'afternoon':'evening';
const TIME_RANGES={morning:[360,720],afternoon:[720,1080],evening:[1080,1440],night:[0,360]};
function matchesTime(program){
  if(activeTimeRange==='all')return true;
  const range=TIME_RANGES[activeTimeRange];
  const start=Number(program.dataset.startMinute),end=Number(program.dataset.endMinute);
  return start<range[1]&&end>range[0];
}
function applyFilters(){
  const q=window.__programQuery||'';
  document.querySelectorAll('.group').forEach(group=>{
    const groupVisible=activeGroup==='all'||group.dataset.group===activeGroup;
    let hasVisible=false;
    group.querySelectorAll('.channel').forEach(card=>{
      const channelMatch=!q||card.dataset.search.includes(q);
      const programs=[...card.querySelectorAll('.program')];
      let anyProgram=programs.length===0&&channelMatch;
      programs.forEach(program=>{
        const timeMatch=matchesTime(program);
        const searchMatch=channelMatch||!q||program.dataset.search.includes(q);
        program.classList.toggle('hidden-by-time',!timeMatch);
        program.classList.toggle('hidden-by-search',!!q&&!searchMatch);
        anyProgram=anyProgram||(timeMatch&&searchMatch);
      });
      card.classList.toggle('hidden-by-search',!anyProgram);
      hasVisible=hasVisible||!card.classList.contains('hidden-by-search');
    });
    group.classList.toggle('is-hidden',!groupVisible||!hasVisible);
  });
}
function normalizeText(value){return value.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ł/g,'l')}
function refreshCurrent(){
  const now=Date.now();
  document.querySelectorAll('.program').forEach(program=>{
    const start=Date.parse(program.dataset.start),end=Date.parse(program.dataset.end);
    program.classList.toggle('current',now>=start&&now<end);
  });
}
document.querySelectorAll('[data-day-button]').forEach(button=>button.addEventListener('click',()=>{
  document.querySelectorAll('[data-day-button]').forEach(x=>x.classList.toggle('active',x===button));
  document.querySelectorAll('.day-panel').forEach(panel=>panel.classList.toggle('active',panel.id==='day-'+button.dataset.dayButton));
}));
document.querySelectorAll('[data-group-button]').forEach(button=>button.addEventListener('click',()=>{
  activeGroup=button.dataset.groupButton;
  document.querySelectorAll('[data-group-button]').forEach(x=>x.classList.toggle('active',x===button));
  applyFilters();
}));
document.querySelectorAll('[data-time-button]').forEach(button=>button.addEventListener('click',()=>{
  activeTimeRange=button.dataset.timeButton;
  document.querySelectorAll('[data-time-button]').forEach(x=>x.classList.toggle('active',x===button));
  applyFilters();
}));
const searchInput=document.querySelector('#search');
let searchTimer=null;
searchInput.addEventListener('input',()=>{
  clearTimeout(searchTimer);
  searchTimer=setTimeout(()=>{window.__programQuery=normalizeText(searchInput.value);applyFilters()},100);
});
document.querySelectorAll('[data-group-button]').forEach(button=>button.classList.toggle('active',button.dataset.groupButton===activeGroup));
document.querySelectorAll('[data-time-button]').forEach(button=>button.classList.toggle('active',button.dataset.timeButton===activeTimeRange));
applyFilters();
refreshCurrent();
setInterval(refreshCurrent,60000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshCurrent()});
"""


def render_html(
    *,
    package_info: dict,
    channels: list[Channel],
    epg: dict[str, dict[str, list[Program]]],
    days: list[date],
    scope_label: str,
    errors: list[str],
    generated_at: datetime,
) -> str:
    groups = grouped_channels(channels)
    package_name = package_info.get("name") or "Katalog L"
    package_description = package_info.get("description") or ""
    generated_local = generated_at.astimezone(ZoneInfo("Europe/Warsaw"))
    day_keys = [day.isoformat() for day in days]

    tabs = "".join(
        f'<button type="button" class="{"active" if index == 0 else ""}" data-day-button="{esc(day.isoformat())}">'
        f'{"Dziś" if index == 0 else "Jutro" if index == 1 else esc(day.strftime("%d.%m"))}</button>'
        for index, day in enumerate(days)
    )
    group_buttons = [
        f'<button type="button" class="active" data-group-button="all">Wszystkie ({len(channels)})</button>'
    ]
    for group_key, group_label, _ in GROUP_DEFS:
        count = len(groups.get(group_key) or [])
        if count:
            group_buttons.append(
                f'<button type="button" data-group-button="{esc(group_key)}">{esc(group_label)} ({count})</button>'
            )

    time_buttons = "".join(
        f'<button type="button" class="{"active" if key == "all" else ""}" data-time-button="{key}">{label}</button>'
        for key, label in [
            ("all", "Cały dzień"),
            ("morning", "Rano 06–12"),
            ("afternoon", "Popołudnie 12–18"),
            ("evening", "Wieczór 18–24"),
            ("night", "Noc 00–06"),
        ]
    )

    days_html = "".join(
        render_day(
            day,
            day_key,
            groups,
            epg.get(day_key) or {},
            active=index == 0,
            archive=index >= 2,
        )
        for index, (day, day_key) in enumerate(zip(days, day_keys, strict=True))
    )

    error_html = ""
    if errors:
        sample = "; ".join(errors[:4])
        suffix = "…" if len(errors) > 4 else ""
        error_html = (
            f'<div class="notice"><strong>Uwaga:</strong> nie udało się pobrać '
            f'{len(errors)} fragmentów ramówki. {esc(sample)}{suffix}</div>'
        )

    day_range = f'{polish_date(min(days))} – {polish_date(max(days))}'
    generated_text = generated_local.strftime("%d.%m.%Y, %H:%M:%S")
    date_title = polish_date(days[0]) if days else ""

    return f"""<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Program TV — Netia GO pakiet L — {esc(date_title)}</title>
<style>{CSS}</style>
</head>
<body>
<div class="page">
<header class="hero">
<div class="eyebrow">Netia GO · program telewizyjny</div>
<h1>Pakiet L — program na dziś, jutro i 7 dni wstecz</h1>
<p class="subtitle">{esc(package_description)}</p>
<div class="meta">
<span>{esc(package_name)}</span>
<span>Zakres: {esc(scope_label)}</span>
<span>{len(channels)} kanałów</span>
<span>{esc(day_range)}</span>
<span>Wygenerowano: {esc(generated_text)}</span>
</div>
{error_html}
</header>
<nav class="controls" aria-label="Filtry programu">
<div class="controls-row">
<div class="tabs">{tabs}</div>
<label class="search"><input id="search" type="search" placeholder="Szukaj kanału, programu lub opisu…"></label>
</div>
<p class="archive-note">Zakładki z datami to archiwum — pokazują wyłącznie audycje Catch Up. Ctrl+klik na tytuł otwiera powtórkę w nowej karcie (odtwarzanie może wymagać logowania i odpowiednich uprawnień).</p>
<div class="time-filter" aria-label="Pora dnia">{time_buttons}</div>
<div class="group-filter" aria-label="Grupy kanałów">{''.join(group_buttons)}</div>
</nav>
<main>{days_html}</main>
<footer>
Zestawienie wygenerowane lokalnie z publicznych danych Netia GO. Nie jest to oficjalna strona Netii; dostępność kanałów i audycji może zależeć od abonamentu, urządzenia oraz praw licencyjnych. Godziny są podane dla strefy Europe/Warsaw.
</footer>
</div>
<script>{JS}</script>
</body>
</html>
"""
