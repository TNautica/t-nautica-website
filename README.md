# T Nautica website

Static website for **t-nautica.com**: yacht sales (T. Nautica d.o.o.) and yacht service, products and systems (T. Nautica Service d.o.o.).

- `index.html` is the whole site: markup, styles, script, translations (EN base, HR, DE).
- `assets/` holds photos, logos and brochure PDFs.
- No build step. Publish the repository root as it is.

## Yacht listings

Listings are objects in `const YACHTS=[...]` inside `index.html`; each yacht's pictures sit in `assets/<id>/`.
Add a new yacht at the top of the array. `status` can be `available`, `reserved` or `sold`.

## Contact form

Enquiries are sent through Web3Forms to info@t-nautica.com (`FORM_KEY` in `index.html`). If sending fails, the visitor gets a ready-made e-mail instead.
