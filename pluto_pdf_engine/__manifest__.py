# -*- coding: utf-8 -*-
# Copyright 2026 Softteknik Bilisim
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).

{
    "name": "PlutoPrint PDF Engine",
    "version": "19.0.1.0.0",
    "category": "Technical",
    "summary": "Render QWeb PDF reports with PlutoPrint, chosen per report action",
    "description": """
PlutoPrint PDF Engine
=====================

Adds a per report engine selection on report actions. The reports set to
PlutoPrint are converted in-process by the `plutoprint` Python library instead
of spawning the `wkhtmltopdf` binary; every other report keeps the standard
Odoo pipeline.

Features:

* per report engine selection (no global hijack, no fallback surprises);
* header/footer repeated on every page through CSS paged media
  (``position: running()`` + ``@page`` margin boxes);
* page numbers, paper size and margins taken from the report paperformat;
* one document per record, so bulk printing keeps one PDF per record;
* assets (CSS, fonts, images) fetched through the Odoo HTTP server with the
  cookies of the user who prints, and cached for the whole print job.

Known rendering differences with wkhtmltopdf:

* no JavaScript execution (Odoo report assets are CSS only, so this is fine);
* CSS grid is not supported by the layout engine, flexbox is;
* ``dpi``, ``header spacing`` and ``disable smart shrinking`` are wkhtmltopdf
  options and are ignored.

Documentation: https://plutoprint.readthedocs.io
""",
    "author": "Softteknik Bilisim",
    "website": "https://softteknik.com",
    "license": "LGPL-3",
    "depends": [
        "base",
        "web",
    ],
    "external_dependencies": {
        "python": ["plutoprint"],
    },
    "data": [
        "views/ir_actions_report_views.xml",
    ],
    "installable": True,
    "auto_install": False,
    "application": False,
}
