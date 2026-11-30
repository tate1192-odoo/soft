# -*- coding: utf-8 -*-
# Copyright 2026 Softteknik Bilisim
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).

import io
from contextlib import nullcontext
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged
from odoo.tools.pdf import PdfReader

REPORT_MODEL = "ir.actions.report"
REPORT_NAME = "pluto_pdf_engine.test_document"


@tagged("post_install", "-at_install")
class TestPlutoPdfEngine(TransactionCase):
    """The engine must render PDFs, one document per record, without network."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.ui.view"].create(
            {
                "name": "pluto_pdf_engine.test_document",
                "type": "qweb",
                "key": REPORT_NAME,
                "arch": """<t t-name="pluto_pdf_engine.test_document">
                    <t t-call="web.html_container">
                        <t t-foreach="docs" t-as="o">
                            <t t-call="web.external_layout">
                                <div class="page">
                                    <h1 t-out="o.name"/>
                                    <p>Pluto engine test body</p>
                                </div>
                            </t>
                        </t>
                    </t>
                </t>""",
            }
        )
        cls.report = cls.env[REPORT_MODEL].create(
            {
                "name": "Pluto Test Report",
                "model": "res.partner",
                "report_type": "qweb-pdf",
                "report_name": REPORT_NAME,
                "paperformat_id": cls.env.ref("base.paperformat_euro").id,
                "pluto_pdf_engine": "pluto",
            }
        )
        cls.partners = cls.env["res.partner"].create(
            [
                {"name": "Pluto Partner One"},
                {"name": "Pluto Partner Two"},
            ]
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _offline(self):
        """Patch the HTTP resource fetch, the tests must not need a server."""
        report_model = type(self.env[REPORT_MODEL])
        return (
            patch.object(
                report_model, "_pluto_fetch_resource", return_value=(b"", "text/css")
            ),
            patch.object(
                report_model, "_pluto_asset_cookie", new=lambda self: nullcontext(None)
            ),
        )

    def _pdf_pages(self, content):
        self.assertTrue(content.startswith(b"%PDF"), "not a PDF document")
        return PdfReader(io.BytesIO(content)).pages

    # ------------------------------------------------------------------
    # Engine selection
    # ------------------------------------------------------------------
    def test_default_engine_is_wkhtmltopdf(self):
        report = self.env[REPORT_MODEL].create(
            {
                "name": "Default engine report",
                "model": "res.partner",
                "report_type": "qweb-pdf",
                "report_name": REPORT_NAME,
            }
        )
        self.assertEqual(report.pluto_pdf_engine, "wkhtmltopdf")
        self.assertEqual(self.report.pluto_pdf_engine, "pluto")

    def test_wkhtmltopdf_engine_keeps_the_core_pipeline(self):
        self.report.pluto_pdf_engine = "wkhtmltopdf"
        report_model = type(self.env[REPORT_MODEL])
        with (
            patch.object(report_model, "get_wkhtmltopdf_state", return_value="ok"),
            patch.object(
                report_model, "_run_wkhtmltopdf", return_value=b"%PDF-1.4 core"
            ) as run_wkhtmltopdf,
            patch.object(report_model, "_pluto_render") as pluto_render,
        ):
            self.report._render_qweb_pdf_prepare_streams(
                self.report.report_name, {}, res_ids=self.partners[:1].ids
            )
        run_wkhtmltopdf.assert_called_once()
        pluto_render.assert_not_called()

    # ------------------------------------------------------------------
    # Paperformat mapping
    # ------------------------------------------------------------------
    def test_page_size_follows_paperformat_orientation(self):
        portrait = self.env.ref("base.paperformat_euro")
        width, height = self.report._pluto_page_size(portrait)
        self.assertAlmostEqual(width, 210.0, places=2)
        self.assertAlmostEqual(height, 297.0, places=2)

        landscape = self.env["report.paperformat"].create(
            {
                "name": "Pluto A4 landscape",
                "format": "A4",
                "orientation": "Landscape",
            }
        )
        width, height = self.report._pluto_page_size(landscape)
        self.assertAlmostEqual(width, 297.0, places=2)
        self.assertAlmostEqual(height, 210.0, places=2)

    def test_page_size_supports_custom_format(self):
        paperformat = self.env["report.paperformat"].create(
            {
                "name": "Pluto 80mm roll",
                "format": "custom",
                "page_width": 80,
                "page_height": 150,
                "orientation": "Portrait",
                "margin_top": 2,
                "margin_bottom": 2,
                "margin_left": 2,
                "margin_right": 2,
            }
        )
        width, height = self.report._pluto_page_size(paperformat)
        self.assertAlmostEqual(width, 80.0, places=2)
        self.assertAlmostEqual(height, 150.0, places=2)

    def test_landscape_override(self):
        portrait = self.env.ref("base.paperformat_euro")
        width, height = self.report._pluto_page_size(
            portrait, {"data-report-landscape": "True"}
        )
        self.assertAlmostEqual(width, 297.0, places=2)
        self.assertAlmostEqual(height, 210.0, places=2)
        # The report template attribute is a string: "False" must not be truthy.
        width, height = self.report._pluto_page_size(
            portrait, {"data-report-landscape": "False"}
        )
        self.assertAlmostEqual(width, 210.0, places=2)
        self.assertAlmostEqual(height, 297.0, places=2)

    def test_zoom_matches_wkhtmltopdf(self):
        paperformat = self.env.ref("base.paperformat_euro")
        # Odoo: --dpi 90, --zoom 96/90, smart shrinking on
        self.assertAlmostEqual(
            self.report._pluto_zoom(paperformat), 0.8 * 96.0 / (paperformat.dpi or 96.0)
        )
        paperformat.write({"disable_shrinking": True})
        self.assertAlmostEqual(
            self.report._pluto_zoom(paperformat), 96.0 / paperformat.dpi
        )
        paperformat.write({"dpi": 96, "disable_shrinking": False})
        self.assertAlmostEqual(self.report._pluto_zoom(paperformat), 0.8)

    def test_page_css_uses_paperformat_values(self):
        css = self.report._pluto_page_css(
            width=210.0,
            height=297.0,
            margins=(40.0, 7.0, 20.0, 7.0),
            has_header=True,
            has_footer=True,
        )
        self.assertIn("size: 210.00mm 297.00mm;", css)
        self.assertIn("margin: 40.00mm 7.00mm 20.00mm 7.00mm;", css)
        self.assertIn("element(pluto_header)", css)
        self.assertIn("element(pluto_footer)", css)
        self.assertIn("running(pluto_header)", css)
        self.assertIn("counter(page)", css)

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def test_render_single_record(self):
        fetch_patch, cookie_patch = self._offline()
        with fetch_patch, cookie_patch:
            pdf_content, report_type = self.report.with_context(
                force_report_rendering=True
            )._render_qweb_pdf(self.report.report_name, self.partners[:1].ids)
        self.assertEqual(report_type, "pdf")
        pages = self._pdf_pages(pdf_content)
        self.assertEqual(len(pages), 1)
        self.assertIn("Pluto Partner One", pages[0].extract_text())

    def test_render_one_document_per_record(self):
        fetch_patch, cookie_patch = self._offline()
        with fetch_patch, cookie_patch:
            streams = self.report._render_qweb_pdf_prepare_streams(
                self.report.report_name, {}, res_ids=self.partners.ids
            )
        self.assertEqual(set(streams), set(self.partners.ids))
        for partner in self.partners:
            pages = self._pdf_pages(streams[partner.id]["stream"].getvalue())
            self.assertEqual(len(pages), 1)
            self.assertIn(partner.name, pages[0].extract_text())
