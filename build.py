#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the T Nautica website.

Source:  src/index.html  (markup, styles, listing data and page logic in one file) + assets/
Output:  one HTML file per address and language, written into this folder, which GitHub Pages serves as it is:
           /  /yachts/  /yachts/<id>/  /service/  /products/  /impressum/  /terms/  /privacy/   (English)
           /hr/...  /de/...                                                                      (Croatian, German)
         plus assets/app.<hash>.js, sitemap.xml, robots.txt, llms.txt and 404.html.

How it works: a small local server hands the source page to a headless Chrome for every address. The page's own
script draws that view in that language; the finished page is saved with its own title, description, canonical
address, language alternates, share image and structured data, so search engines and assistants read real content
without running any script. Phone numbers and e-mail addresses are read from the source page, never typed here.

Run after every change to src/index.html or the listing data:   python3 build.py
Needs: Python 3, the playwright package, and Chrome (path below or the CHROME environment variable).
"""
import datetime, hashlib, html, json, os, re, shutil, sys, threading, base64
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "src", "index.html")
SITE = "https://www.t-nautica.com"
LANGS = ["en", "hr", "de"]
LOCALE = {"en": "en_GB", "hr": "hr_HR", "de": "de_DE"}
PATHS = {"home": "", "ponuda": "yachts/", "servis": "service/", "proizvodi": "products/", "about": "about/",
         "impressum": "impressum/", "uvjeti": "terms/", "privatnost": "privacy/", "cjenici": "price-lists/"}
GENERATED_DIRS = ["yachts", "service", "products", "about", "impressum", "terms", "privacy", "price-lists", "hr", "de"]
CHROME = os.environ.get("CHROME", "/usr/bin/google-chrome")
PORT = 8791

# ---------------------------------------------------------------- Google tag (Google Analytics, linked to Google Ads)
# Written into the head of every published page, as Google asks. The first script sets Google consent mode: nothing is
# stored on the visitor's device until they choose "Accept" in the cookie notice (the choice is kept under tn-consent and
# the page script passes it on). The rest is Google's own snippet, unchanged. The source page carries no tag, so the build
# and local previews of src/index.html never report visits.
GTAG_ID = "G-Z66Q646STY"
GOOGLE_TAG = """<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}
(function(){var c="denied";try{if(localStorage.getItem("tn-consent")==="granted")c="granted"}catch(e){}
gtag("consent","default",{ad_storage:c,ad_user_data:c,ad_personalization:c,analytics_storage:c});gtag("set","ads_data_redaction",true)})()</script>
<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());

  gtag('config', '%s');
</script>""" % (GTAG_ID, GTAG_ID)
# Servers the Google tag talks to (Google's list for an Analytics property linked to Google Ads). Google also reports to its
# country sites, which a security policy has to name one by one: these are the countries most visitors come from.
GOOGLE_TLDS = ["hr", "si", "de", "at", "ch", "it", "fr", "nl", "be", "lu", "co.uk", "ie", "pl", "cz", "sk", "hu", "es", "pt",
               "se", "dk", "no", "fi", "ro", "bg", "gr", "rs", "ba", "me"]
GOOGLE_HOSTS = " ".join(["https://www.googletagmanager.com", "https://*.google-analytics.com", "https://*.google.com",
                         "https://*.g.doubleclick.net", "https://pagead2.googlesyndication.com", "https://www.googleadservices.com"]
                        + ["https://*.google." + t for t in GOOGLE_TLDS])

# ---------------------------------------------------------------- titles and descriptions (written for search results)
META = {
 "home": {
  "en": ("T Nautica | Yachts for Sale and Yacht Service in Croatia",
         "New and pre-owned yachts for sale, and year-round yacht service, maintenance and refit at Marina Nautica Novigrad, Istria. One brand for buying, selling and caring for a yacht on the Adriatic."),
  "hr": ("T Nautica | Prodaja jahti i servis jahti – Novigrad, Istra",
         "Nove i rabljene jahte na prodaju te cjelogodišnji servis, održavanje i obnova jahti u Marini Nautica Novigrad u Istri. Jedan brand za kupnju, prodaju i brigu o jahti na Jadranu."),
  "de": ("T Nautica | Yachten kaufen und Yachtservice in Kroatien",
         "Neue und gebrauchte Yachten zum Verkauf sowie ganzjähriger Yachtservice, Wartung und Refit in der Marina Nautica Novigrad, Istrien. Eine Marke für Kauf, Verkauf und Betreuung Ihrer Yacht an der Adria.")},
 "ponuda": {
  "en": ("Yachts for Sale in Croatia: New and Pre-owned | T Nautica",
         "Current offer of new and pre-owned motor yachts with full specification, photographs, price and brochure: {names}. Viewings by appointment."),
  "hr": ("Jahte na prodaju: nove i rabljene | T Nautica",
         "Aktualna ponuda novih i rabljenih motornih jahti s potpunom specifikacijom, fotografijama, cijenom i brošurom: {names}. Razgledavanje uz dogovor."),
  "de": ("Yachten zu verkaufen in Kroatien: neu und gebraucht | T Nautica",
         "Aktuelles Angebot an neuen und gebrauchten Motoryachten mit vollständiger Spezifikation, Fotos, Preis und Broschüre: {names}. Besichtigung nach Vereinbarung.")},
 "servis": {
  "en": ("Yacht Service, Maintenance and Refit in Istria, Croatia | T Nautica Service",
         "T. Nautica Service d.o.o. looks after motor yachts all year round from Marina Nautica Novigrad: {services}. Along the whole Adriatic coast."),
  "hr": ("Servis, održavanje i obnova jahti – Novigrad, Istra | T Nautica Service",
         "T. Nautica Service d.o.o. brine o motornim jahtama cijele godine iz Marine Nautica Novigrad: {services}. Duž cijele jadranske obale."),
  "de": ("Yachtservice, Wartung und Refit in Istrien, Kroatien | T Nautica Service",
         "Die T. Nautica Service d.o.o. betreut Motoryachten das ganze Jahr von der Marina Nautica Novigrad aus: {services}. Entlang der gesamten Adriaküste.")},
 "proizvodi": {
  "en": ("WATCHIT Eye and Greencorp Marine (PropOne, JustTeak, Crystilium) in Croatia | T Nautica Service",
         "T. Nautica Service d.o.o. is the authorised representative for the WATCHIT Eye collision-prevention system in Croatia and Montenegro and for Greencorp Marine products PropOne, JustTeak and Crystilium in the Northern Adriatic."),
  "hr": ("WATCHIT Eye i Greencorp Marine (PropOne, JustTeak, Crystilium) u Hrvatskoj | T Nautica Service",
         "T. Nautica Service d.o.o. ovlašteni je zastupnik za sustav za sprječavanje sudara WATCHIT Eye u Hrvatskoj i Crnoj Gori te za proizvode Greencorp Marine PropOne, JustTeak i Crystilium na sjevernom Jadranu."),
  "de": ("WATCHIT Eye und Greencorp Marine (PropOne, JustTeak, Crystilium) in Kroatien | T Nautica Service",
         "Die T. Nautica Service d.o.o. ist autorisierter Vertreter für das Kollisionswarnsystem WATCHIT Eye in Kroatien und Montenegro sowie für die Greencorp-Marine-Produkte PropOne, JustTeak und Crystilium an der nördlichen Adria.")},
 "about": {
  "en": ("About T Nautica | Yacht Sales and Yacht Service, Marina Nautica Novigrad",
         "T Nautica is the shared brand of T. Nautica d.o.o. (yacht sales) and T. Nautica Service d.o.o. (yacht service and maintenance). Office and workshop in Marina Nautica Novigrad, Istria, with directions for Google Maps and Apple Maps."),
  "hr": ("O nama | T Nautica: prodaja i servis jahti, Marina Nautica Novigrad",
         "T Nautica je zajednički brand tvrtki T. Nautica d.o.o. (prodaja jahti) i T. Nautica Service d.o.o. (servis i održavanje jahti). Ured i radionica u Marini Nautica Novigrad u Istri, s poveznicama za Google karte i Apple karte."),
  "de": ("Über uns | T Nautica: Yachtverkauf und Yachtservice, Marina Nautica Novigrad",
         "T Nautica ist die gemeinsame Marke der T. Nautica d.o.o. (Yachtverkauf) und der T. Nautica Service d.o.o. (Yachtservice und Wartung). Büro und Werkstatt in der Marina Nautica Novigrad in Istrien, mit Links zu Google Maps und Apple Karten.")},
 "impressum": {"en": ("Impressum | T Nautica", "Company details of T. Nautica d.o.o. (yacht sales) and T. Nautica Service d.o.o. (yacht service), both operating under the T Nautica brand."),
               "hr": ("Impressum | T Nautica", "Podaci o tvrtkama T. Nautica d.o.o. (prodaja jahti) i T. Nautica Service d.o.o. (servis jahti), koje posluju pod brandom T Nautica."),
               "de": ("Impressum | T Nautica", "Angaben zu den Unternehmen T. Nautica d.o.o. (Yachtverkauf) und T. Nautica Service d.o.o. (Yachtservice), beide unter der Marke T Nautica.")},
 "uvjeti": {"en": ("Terms of Use | T Nautica", "Terms of use of the T Nautica website."),
            "hr": ("Uvjeti korištenja | T Nautica", "Uvjeti korištenja web stranice T Nautica."),
            "de": ("Nutzungsbedingungen | T Nautica", "Nutzungsbedingungen der Website von T Nautica.")},
 "cjenici": {"en": ("Price Lists and General Terms | T. Nautica Service", "Official price list for services and products of T. Nautica Service d.o.o. with base prices, in PDF, CSV and XML, and the company's general terms and conditions."),
             "hr": ("Cjenici i opći uvjeti poslovanja | T. Nautica Service", "Službeni cjenik usluga i proizvoda društva T. Nautica Service d.o.o. s baznim cijenama, u PDF, CSV i XML obliku, te opći uvjeti poslovanja."),
             "de": ("Preislisten und AGB | T. Nautica Service", "Offizielle Preisliste für Leistungen und Produkte der T. Nautica Service d.o.o. mit Basispreisen, als PDF, CSV und XML, sowie die Allgemeinen Geschäftsbedingungen.")},
 "privatnost": {"en": ("Privacy | T Nautica", "How T Nautica handles personal data on this website."),
                "hr": ("Privatnost | T Nautica", "Kako T Nautica postupa s osobnim podacima na ovoj web stranici."),
                "de": ("Datenschutz | T Nautica", "Wie T Nautica auf dieser Website mit personenbezogenen Daten umgeht.")},
}
YACHT_TITLE = {"en": "{n} ({y}) for Sale | {p} | T Nautica", "hr": "{n} ({y}) na prodaju | {p} | T Nautica", "de": "{n} ({y}) kaufen | {p} | T Nautica"}
YACHT_TITLE_SOLD = {"en": "{n} ({y}) | Sold | T Nautica", "hr": "{n} ({y}) | Prodano | T Nautica", "de": "{n} ({y}) | Verkauft | T Nautica"}
CRUMB = {"home": {"en": "Home", "hr": "Početna", "de": "Startseite"}, "ponuda": {"en": "Yachts for sale", "hr": "Ponuda jahti", "de": "Yachtangebot"},
         "servis": {"en": "Service", "hr": "Servis", "de": "Service"}, "proizvodi": {"en": "Products", "hr": "Proizvodi", "de": "Produkte"},
         "about": {"en": "About us", "hr": "O nama", "de": "Über uns"}}
SEAT = {"@type": "PostalAddress", "streetAddress": "Špinel 17G", "postalCode": "52470", "addressLocality": "Umag", "addressCountry": "HR"}


def organisation(c):
    """The business as structured data. c holds the phone numbers and e-mail addresses read from the source page."""
    return {
     "@type": "LocalBusiness", "@id": SITE + "/#org", "name": "T Nautica", "url": SITE + "/",
     "logo": SITE + "/assets/logo-gold.png", "image": SITE + "/assets/hero.jpg",
     "email": c["office_mail"], "telephone": c["office_tel"],
     "address": {"@type": "PostalAddress", "streetAddress": "Marina Nautica Novigrad, Sv. Antona 15", "postalCode": "52466",
                 "addressLocality": "Novigrad", "addressRegion": "Istria", "addressCountry": "HR"},
     "geo": {"@type": "GeoCoordinates", "latitude": 45.3201368, "longitude": 13.5642467},  # the pin of the Google Business Profile
     "sameAs": c["profiles"], "hasMap": c["map"],
     "department": [
      {"@type": "Organization", "@id": SITE + "/#sales", "name": "T. Nautica d.o.o.", "legalName": "T. Nautica d.o.o.",
       "description": "Yacht sales: dealership and brokerage", "vatID": "HR67110434673", "taxID": "67110434673",
       "telephone": c["sales_tel"], "email": c["sales_mail"], "address": SEAT},
      {"@type": "Organization", "@id": SITE + "/#service", "name": "T. Nautica Service d.o.o.", "legalName": "T. Nautica Service d.o.o.",
       "description": "Yacht service, maintenance and refit", "vatID": "HR31234205407", "taxID": "31234205407",
       "telephone": c["office_tel"], "email": c["office_mail"], "address": SEAT}],
    }


CONTACTS = """() => {
  const uniq = a => [...new Set(a)], hrefs = p => uniq([...document.querySelectorAll('a[href^="' + p + '"]')].map(a => a.getAttribute('href').slice(p.length).split('?')[0]));
  const mails = hrefs('mailto:'), tels = hrefs('tel:'), ext = uniq([...document.querySelectorAll('a[href^="http"]')].map(a => a.href));
  return {mails, tels, map: ext.find(u => u.includes('google.com/maps') || u.includes('maps.app.goo.gl')), profiles: ext.filter(u => /instagram\\.com|boat24\\.com\\/.+dealers|theyachtmarket\\.com\\/.+brokers/.test(u))};
}"""


def path(view, lang):
    """Site path of a view in a language, e.g. /hr/yachts/navetta-30/."""
    p = "/" if lang == "en" else "/" + lang + "/"
    return p + (PATHS[view] if view in PATHS else "yachts/" + view + "/")


def tx(v, lang):
    return v if isinstance(v, str) else v.get(lang) or v.get("en")


def money(n, lang):
    s = f"{n:,}"
    return "€ " + s if lang == "en" else s.replace(",", ".") + " €"


def year(y):
    m = re.search(r"\b(19|20)\d\d\b", tx(y["line"], "en"))
    return m.group(0) if m else ""


def clip(s, n=300):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1].rsplit(" ", 1)[0] + "…"


def spaced(tel):
    """+385995243839 -> +385 99 524 3839"""
    m = re.fullmatch(r"\+385(\d\d)(\d{3})(\d{3,4})", tel)
    return f"+385 {m.group(1)} {m.group(2)} {m.group(3)}" if m else tel


class Handler(SimpleHTTPRequestHandler):
    """Assets come from the repository; every other address gets the source page, which draws the view for that address."""
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def do_GET(self):
        if self.path.split("?")[0].startswith("/assets/"):
            return super().do_GET()
        data = open(SRC, "rb").read()
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass  # the browser drops image downloads when it moves to the next page


SNAPSHOT = """() => {
  document.querySelectorAll('body style').forEach(s => document.head.appendChild(s));   // styles must survive when other views are removed
  document.querySelectorAll('main[hidden]').forEach(m => m.remove());                   // one view per page
  document.getElementById('app').remove();                                              // the script is served as a shared file
  document.documentElement.classList.remove('js-rv', 'xmas');                             // both are set again by the scripts in the head
  document.querySelectorAll('link[data-hero]').forEach(l => l.remove());                 // the hero preload is added again by the script in the head
  return '<!DOCTYPE html>\\n' + document.documentElement.outerHTML;
}"""


def head_for(view, lang, yachts, facts, js_name):
    y = next((v for v in yachts if v["id"] == view), None)
    canon = SITE + path(view, lang)
    image = SITE + "/assets/hero.jpg"
    graph = [facts["org"]]
    if y:
        name = f'{y["maker"]} {y["name"]}'
        sold = y.get("status") == "sold"
        title = (YACHT_TITLE_SOLD if sold else YACHT_TITLE)[lang].format(n=name, y=year(y), p=money(y["price"], lang))
        desc = clip(f'{name}: {tx(y["line"], lang)}. {tx(y["sub"], lang)}. ' + ("" if sold else f'{tx(y["priceNote"], lang)}: {money(y["price"], lang)}.'))
        image = SITE + y["dir"] + "card.jpg"
        cond = "https://schema.org/NewCondition" if y["cat"] == "new" else "https://schema.org/UsedCondition"
        product = {"@type": "Product", "@id": canon + "#yacht", "name": f"{name} ({year(y)})", "brand": {"@type": "Brand", "name": y["maker"]},
                   "model": y["name"], "category": "Motor yacht", "productionDate": year(y), "itemCondition": cond, "url": canon,
                   "description": clip(tx(y["intro"], lang)[0], 600),
                   "image": [SITE + y["dir"] + g[0] for g in y["gallery"][:8]],
                   "additionalProperty": [{"@type": "PropertyValue", "name": tx(k, lang), "value": tx(v, lang)} for k, v in y["glance"]]}
        if not sold:
            product["offers"] = {"@type": "Offer", "price": y["price"], "priceCurrency": "EUR", "url": canon, "itemCondition": cond,
                                 "availability": "https://schema.org/" + ("LimitedAvailability" if y.get("status") == "reserved" else "InStock"),
                                 "seller": {"@id": SITE + "/#sales"}}
        graph.append(product)
        crumbs = [("home", CRUMB["home"][lang]), ("ponuda", CRUMB["ponuda"][lang]), (view, name)]
        og_type = "product"
    else:
        title, desc = META[view][lang]
        desc = desc.format(names=", ".join(f'{v["maker"]} {v["name"]}' for v in yachts), services=facts["services"][lang])
        og_type = "website"
        crumbs = [("home", CRUMB["home"][lang])] + ([(view, CRUMB[view][lang])] if view in CRUMB and view != "home" else [])
        if view == "home":
            graph.append({"@type": "WebSite", "@id": SITE + "/#site", "url": SITE + "/", "name": "T Nautica", "inLanguage": LANGS, "publisher": {"@id": SITE + "/#org"}})
        if view == "ponuda":
            graph.append({"@type": "ItemList", "name": CRUMB["ponuda"][lang], "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": f'{v["maker"]} {v["name"]} ({year(v)})', "url": SITE + path(v["id"], lang)} for i, v in enumerate(yachts)]})
        if view == "about":
            graph.append({"@type": "AboutPage", "@id": canon, "url": canon, "name": title.split(" | ")[0], "about": {"@id": SITE + "/#org"}})
        if view == "servis":
            graph.append({"@type": "Service", "@id": canon + "#service", "name": title.split(" | ")[0], "serviceType": facts["service_list"][lang],
                          "provider": {"@id": SITE + "/#service"}, "areaServed": ["Istria", "Kvarner", "Adriatic coast of Croatia"], "url": canon, "description": desc})
    if len(crumbs) > 1:
        graph.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + path(v, lang)} for i, (v, n) in enumerate(crumbs)]})
    e = lambda s: html.escape(s, quote=True)
    tags = [f'<link rel="canonical" href="{canon}">']
    tags += [f'<link rel="alternate" hreflang="{l}" href="{SITE + path(view, l)}">' for l in LANGS]
    tags += [f'<link rel="alternate" hreflang="x-default" href="{SITE + path(view, "en")}">',
             f'<meta property="og:type" content="{og_type}">', '<meta property="og:site_name" content="T Nautica">',
             f'<meta property="og:title" content="{e(title)}">', f'<meta property="og:description" content="{e(desc)}">',
             f'<meta property="og:url" content="{canon}">', f'<meta property="og:image" content="{image}">',
             f'<meta property="og:locale" content="{LOCALE[lang]}">', '<meta name="twitter:card" content="summary_large_image">',
             f'<link rel="preload" as="script" href="/assets/{js_name}">',
             '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>"]
    return title, desc, "\n".join(tags)


def with_csp(doc):
    """Content security policy: the page may load only its own files, run only its own scripts and the Google tag, and send data
    only to the form service and to Google's measurement servers.
    GitHub Pages cannot send headers, so the policy is a meta tag; inline scripts are allowed by their hash."""
    hashes = []
    for m in re.finditer(r"<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>(.*?)</script>", doc, flags=re.S):
        hashes.append("'sha256-" + base64.b64encode(hashlib.sha256(m.group(1).encode("utf-8")).digest()).decode() + "'")
    csp = ("default-src 'self'; script-src 'self' " + " ".join(dict.fromkeys(hashes)) + " https://www.googletagmanager.com; style-src 'self' 'unsafe-inline'; "
           "img-src 'self' data: " + GOOGLE_HOSTS + "; font-src 'self'; connect-src 'self' https://api.web3forms.com " + GOOGLE_HOSTS + "; "
           "form-action 'self'; base-uri 'self'; object-src 'none'; frame-src https://www.googletagmanager.com; upgrade-insecure-requests").replace("  ", " ")
    meta = f'<meta http-equiv="Content-Security-Policy" content="{csp}">\n<meta name="referrer" content="strict-origin-when-cross-origin">'
    out, n = re.subn(r'<meta charset="utf-8">', lambda m: m.group(0) + "\n" + meta, doc, count=1); assert n == 1
    return out


def finish(page_html, title, desc, head, js_name):
    e = lambda s: html.escape(s, quote=True)
    out, n = re.subn(r"<title>.*?</title>", lambda m: f"<title>{html.escape(title)}</title>", page_html, count=1, flags=re.S); assert n == 1
    out, n = re.subn(r'<meta name="description" content="[^"]*">', lambda m: f'<meta name="description" content="{e(desc)}">', out, count=1); assert n == 1
    out, n = re.subn(r'\s*<meta name="robots" content="noindex">(<!--.*?-->)?', "", out, count=1, flags=re.S); assert n == 1
    assert out.count("</head>") == 1 and out.count("</body>") == 1
    out = out.replace("</head>", head + "\n" + GOOGLE_TAG + "\n</head>").replace("</body>", f'<script src="/assets/{js_name}"></script>\n</body>')
    return with_csp(out)


def main():
    src = open(SRC, encoding="utf-8").read()
    m = re.search(r'<script id="app">(.*?)</script>', src, flags=re.S); assert m, "app script not found"
    js = m.group(1)
    js_name = "app." + hashlib.sha256(js.encode()).hexdigest()[:10] + ".js"

    # clean what an earlier build wrote
    for d in GENERATED_DIRS:
        shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)
    for f in os.listdir(os.path.join(ROOT, "assets")):
        if re.fullmatch(r"app\.[0-9a-f]{10}\.js", f):
            os.remove(os.path.join(ROOT, "assets", f))
    open(os.path.join(ROOT, "assets", js_name), "w", encoding="utf-8").write(js)

    server = Server(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}"
    pages, errors = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script("window.__BUILD=1")
        page = ctx.new_page()
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

        page.goto(base + "/", wait_until="domcontentloaded")
        yachts = json.loads(page.evaluate("JSON.stringify(YACHTS)"))
        rank = lambda y: {"reserved": 1, "sold": 2}.get(y.get("status"), 0)
        yachts = sorted(yachts, key=rank)
        got = page.evaluate(CONTACTS)
        pick = lambda items, part: next(i for i in items if part in i)
        c = {"office_mail": pick(got["mails"], "info"), "sales_mail": pick(got["mails"], "office"),
             "office_tel": pick(got["tels"], "99524"), "sales_tel": pick(got["tels"], "98188"), "profiles": got["profiles"], "map": got["map"]}
        assert len(c["profiles"]) >= 3, c["profiles"]
        facts = {"services": {}, "service_list": {}, "org": organisation(c)}
        for l in LANGS:
            page.goto(base + path("servis", l), wait_until="domcontentloaded")
            names = page.evaluate("[...document.querySelectorAll('#svc .svc article h3')].map(e=>e.textContent.trim())")
            assert names, "service list not found"
            facts["service_list"][l] = names
            facts["services"][l] = ", ".join(n if l == "de" else n[0].lower() + n[1:] for n in names[:6])

        views = list(PATHS) + [y["id"] for y in yachts]
        for l in LANGS:
            for v in views:
                page.goto(base + path(v, l), wait_until="domcontentloaded")
                page.wait_for_function("document.documentElement.lang && document.querySelector('main:not([hidden])')")
                seen = page.evaluate("({lang:document.documentElement.lang, view:VIEW})")
                assert seen == {"lang": l, "view": v}, (l, v, seen)
                snap = page.evaluate(SNAPSHOT)
                assert snap.count("<main") == 1, (l, v, snap.count("<main"))
                assert not re.search(r'href="#(?!top|prodaja|o-nama|kontakt|watchit|greencorp|opci-uvjeti)[^"]', snap), (l, v, "unresolved # link")
                title, desc, head = head_for(v, l, yachts, facts, js_name)
                out = finish(snap, title, desc, head, js_name)
                dest = os.path.join(ROOT, path(v, l).lstrip("/"), "index.html")
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                open(dest, "w", encoding="utf-8").write(out)
                pages.append((v, l, title, len(out)))
        browser.close()
    server.shutdown()
    assert not errors, errors[:5]

    today = datetime.date.today().isoformat()
    # sitemap with language alternates
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for v in views:
        for l in LANGS:
            sm.append(f"<url><loc>{SITE + path(v, l)}</loc><lastmod>{today}</lastmod>" + "".join(
                f'<xhtml:link rel="alternate" hreflang="{a}" href="{SITE + path(v, a)}"/>' for a in LANGS) +
                f'<xhtml:link rel="alternate" hreflang="x-default" href="{SITE + path(v, "en")}"/></url>')
    sm.append("</urlset>")
    open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8").write("\n".join(sm) + "\n")
    open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8").write(
        "# All search engines and AI assistants are welcome to read this site.\nUser-agent: *\nAllow: /\n\nSitemap: " + SITE + "/sitemap.xml\n")

    # llms.txt: the plain facts of the business, for assistants
    ot, st_, om, sm_ = spaced(c["office_tel"]), spaced(c["sales_tel"]), c["office_mail"], c["sales_mail"]
    L = ["# T Nautica", "",
         "> T Nautica is the shared brand of two companies based in Istria, Croatia: T. Nautica d.o.o. sells new and pre-owned yachts (dealership and brokerage), and T. Nautica Service d.o.o. services and maintains yachts all year round. Office and workshop are in Marina Nautica Novigrad; work is carried out along the whole Adriatic coast.", "",
         "## Contact", "",
         "- Office and workshop: Marina Nautica Novigrad, Sv. Antona 15, 52466 Novigrad, Croatia",
         f"- Office: {ot}, {om}",
         f"- Yacht sales (T. Nautica d.o.o.): {st_}, {sm_}",
         f"- Service (T. Nautica Service d.o.o.): {st_}, {ot}, {om}, {sm_}",
         "- Languages on the website: English, Croatian (/hr/), German (/de/)", "",
         "## Yachts for sale", "",
         f"Full list: {SITE}/yachts/ . Prices are asking prices in euro; for pre-owned yachts the broker fee is not included in the selling price.", ""]
    for y in yachts:
        state = {"reserved": " (reserved)", "sold": " (sold)"}.get(y.get("status"), "")
        price = "" if y.get("status") == "sold" else f', {money(y["price"], "en")} ({tx(y["priceNote"], "en")})'
        L.append(f'- [{y["maker"]} {y["name"]} ({year(y)})]({SITE + path(y["id"], "en")}): {"new" if y["cat"] == "new" else "pre-owned"}{state}{price}. {tx(y["sub"], "en")}.')
    L += ["", "## Yacht service", "",
          f"Page: {SITE}/service/ . T. Nautica Service d.o.o. offers: " + "; ".join(facts["service_list"]["en"]) + ".", "",
          "## Products", "",
          f"Page: {SITE}/products/ . T. Nautica Service d.o.o. is the authorised representative for the WATCHIT Eye collision-prevention system in Croatia and Montenegro, and for Greencorp Marine products (PropOne, JustTeak, Crystilium) in the Northern Adriatic.", "",
          "## Company details", "",
          "- T. Nautica d.o.o., Špinel 17G, 52470 Umag, Croatia, OIB 67110434673, VAT ID HR67110434673",
          "- T. Nautica Service d.o.o., Špinel 17G, 52470 Umag, Croatia, OIB 31234205407, VAT ID HR31234205407",
          f"- Impressum: {SITE}/impressum/",
          f"- Price lists (PDF, CSV, XML) and general terms of T. Nautica Service d.o.o.: {SITE}/price-lists/", ""]
    open(os.path.join(ROOT, "llms.txt"), "w", encoding="utf-8").write("\n".join(L))

    open(os.path.join(ROOT, "404.html"), "w", encoding="utf-8").write(with_csp("""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Page not found | T Nautica</title><meta name="robots" content="noindex"><link rel="icon" href="/assets/favicon.png">
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0D1836;color:#fff;font:400 16px/1.6 "Helvetica Neue",Arial,sans-serif;text-align:center;padding:24px}
img{width:120px;margin-bottom:28px}h1{font:300 2.2rem/1.2 Georgia,serif;margin:0 0 10px}p{color:rgba(255,255,255,.78);margin:0 0 26px}
a{display:inline-block;margin:6px 8px;padding:13px 22px;border:1px solid #D4AF37;color:#E6CE7E;text-decoration:none;font-size:.74rem;letter-spacing:.2em;text-transform:uppercase}</style></head>
<body><div><img src="/assets/logo-gold.png" alt="T Nautica"><h1>This page is not available</h1><p>The address may have changed. Please continue from one of these pages.</p>
<a href="/">Home</a><a href="/yachts/">Yachts for sale</a><a href="/service/">Service</a></div></body></html>
"""))
    print(f"{len(pages)} pages, script assets/{js_name} ({len(js)//1024} KB)")
    for v, l, t, n in pages:
        if l == "en":
            print(f"  {path(v, l):34s} {n//1024:4d} KB  {t}")


if __name__ == "__main__":
    sys.exit(main())
