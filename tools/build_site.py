#!/usr/bin/env python3
"""Genera il sito di Party Mixer DJ (landing in 6 lingue + manuale online).

Uso:  python3 tools/build_site.py ../party-mixer-android

Legge da HEAD del repo Android (non dai file modificati e non committati):
  - fastlane/metadata/android/<locale>/  testi e screenshot della scheda Play
  - app/src/main/assets/manual/           manuale dell'app (markdown + immagini)
  - app/src/main/res/font/space_grotesk_bold.ttf
La cartella privacy/ e video/ non vengono toccate.
"""
import datetime
import html
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seo_copy import OG_LOCALE, SEO  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://partymixer.it/"
PLAY = "https://play.google.com/store/apps/details?id=it.partymixer.dj"
# ID di misurazione GA4 dello stream web di partymixer.it. Vuoto = niente Analytics, niente banner, nessun cookie.
GA_ID = "G-D3NMYJEBDE"
LANGS = ["it", "en", "de", "es", "fr", "pt"]
LOCALE = {"it": "it-IT", "en": "en-US", "de": "de-DE", "es": "es-ES", "fr": "fr-FR", "pt": "pt-BR"}
LANG_NAME = {"it": "Italiano", "en": "English", "de": "Deutsch", "es": "Español", "fr": "Français", "pt": "Português"}
SHOTS = ["1_decks", "2_automix", "3_party", "4_fx", "5_sfx", "6_search", "7_playlists", "8_karaoke"]
# Screenshot accanto a ciascuna sezione della descrizione Play (stesso ordine in tutte le lingue).
SECTION_SHOT = {1: "4_fx", 2: "5_sfx", 3: "3_party", 4: "6_search"}

UI = {
    "it": dict(features="Funzioni", manual="Manuale", privacy="Privacy", play="Scarica da Google Play",
               read_manual="Leggi il manuale", gallery="Dentro l'app", free="Gratis", pro="Pro",
               manual_title="Manuale", manual_intro="Tutto quello che fa Party Mixer DJ, spiegato passo per passo. È lo stesso manuale che trovi nell'app.",
               search="Cerca nel manuale", none="Nessun risultato.", prev="Precedente", next="Successivo",
               toc="Indice", contact="Contatti: l'email di contatto è nella scheda su Google Play.",
               android="Gratis per Android", skip="Vai al contenuto", lang="Lingua", pro_only="Funzione Pro",
               home="Home"),
    "en": dict(features="Features", manual="Manual", privacy="Privacy", play="Get it on Google Play",
               read_manual="Read the manual", gallery="Inside the app", free="Free", pro="Pro",
               manual_title="User manual", manual_intro="Everything Party Mixer DJ does, explained step by step. It's the same manual you find inside the app.",
               search="Search the manual", none="No results.", prev="Previous", next="Next",
               toc="Contents", contact="Contact: the contact email is on the Google Play listing.",
               android="Free for Android", skip="Skip to content", lang="Language", pro_only="Pro feature",
               home="Home"),
    "de": dict(features="Funktionen", manual="Handbuch", privacy="Datenschutz", play="Jetzt bei Google Play",
               read_manual="Zum Handbuch", gallery="Einblick in die App", free="Gratis", pro="Pro",
               manual_title="Handbuch", manual_intro="Alles, was Party Mixer DJ kann, Schritt für Schritt erklärt. Es ist dasselbe Handbuch wie in der App.",
               search="Im Handbuch suchen", none="Keine Treffer.", prev="Zurück", next="Weiter",
               toc="Inhalt", contact="Kontakt: Die Kontakt-E-Mail steht im Google-Play-Eintrag.",
               android="Kostenlos für Android", skip="Zum Inhalt", lang="Sprache", pro_only="Pro-Funktion",
               home="Start"),
    "es": dict(features="Funciones", manual="Manual", privacy="Privacidad", play="Disponible en Google Play",
               read_manual="Leer el manual", gallery="Dentro de la app", free="Gratis", pro="Pro",
               manual_title="Manual", manual_intro="Todo lo que hace Party Mixer DJ, explicado paso a paso. Es el mismo manual que encuentras en la app.",
               search="Buscar en el manual", none="Sin resultados.", prev="Anterior", next="Siguiente",
               toc="Índice", contact="Contacto: el email de contacto está en la ficha de Google Play.",
               android="Gratis para Android", skip="Ir al contenido", lang="Idioma", pro_only="Función Pro",
               home="Inicio"),
    "fr": dict(features="Fonctions", manual="Manuel", privacy="Confidentialité", play="Disponible sur Google Play",
               read_manual="Lire le manuel", gallery="Dans l'app", free="Gratuit", pro="Pro",
               manual_title="Manuel", manual_intro="Tout ce que fait Party Mixer DJ, expliqué pas à pas. C'est le même manuel que dans l'app.",
               search="Rechercher dans le manuel", none="Aucun résultat.", prev="Précédent", next="Suivant",
               toc="Sommaire", contact="Contact : l'e-mail de contact figure sur la fiche Google Play.",
               android="Gratuit pour Android", skip="Aller au contenu", lang="Langue", pro_only="Fonction Pro",
               home="Accueil"),
    "pt": dict(features="Recursos", manual="Manual", privacy="Privacidade", play="Disponível no Google Play",
               read_manual="Ler o manual", gallery="Por dentro do app", free="Grátis", pro="Pro",
               manual_title="Manual", manual_intro="Tudo o que o Party Mixer DJ faz, explicado passo a passo. É o mesmo manual que você encontra no app.",
               search="Buscar no manual", none="Nenhum resultado.", prev="Anterior", next="Próximo",
               toc="Sumário", contact="Contato: o e-mail de contato está na página do Google Play.",
               android="Grátis para Android", skip="Pular para o conteúdo", lang="Idioma", pro_only="Recurso Pro",
               home="Início"),
}

esc = html.escape

# ---------- test A/B ----------
# Gli esperimenti stanno in ab/esperimenti/*.json (vedi ab/LEGGIMI.md).
# Entrano nel sito solo quelli con "stato": "attivo". Ogni variante può cambiare i testi del blocco
# "cro" della lingua (campi in AB_FIELDS) e aggiungere CSS che vale solo per lei.
AB_DIR = ROOT / "ab" / "esperimenti"
AB_FIELDS = {"eyebrow", "lead", "play", "how_link", "problem_title", "problem", "steps_title",
             "plans_note", "final_title", "sticky"}
AB_STATES = {"bozza", "attivo", "in_pausa", "concluso"}


def load_ab():
    exps = []
    for f in sorted(AB_DIR.glob("*.json")) if AB_DIR.is_dir() else []:
        e = json.loads(f.read_text())
        eid = e.get("id", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,30}", eid) or eid != f.stem:
            sys.exit(f"{f}: 'id' deve essere [a-z0-9-] e uguale al nome del file")
        if e.get("stato") not in AB_STATES:
            sys.exit(f"{f}: stato non valido ({e.get('stato')}), usa uno tra {sorted(AB_STATES)}")
        var = e.get("varianti") or {}
        if "a" not in var or len(var) < 2:
            sys.exit(f"{f}: servono almeno due varianti e la prima deve chiamarsi 'a' (controllo)")
        if var["a"].get("modifiche"):
            sys.exit(f"{f}: la variante 'a' è il controllo e non può avere modifiche")
        for k, v in var.items():
            if not re.fullmatch(r"[a-z]", k):
                sys.exit(f"{f}: nome variante '{k}' non valido (una lettera minuscola)")
            bad = set(v.get("modifiche", {})) - AB_FIELDS - {"css"}
            if bad:
                sys.exit(f"{f}: campi non modificabili {sorted(bad)}; ammessi {sorted(AB_FIELDS)} e 'css'")
        if sum(v.get("peso", 0) for v in var.values()) != 100:
            sys.exit(f"{f}: i pesi delle varianti devono sommare 100")
        if e["stato"] == "attivo":
            exps.append(e)
    for lang in LANGS:
        act = [e for e in exps if lang in e.get("lingue", [])]
        fields = [k for e in act for v in e["varianti"].values() for k in v.get("modifiche", {}) if k != "css"]
        if len(fields) != len(set(fields)):
            sys.exit(f"{lang}: due esperimenti attivi cambiano lo stesso testo; mettine uno in pausa")
    return exps


AB = []  # esperimenti attivi, riempito in main()


def ab_for(lang):
    return [e for e in AB if lang in e.get("lingue", [])]


def ab_text(lang, cro, key):
    """Testo del campo `key`: se un esperimento attivo lo varia, una <span> per variante."""
    for e in ab_for(lang):
        var = e["varianti"]
        if any(key in v.get("modifiche", {}) for v in var.values()):
            return "".join(f'<span data-ab="{e["id"]}:{k}">{esc(v.get("modifiche", {}).get(key, cro[key]))}</span>'
                           for k, v in var.items())
    return esc(cro[key])


def ab_head(lang, up):
    """CSS che mostra solo la variante assegnata + script che la assegna prima del primo disegno."""
    act = ab_for(lang)
    if not act:
        return ""
    css = []
    for e in act:
        i = e["id"]
        for k, v in e["varianti"].items():
            if k == "a":  # senza JavaScript resta visibile il controllo
                css.append(f'html[data-ab-{i}]:not([data-ab-{i}="a"]) [data-ab="{i}:a"]{{display:none}}')
            else:
                css.append(f'html:not([data-ab-{i}="{k}"]) [data-ab="{i}:{k}"]{{display:none}}')
            extra = v.get("modifiche", {}).get("css", "")
            for rule in [r.strip() for r in extra.split("}") if r.strip()]:
                sel, _, body = rule.partition("{")
                sels = ",".join(f'html[data-ab-{i}="{k}"] {x.strip()}' for x in sel.split(","))
                css.append(f"{sels}{{{body.strip()}}}")
    cfg = [{"id": e["id"], "v": list(e["varianti"]), "w": [v["peso"] for v in e["varianti"].values()]} for e in act]
    js = ("(function(){var E=" + json.dumps(cfg, separators=(",", ":")) + ",d=document.documentElement,o={},st={};"
          "var q=location.search.match(/[?&]ab=([^&]+)/);"
          "if(q)decodeURIComponent(q[1]).split(',').forEach(function(p){var k=p.split(':');o[k[0]]=k[1]});"
          "try{st=JSON.parse(localStorage.getItem('pm-ab')||'{}')}catch(e){}"
          "E.forEach(function(x){var v=o[x.id]||st[x.id];if(x.v.indexOf(v)<0){var r=Math.random()*100,c=0;v=x.v[0];"
          "for(var i=0;i<x.v.length;i++){c+=x.w[i];if(r<c){v=x.v[i];break}}}st[x.id]=v;d.setAttribute('data-ab-'+x.id,v)});"
          "try{localStorage.setItem('pm-ab',JSON.stringify(st))}catch(e){}"
          "window.pmAb=E.map(function(x){return x.id+':'+st[x.id]})})();")
    return (f'<style>{"".join(css)}</style>\n<script>{js}</script>\n'
            f'<script src="{up}assets/ab.js" defer></script>\n')

IMG_SIZE = {}  # (lang, nome) -> (w, h)

LOGO = ('<svg class="logo" viewBox="0 0 48 32" aria-hidden="true"><circle cx="16" cy="16" r="12" fill="none" '
        'stroke="#45C8FF" stroke-width="4"/><circle cx="32" cy="16" r="12" fill="none" stroke="#FF5FA8" '
        'stroke-width="4"/></svg>')
PLAY_ICON = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M4.6 2.3 13.9 12l-9.3 9.7c-.4-.2'
             '-.6-.6-.6-1.1V3.4c0-.5.2-.9.6-1.1Zm10.4 10.8 2.4 2.5-10.9 6.2 8.5-8.7Zm4.3-3.3 2.2 1.3c.7.4.7 1.4 0 1.8'
             'l-2.2 1.3-2.7-2.7 2.7-1.7ZM6.5 2.2l10.9 6.2-2.4 2.5-8.5-8.7Z"/></svg>')


def export(android: Path, dest: Path):
    data = subprocess.run(["git", "-C", str(android), "archive", "HEAD", "fastlane/metadata",
                           "app/src/main/assets/manual", "app/src/main/res/font/space_grotesk_bold.ttf"],
                          check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(dest, filter="data")


# ---------- pagina comune ----------

def page(lang, title, desc, body, depth, alt_path, extra_head="", nav_active=""):
    up = "../" * depth
    u = UI[lang]
    alts = "".join(f'<link rel="alternate" hreflang="{l}" href="{BASE}{l}/{alt_path}">' for l in LANGS)
    xdef = BASE if not alt_path else f"{BASE}en/{alt_path}"
    alts += f'<link rel="alternate" hreflang="x-default" href="{xdef}">'
    langs = "".join(
        f'<a href="{up}{l}/{alt_path}" hreflang="{l}" lang="{l}" data-lang="{l}"'
        f'{" aria-current=\"true\"" if l == lang else ""}>{LANG_NAME[l]}</a>' for l in LANGS)

    def nav(key, href):
        cur = ' aria-current="page"' if key == nav_active else ""
        return f'<a href="{href}"{cur}>{esc(u[key])}</a>'

    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<meta name="theme-color" content="#07080B">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{BASE}{lang}/{alt_path}">
{alts}
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{BASE}assets/og/{lang}.png">
<meta property="og:type" content="website">
<meta property="og:url" content="{BASE}{lang}/{alt_path}">
<meta property="og:site_name" content="Party Mixer DJ">
<meta property="og:locale" content="{OG_LOCALE[lang]}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{up}assets/icon-192.png">
<link rel="apple-touch-icon" href="{up}assets/icon-192.png">
<link rel="stylesheet" href="{up}assets/site.css">
{extra_head}</head>
<body>
<a class="skip" href="#main">{esc(u["skip"])}</a>
<header class="top">
<div class="wrap top-in">
<a class="brand" href="{up}{lang}/">{LOGO}<span>Party Mixer <b>DJ</b></span></a>
<nav class="menu" aria-label="Menu">{nav("features", f"{up}{lang}/#features")}{nav("manual", f"{up}{lang}/manual/")}{nav("privacy", f"{up}privacy/#{lang}")}</nav>
<details class="langs"><summary aria-label="{esc(u["lang"])}">{lang.upper()}</summary><div>{langs}</div></details>
</div>
</header>
<main id="main">
{body}
</main>
<footer class="foot">
<div class="wrap foot-in">
<div><a class="brand" href="{up}{lang}/">{LOGO}<span>Party Mixer <b>DJ</b></span></a></div>
<nav aria-label="Footer"><a href="{up}{lang}/manual/">{esc(u["manual"])}</a><a href="{up}privacy/#{lang}">{esc(u["privacy"])}</a><a href="{PLAY}&amp;hl={lang}">Google Play</a><a href="#" data-consent-open hidden>Cookie</a></nav>
<nav class="foot-langs" aria-label="{esc(u["lang"])}">{langs}</nav>
<p class="dim">{esc(u["contact"])}</p>
</div>
</footer>
<script>document.querySelectorAll('[data-lang]').forEach(function(a){{a.addEventListener('click',function(){{try{{localStorage.setItem('lang',a.dataset.lang)}}catch(e){{}}}})}});</script>
{consent(lang, up)}</body>
</html>
"""


def consent(lang, up):
    if not GA_ID:
        return ""
    return f'<script src="{up}assets/consent.js" data-ga="{GA_ID}" data-lang="{lang}" defer></script>\n'


def play_btn(lang, cls="btn", label=None, label_html=None):
    label_html = label_html or esc(label or UI[lang]["play"])
    return f'<a class="{cls}" href="{PLAY}&amp;hl={lang}">{PLAY_ICON}<span>{label_html}</span></a>'


def shot(lang, name, up, alt, cls="shot", eager=False):
    load = "eager" if eager else "lazy"
    return (f'<img class="{cls}" src="{up}assets/shots/{lang}/{name}.webp" width="1280" height="720" '
            f'alt="{esc(alt)}" loading="{load}" decoding="async">')


# ---------- landing ----------

def parse_store(meta: Path):
    t = (meta / "full_description.txt").read_text().strip()
    blocks = [b.split("\n") for b in t.split("\n\n")]
    intro = blocks[0][0]
    sections = []
    notes = []
    for b in blocks[1:]:
        if len(b) == 1:
            notes.append(b[0])
            continue
        items = [x[1:].strip() for x in b[1:] if x.startswith("•")]
        paras = [x for x in b[1:] if not x.startswith("•")]
        sections.append(dict(title=b[0], items=items, paras=paras))
    return dict(title=(meta / "title.txt").read_text().strip(),
                short=(meta / "short_description.txt").read_text().strip(),
                intro=intro, sections=sections, notes=notes)


def landing(lang, s, chapters):
    u = UI[lang]
    seo = SEO[lang]
    up = "../"
    hero_sec, feats, freepro = s["sections"][0], s["sections"][1:-1], s["sections"][-1]
    manual_note, disclaimer = s["notes"][0], s["notes"][1]
    cro = seo.get("cro")
    T = (lambda k: ab_text(lang, cro, k)) if cro else None
    cta_html = T("play") if cro else None

    feat_html = []
    for i, f in enumerate(feats, start=1):
        lis = "".join(f"<li>{esc(x)}</li>" for x in f["items"])
        feat_html.append(f"""<section class="feat{' rev' if i % 2 == 0 else ''}">
<div class="feat-txt"><p class="kicker">0{i}</p><h2>{esc(f["title"])}</h2>{f'<p class="feat-lead">{esc(cro["feat_leads"][i - 1])}</p>' if cro else ""}<ul class="ticks">{lis}</ul></div>
<figure class="device">{shot(lang, SECTION_SHOT[i], up, seo["shots"][SECTION_SHOT[i]])}</figure>
</section>""")

    gallery = "".join(
        f'<figure><a href="{up}assets/shots/{lang}/{n}.webp">{shot(lang, n, up, seo["shots"][n], "g")}</a>'
        f'<figcaption>{esc(seo["shots"][n])}</figcaption></figure>' for n in SHOTS)
    faq = "".join(f"<details><summary><h3>{esc(q)}</h3></summary><p>{esc(a)}</p></details>" for q, a in seo["faq"])
    ld = [
        {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Party Mixer DJ",
         "alternateName": s["title"], "description": seo["desc"], "operatingSystem": "Android",
         "applicationCategory": "MultimediaApplication", "applicationSubCategory": "DJ",
         "inLanguage": LANGS, "url": f"{BASE}{lang}/", "downloadUrl": PLAY, "installUrl": PLAY,
         "image": f"{BASE}assets/icon-192.png",
         "screenshot": [f"{BASE}assets/shots/{lang}/{n}.webp" for n in SHOTS],
         "featureList": [x for f in feats for x in f["items"]],
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"}},
        {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": lang,
         "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                        for q, a in seo["faq"]]},
    ]
    chips = "".join(f'<a class="chip" href="manual/#{c["id"]}">{esc(c["title"][lang])}</a>' for c in chapters)
    fp = freepro["paras"]
    if cro:
        trust = "".join(f"<li>{esc(t)}</li>" for t in cro["trust"])
        hero_txt = f"""<p class="eyebrow">{T("eyebrow")}</p>
<h1>{esc(seo["h1"])}</h1>
<p class="lead">{T("lead")}</p>
<div class="ctas">{play_btn(lang, label_html=cta_html)}<a class="btn ghost" href="#come-funziona">{T("how_link")}</a></div>
<ul class="trust">{trust}</ul>"""
        steps = "".join(f'<li><span class="num">{n}</span><h3>{esc(t)}</h3><p>{esc(d)}</p></li>'
                        for n, (t, d) in enumerate(cro["steps"], start=1))
        how = f"""<section class="wrap how" id="come-funziona">
<h2>{T("problem_title")}</h2>
<p class="lead">{T("problem")}</p>
<h3 class="steps-title">{T("steps_title")}</h3>
<ol class="steps">{steps}</ol>
</section>
"""
        plans_cta = f"""<div class="ctas center">{play_btn(lang, label_html=cta_html)}</div>
<p class="dim center plans-note">{T("plans_note")}</p>
"""
        final_title_html = T("final_title")
        final_trust = f'<ul class="trust center">{trust}</ul>'
        sticky = (f'<div class="sticky-cta" hidden>{play_btn(lang, label_html=T("sticky"))}</div>\n'
                  # Barra CTA fissa su mobile: compare quando nessun altro pulsante Play è a schermo e il banner
                  # dei cookie è chiuso. I clic su Play diventano un evento GA4 solo se il visitatore ha accettato.
                  "<script>(function(){var b=document.querySelector('.sticky-cta'),seen=new Set();"
                  "function up(){b.hidden=seen.size>0||!!document.querySelector('.consent:not([hidden])')}"
                  "if(b&&'IntersectionObserver' in window){var o=new IntersectionObserver(function(es){es.forEach(function(e){"
                  "e.isIntersecting?seen.add(e.target):seen.delete(e.target)});up()});"
                  "document.querySelectorAll('.hero .ctas,.final .ctas,.plans-cta .ctas,.foot').forEach(function(el){o.observe(el)});"
                  "addEventListener('scroll',up,{passive:true})}"
                  "document.addEventListener('click',function(e){var a=e.target.closest('a');"
                  "if(a&&a.href.indexOf('play.google.com')>-1&&window.gtag){var s=a.closest('section,.sticky-cta,footer');gtag('event','play_click',{placement:s?(s.id||s.className):'page',ab:(window.pmAb||[]).join(',')})}})})();</script>")
    else:
        hero_txt = f"""<p class="eyebrow">{esc(u["android"])} · {esc(hero_sec["title"])}</p>
<h1>{esc(seo["h1"])}</h1>
<p class="lead">{esc(s["intro"])}</p>
<p>{esc(hero_sec["paras"][0] if hero_sec["paras"] else "")}</p>
<div class="ctas">{play_btn(lang)}<a class="btn ghost" href="manual/">{esc(u["read_manual"])}</a></div>"""
        how = plans_cta = final_trust = sticky = ""
        final_title_html = esc(s["short"])

    body = f"""<section class="hero">
<div class="wrap hero-in">
<div class="hero-txt">
{hero_txt}
</div>
<figure class="device hero-dev">{shot(lang, "2_automix", up, seo["shots"]["2_automix"], eager=True)}</figure>
</div>
</section>
{how}<div class="wrap" id="features">
{''.join(feat_html)}
</div>
<section class="wrap uses">
<h2>{esc(seo["uses_title"])}</h2>
<p class="lead">{esc(seo["uses"])}</p>
</section>
<section class="band plans-cta">
<div class="wrap">
<h2 class="center">{esc(freepro["title"])}</h2>
<div class="plans">
<div class="plan"><p class="tag">{esc(u["free"])}</p><p>{esc(fp[0])}</p></div>
<div class="plan pro"><p class="tag">{esc(u["pro"])}</p><p>{esc(fp[1])}</p></div>
</div>
{plans_cta}</div>
</section>
<section class="wrap">
<h2 class="center">{esc(u["gallery"])}</h2>
<div class="gallery">{gallery}</div>
</section>
<section class="wrap manual-cta">
<h2>{esc(u["manual_title"])}</h2>
<p>{esc(manual_note)}</p>
<div class="chips">{chips}</div>
<p><a class="btn ghost" href="manual/">{esc(u["read_manual"])}</a></p>
</section>
<section class="wrap faq" id="faq">
<h2 class="center">{esc(seo["faq_title"])}</h2>
<div class="faq-list">{faq}</div>
</section>
<section class="wrap final">
<h2>{final_title_html}</h2>
<div class="ctas center">{play_btn(lang, label_html=cta_html)}</div>
{final_trust}<p class="dim">{esc(disclaimer)}</p>
</section>
{sticky}"""
    return page(lang, seo["title"], seo["desc"], body, 1, "", extra_head=ab_head(lang, up) + jsonld(ld), nav_active="features")


def jsonld(objs):
    return "".join('<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
                   + "</script>\n" for o in objs)


# ---------- manuale ----------

def split_front(text):
    meta = {}
    if text.startswith("---"):
        _, fm, text = text.split("---", 2)
        for line in fm.strip().splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    return meta, text.strip()


def slug(s):
    s = re.sub(r"[^\w\s-]", "", s.lower(), flags=re.U)
    return re.sub(r"\s+", "-", s).strip("-")


def inline(t, titles):
    t = esc(t, quote=False)

    def wiki(m):
        target = m.group(1)
        pid, _, anchor = target.partition("#")
        href = f"{pid}.html" + (f"#{anchor}" if anchor else "")
        return f'<a href="{href}">{esc(titles.get(pid, pid))}</a>'

    t = re.sub(r"\[\[([^\]]+)\]\]", wiki, t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return t


def md(text, titles, lang, up, alt):
    out, para, lst = [], [], None

    def flush():
        nonlocal para, lst
        if para:
            out.append(f"<p>{inline(' '.join(para), titles)}</p>")
            para = []
        if lst:
            tag, items = lst
            out.append(f"<{tag}>" + "".join(f"<li>{inline(i, titles)}</li>" for i in items) + f"</{tag}>")
            lst = None

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush()
            continue
        if m := re.match(r"^(#{2,4})\s+(.*)", line):
            flush()
            n = len(m.group(1))
            out.append(f'<h{n} id="{slug(m.group(2))}">{inline(m.group(2), titles)}</h{n}>')
        elif m := re.match(r"^!\[([\w-]+)\]\s*$", line):
            flush()
            w, h = IMG_SIZE.get((lang, m.group(1)), (1280, 576))
            out.append(f'<figure class="mshot{" tall" if h > w else ""}"><img src="{up}assets/manual/{lang}/{m.group(1)}.webp" '
                       f'width="{w}" height="{h}" alt="{esc(alt)}" loading="lazy" decoding="async"></figure>')
        elif line.startswith(">"):
            flush()
            if out and out[-1].startswith('<aside class="note">'):
                out[-1] = out[-1][:-12] + " " + inline(line.lstrip("> "), titles) + "</p></aside>"
            else:
                out.append(f'<aside class="note"><p>{inline(line.lstrip("> "), titles)}</p></aside>')
        elif m := re.match(r"^\s*[-•]\s+(.*)", line):
            if para:
                flush()
            if not lst or lst[0] != "ul":
                flush()
                lst = ("ul", [])
            lst[1].append(m.group(1))
        elif m := re.match(r"^\s*\d+[.)]\s+(.*)", line):
            if para:
                flush()
            if not lst or lst[0] != "ol":
                flush()
                lst = ("ol", [])
            lst[1].append(m.group(1))
        elif lst:
            lst[1][-1] += " " + line.strip()
        else:
            para.append(line.strip())
    flush()
    return "\n".join(out)


def manual(lang, mdir: Path, index, out: Path):
    u = UI[lang]
    pages = []
    for ch in index["chapters"]:
        for p in ch["pages"]:
            meta, body = split_front((mdir / lang / f"{p['id']}.md").read_text())
            pages.append(dict(id=p["id"], pro=p.get("pro", False), ch=ch, title=meta.get("title", p["id"]),
                              kw=meta.get("keywords", ""), body=body))
    titles = {p["id"]: p["title"] for p in pages}
    pro_badge = f'<span class="badge" title="{esc(u["pro_only"])}">PRO</span>'

    def toc(current=None, filt=False):
        parts = []
        for ch in index["chapters"]:
            lis = []
            for p in (x for x in pages if x["ch"] is ch):
                cur = ' aria-current="page"' if p["id"] == current else ""
                kw = f' data-k="{esc((p["title"] + " " + p["kw"]).lower())}"' if filt else ""
                lis.append(f'<li{kw}><a href="{p["id"]}.html"{cur}>{esc(p["title"])}</a>'
                           f'{pro_badge if p["pro"] else ""}</li>')
            parts.append(f'<section class="toc-ch" id="{ch["id"]}"><h3>{esc(ch["title"][lang])}</h3><ul>{"".join(lis)}</ul></section>')
        return "".join(parts)

    out.mkdir(parents=True, exist_ok=True)
    search = f"""<div class="msearch"><input type="search" id="q" placeholder="{esc(u["search"])}" aria-label="{esc(u["search"])}" autocomplete="off"></div>
<p class="dim" id="none" hidden>{esc(u["none"])}</p>
<script>
(function(){{var q=document.getElementById('q'),none=document.getElementById('none');
function norm(s){{return s.toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'')}}
q.addEventListener('input',function(){{var w=norm(q.value).split(/\\s+/).filter(Boolean),any=false;
document.querySelectorAll('.toc-ch').forEach(function(s){{var vis=0;s.querySelectorAll('li').forEach(function(li){{var k=norm(li.dataset.k);
var ok=w.every(function(x){{return k.indexOf(x)>=0}});li.hidden=!ok;if(ok)vis++}});s.hidden=!vis;if(vis)any=true}});none.hidden=any}});}})();
</script>"""
    body = f"""<div class="wrap mhome">
<h1>{esc(u["manual_title"])}</h1>
<p class="lead">{esc(u["manual_intro"])}</p>
{search}
<div class="toc-grid">{toc(filt=True)}</div>
</div>"""
    (out / "index.html").write_text(page(lang, f'{u["manual_title"]} · Party Mixer DJ', u["manual_intro"], body, 2,
                                         "manual/", nav_active="manual"))

    for i, p in enumerate(pages):
        prev_ = pages[i - 1] if i > 0 else None
        next_ = pages[i + 1] if i + 1 < len(pages) else None
        pn = ""
        if prev_:
            pn += f'<a class="pn prev" href="{prev_["id"]}.html"><small>{esc(u["prev"])}</small>{esc(prev_["title"])}</a>'
        else:
            pn += "<span></span>"
        if next_:
            pn += f'<a class="pn next" href="{next_["id"]}.html"><small>{esc(u["next"])}</small>{esc(next_["title"])}</a>'
        content = md(p["body"], titles, lang, "../../", f'{p["title"]} – {SEO[lang]["screenshot"]} Party Mixer DJ')
        first = re.sub(r"<[^>]+>", "", content.split("\n", 1)[0])[:160]
        body = f"""<div class="wrap mdoc">
<aside class="side"><details class="side-d"><summary>{esc(u["toc"])}</summary>{toc(p["id"])}</details></aside>
<article class="prose">
<nav class="crumbs"><a href="./">{esc(u["manual_title"])}</a> › {esc(p["ch"]["title"][lang])}</nav>
<h1>{esc(p["title"])}{pro_badge if p["pro"] else ""}</h1>
{content}
<nav class="pager">{pn}</nav>
</article>
</div>
<script>(function(){{var d=document.querySelector('.side-d');if(matchMedia('(min-width:960px)').matches)d.open=true;
var c=d.querySelector('[aria-current]');if(c&&d.open)c.scrollIntoView({{block:'center'}});}})();</script>"""
        url = f'{BASE}{lang}/manual/{p["id"]}.html'
        ld = [
            {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Party Mixer DJ", "item": f"{BASE}{lang}/"},
                {"@type": "ListItem", "position": 2, "name": u["manual_title"], "item": f"{BASE}{lang}/manual/"},
                {"@type": "ListItem", "position": 3, "name": p["title"], "item": url}]},
            {"@context": "https://schema.org", "@type": "TechArticle", "headline": p["title"], "description": first,
             "inLanguage": lang, "url": url, "keywords": p["kw"],
             "about": {"@type": "SoftwareApplication", "name": "Party Mixer DJ", "operatingSystem": "Android"}},
        ]
        (out / f'{p["id"]}.html').write_text(page(lang, f'{p["title"]} – Party Mixer DJ ({u["manual_title"]})', first,
                                                    body, 2, f'manual/{p["id"]}.html', extra_head=jsonld(ld),
                                                    nav_active="manual"))
    return pages


# ---------- radice ----------

def root_index():
    links = "".join(f'<li lang="{l}"><a href="{l}/" hreflang="{l}"><b>{LANG_NAME[l]}</b> · {esc(SEO[l]["h1"])}</a>'
                    f'<p class="dim">{esc(SEO[l]["desc"])}</p></li>' for l in LANGS)
    alts = "".join(f'<link rel="alternate" hreflang="{l}" href="{BASE}{l}/">' for l in LANGS)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>{esc(SEO["en"]["title"])}</title>
<meta name="description" content="{esc(SEO["en"]["desc"])}">
<link rel="canonical" href="{BASE}">
{alts}<link rel="alternate" hreflang="x-default" href="{BASE}">
<link rel="icon" href="assets/icon-192.png">
<link rel="stylesheet" href="assets/site.css">
<script>(function(){{var ok={{it:1,en:1,de:1,es:1,fr:1,pt:1}},l=(location.hash||'').slice(1);
if(!ok[l]){{try{{l=localStorage.getItem('lang')}}catch(e){{l=null}}}}
if(!ok[l]){{var n=navigator.languages||[navigator.language||'it'];l='en';for(var i=0;i<n.length;i++){{var c=(n[i]||'').slice(0,2).toLowerCase();if(ok[c]){{l=c;break}}}}}}
location.replace(l+'/');}})();</script>
</head>
<body>
<main class="wrap pick"><h1 class="brand">{LOGO}<span>Party Mixer <b>DJ</b></span></h1><ul class="pick-list">{links}</ul></main>
</body>
</html>
"""


def sitemap(all_pages):
    today = datetime.date.today().isoformat()
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for p in all_pages:
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{l}/{p}"/>' for l in LANGS)
        xdef = BASE if not p else f"{BASE}en/{p}"
        alts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{xdef}"/>'
        for l in LANGS:
            out.append(f"<url><loc>{BASE}{l}/{p}</loc><lastmod>{today}</lastmod>{alts}</url>")
    out.append(f"<url><loc>{BASE}privacy/</loc></url>")
    return "\n".join(out) + "\n</urlset>\n"


def not_found():
    links = "".join(f'<li lang="{l}"><a href="/{l}/" hreflang="{l}">{LANG_NAME[l]}</a></li>' for l in LANGS)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<meta name="robots" content="noindex">
<title>404 · Party Mixer DJ</title>
<link rel="icon" href="/assets/icon-192.png">
<link rel="stylesheet" href="/assets/site.css">
</head>
<body>
<main class="wrap pick"><p class="brand">{LOGO}<span>Party Mixer <b>DJ</b></span></p><h1>404</h1><ul>{links}</ul></main>
</body>
</html>
"""


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    android = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as td:
        src = Path(td)
        export(android, src)
        AB[:] = load_ab()
        meta = src / "fastlane/metadata/android"
        mdir = src / "app/src/main/assets/manual"
        index = json.loads((mdir / "index.json").read_text())
        assets = ROOT / "assets"

        for d in [*(ROOT / l for l in LANGS), assets / "shots", assets / "manual", assets / "og"]:
            shutil.rmtree(d, ignore_errors=True)
        (assets / "fonts").mkdir(parents=True, exist_ok=True)
        shutil.copy(src / "app/src/main/res/font/space_grotesk_bold.ttf", assets / "fonts/space-grotesk-bold.ttf")
        icon = Image.open(meta / "it-IT/images/icon.png")
        icon.resize((192, 192), Image.LANCZOS).save(assets / "icon-192.png", optimize=True)

        page_ids = None
        for lang in LANGS:
            loc = meta / LOCALE[lang]
            (assets / "shots" / lang).mkdir(parents=True)
            for n in SHOTS:
                im = Image.open(loc / f"images/phoneScreenshots/{n}.jpg").convert("RGB")
                im.resize((1280, 720), Image.LANCZOS).save(assets / "shots" / lang / f"{n}.webp", quality=80, method=6)
            (assets / "og").mkdir(exist_ok=True)
            Image.open(loc / "images/featureGraphic.png").save(assets / "og" / f"{lang}.png", optimize=True)
            shutil.copytree(mdir / "img" / lang, assets / "manual" / lang)
            for f in (mdir / "img" / lang).glob("*.webp"):
                IMG_SIZE[(lang, f.stem)] = Image.open(f).size

            s = parse_store(loc)
            (ROOT / lang).mkdir()
            (ROOT / lang / "index.html").write_text(landing(lang, s, index["chapters"]))
            pages = manual(lang, mdir, index, ROOT / lang / "manual")
            page_ids = ["", "manual/"] + [f'manual/{p["id"]}.html' for p in pages]

        (ROOT / "index.html").write_text(root_index())
        (ROOT / "sitemap.xml").write_text(sitemap(page_ids))
        (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}sitemap.xml\n")
        (ROOT / "404.html").write_text(not_found())
        # la privacy è scritta a mano: qui si aggiorna solo l'ID GA del banner
        pv = ROOT / "privacy/index.html"
        pv.write_text(re.sub(r'(consent\.js" data-ga=")[^"]*"', lambda m: m.group(1) + GA_ID + '"', pv.read_text()))

    print("ok")


if __name__ == "__main__":
    main()
