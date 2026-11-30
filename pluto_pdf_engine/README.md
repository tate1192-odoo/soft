# PlutoPrint PDF Engine (Odoo 19)

Adds a **per report** PDF engine selection on `ir.actions.report`. Reports set
to *PlutoPrint* are converted in-process by the
[plutoprint](https://plutoprint.readthedocs.io) Python library; every other
report keeps the standard Odoo pipeline (`wkhtmltopdf`).

The point is not to replace `wkhtmltopdf` everywhere: it is to get a modern,
fast, dependency-free renderer for the reports that need it, without changing
the behaviour of the rest.

## Installation

    pip install plutoprint
    # restart the Odoo service, then install the module

The module declares `plutoprint` as an external dependency, so Odoo refuses to
install it when the library is missing.

## Configuration

1. *Settings → Technical → Actions → Reports* (developer mode).
2. Open a QWeb PDF report.
3. Set **PDF Engine** to *PlutoPrint*.

Paper size, orientation and margins come from the report paperformat, exactly as
with `wkhtmltopdf`. `dpi`, `header spacing` and `disable smart shrinking` are
wkhtmltopdf-only options and are ignored by this engine.

## How it works

    QWeb report  ->  _render_qweb_html()          (Odoo, current user rights)
                 ->  _prepare_html()              (Odoo: body / header / footer)
                 ->  page CSS + running elements  (this module)
                 ->  plutoprint.Book()            (this module, in-process)
                 ->  one PDF stream per record

Header and footer are re-injected as CSS paged media *running elements*
(`position: running()` plus `@page` margin boxes). That is what makes them
repeat on every page without any JavaScript, while Odoo's `.page` / `.topage`
spans are filled by CSS counters.

Because the document is rendered **per record**, a bulk print produces one
document per record (never a stack of every record header on every page), and
the assets (stylesheets, fonts, images) are downloaded once and cached for the
whole print job. The download goes through the Odoo HTTP server with a
temporary session cookie, so private attachments and images resolve like they
do for `wkhtmltopdf`; the temporary session is deleted afterwards.

## Known limitations

* The layout engine has no JavaScript. Odoo report bundles are CSS only, so
  standard reports are fine; a custom report that builds its content with JS
  will not render.
* CSS grid is not supported (flexbox is). Reports using `display: grid` will
  fall back to block layout.
* PDF outlines/bookmarks are not generated.
* A report that ships its own header/footer styling must let this module drive
  the page boxes: the header/footer HTML is placed in the page margin boxes.

## Tests

    odoo-bin -d <db> -i pluto_pdf_engine --test-enable --stop-after-init \
        --test-tags /pluto_pdf_engine

The tests render real documents and parse them back with `pypdf`; the HTTP
resource fetch is stubbed, so they run offline.
