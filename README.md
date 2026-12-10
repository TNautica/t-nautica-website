# T Nautica website

Static website for **t-nautica.com**: yacht sales (T. Nautica d.o.o.) and yacht service, products and systems (T. Nautica Service d.o.o.). Hosted on GitHub Pages from the repository root.

## How it is put together

- `src/index.html` is the **source**: markup, styles, listing data, translations (EN base, HR, DE) and page logic in one file. Edit only this file.
- `assets/` holds photos, logos and brochure PDFs.
- `build.py` writes the published pages from the source. **Run `python3 build.py` after every change**, then commit everything.

Everything else in the repository root is written by the build and must not be edited by hand: `index.html`, `yachts/`, `service/`, `products/`, `about/`, `impressum/`, `terms/`, `privacy/`, the same again under `hr/` and `de/`, `assets/app.<hash>.js`, `sitemap.xml`, `robots.txt`, `llms.txt`, `404.html`.

## Addresses

Every view has its own address in each language, so search engines can list each yacht and each service page:

| View | English | Croatian | German |
|---|---|---|---|
| Home | `/` | `/hr/` | `/de/` |
| Yachts for sale | `/yachts/` (`#new`, `#used` set the filter) | `/hr/yachts/` | `/de/yachts/` |
| One yacht | `/yachts/<id>/` | `/hr/yachts/<id>/` | `/de/yachts/<id>/` |
| Service | `/service/` | `/hr/service/` | `/de/service/` |
| Products | `/products/` (`#watchit`, `#greencorp`) | `/hr/products/` | `/de/products/` |
| About us | `/about/` | `/hr/about/` | `/de/about/` |
| Legal | `/impressum/`, `/terms/`, `/privacy/` | under `/hr/` | under `/de/` |

Each page is saved fully drawn, with its own title, description, canonical address, language alternates (hreflang), share image and schema.org data. Titles and descriptions for the fixed pages are in `META` at the top of `build.py`; yacht pages take theirs from the listing data. Links in the source are written as `#name` (`#ponuda`, `#servis`, `#kontakt`, a yacht id) and turned into real addresses by the page script.

## Yacht listings

Listings are objects in `const YACHTS=[...]` inside `src/index.html`; each yacht's pictures sit in `assets/<id>/`.
`status` can be `available`, `reserved` or `sold`. After adding, changing or removing a yacht, run the build: it creates or removes the yacht's pages and updates the sitemap and `llms.txt`.

## Build requirements

Python 3 with the `playwright` package, and Chrome (`/usr/bin/google-chrome`, or set the `CHROME` environment variable). To look at the result locally: `python3 -m http.server` in the repository root.

## Google tag and cookie choice

`build.py` writes the Google tag (`GTAG_ID`: Google Analytics, linked to Google Ads) into the head of every published page. The source page carries no tag, so builds and local previews of `src/index.html` report no visits.

Google consent mode stays on "denied" until the visitor chooses "Accept" in the cookie notice; until then no analytics or advertising cookies are set. The choice is kept in the browser under `tn-consent` and can be changed from "Cookie settings" in the footer. The privacy page describes this in all three languages: keep it in step with any change here.

The page script reports two events: `generate_lead` when the contact form has been sent, and `contact_click` for a tap on a phone number or an e-mail address. The servers the tag may reach are listed in `GOOGLE_HOSTS` in `build.py` (content security policy).

## Contact form

Enquiries are sent through Web3Forms to info@t-nautica.com (`FORM_KEY` in `src/index.html`). If sending fails, the visitor gets a ready-made e-mail instead.
