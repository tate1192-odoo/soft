# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMasterProductPdfReports(TransactionCase):
    """Smoke tests: every report template must render without QWeb errors."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "PDF Test Customer", "lang": "en_US"}
        )
        cls.product = cls.env["product.product"].create({"name": "PDF Test Product"})
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.partner.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": 2,
                            "price_unit": 100.0,
                        },
                    )
                ],
            }
        )

    def test_01_all_five_reports_render_html(self):
        for xmlid in (
            "master_product_pdf.master_v1_menu",
            "master_product_pdf.master_v2_menu",
            "master_product_pdf.master_v3_menu",
            "master_product_pdf.sale_agreement_menu",
            "master_product_pdf.sale_proforma_menu",
        ):
            report = self.env.ref(xmlid)
            html, report_type = report._render_qweb_html(
                report.report_name, self.order.ids
            )
            self.assertEqual(report_type, "html")
            self.assertIn(self.order.name, html.decode())

    def test_02_title_follows_order_state(self):
        # v1 (Executive), v2 (Minimal) and v3 (Editorial) share the cover
        # language: the big right-side title says "Price Quotation" / "Order"
        # and the number lives in the info bar instead of the title.
        report_v1 = self.env.ref("master_product_pdf.master_v1_menu")
        report_v2 = self.env.ref("master_product_pdf.master_v2_menu")
        report_v3 = self.env.ref("master_product_pdf.master_v3_menu")
        for report in (report_v1, report_v2, report_v3):
            html, _ = report._render_qweb_html(report.report_name, self.order.ids)
            html = html.decode()
            self.assertIn("Price Quotation", html)
            self.assertIn("Quotation No", html)
            self.assertIn("Validity", html)
            self.assertNotIn("Order</h1>", html)
        self.order.action_confirm()
        for report in (report_v1, report_v2, report_v3):
            html, _ = report._render_qweb_html(report.report_name, self.order.ids)
            html = html.decode()
            self.assertIn("Order</h1>", html)
            self.assertIn("Order No", html)
            self.assertNotIn("Price Quotation", html)
            self.assertNotIn("Quotation No", html)
            self.assertNotIn("Validity", html)

    def test_03_v1_v2_and_v3_use_plutoprint_engine(self):
        for xmlid, paperformat_xmlid in (
            (
                "master_product_pdf.master_v1_menu",
                "master_product_pdf.a4_paper_pluto_v1",
            ),
            (
                "master_product_pdf.master_v2_menu",
                "master_product_pdf.a4_paper_pluto_v2",
            ),
            (
                "master_product_pdf.master_v3_menu",
                "master_product_pdf.a4_paper_pluto_v3",
            ),
        ):
            report = self.env.ref(xmlid)
            self.assertEqual(report.pluto_pdf_engine, "pluto")
            self.assertEqual(
                report.paperformat_id, self.env.ref(paperformat_xmlid)
            )
        # The agreement and proforma reports keep the standard wkhtmltopdf
        # pipeline for now.
        for xmlid in (
            "master_product_pdf.sale_agreement_menu",
            "master_product_pdf.sale_proforma_menu",
        ):
            self.assertEqual(self.env.ref(xmlid).pluto_pdf_engine, "wkhtmltopdf")

    def test_04_v1_v2_and_v3_render_pdf_via_plutoprint(self):
        import io
        from contextlib import nullcontext
        from unittest.mock import patch

        from odoo.tools.pdf import PdfReader

        report_model = type(self.env["ir.actions.report"])
        fetch_patch = patch.object(
            report_model, "_pluto_fetch_resource", return_value=(b"", "text/css")
        )
        cookie_patch = patch.object(
            report_model, "_pluto_asset_cookie", new=lambda self: nullcontext(None)
        )
        with fetch_patch, cookie_patch:
            for xmlid in (
                "master_product_pdf.master_v1_menu",
                "master_product_pdf.master_v2_menu",
                "master_product_pdf.master_v3_menu",
            ):
                report = self.env.ref(xmlid)
                pdf_content, report_type = report.with_context(
                    force_report_rendering=True
                )._render_qweb_pdf(report.report_name, self.order.ids)
                self.assertEqual(report_type, "pdf")
                self.assertTrue(pdf_content.startswith(b"%PDF"))
                pages = PdfReader(io.BytesIO(pdf_content)).pages
                self.assertGreaterEqual(len(pages), 1)
                text = "".join(page.extract_text() or "" for page in pages)
                self.assertIn(self.order.name, text)

    def test_05_v3_editorial_layout(self):
        report = self.env.ref("master_product_pdf.master_v3_menu")
        html, _ = report._render_qweb_html(report.report_name, self.order.ids)
        html = html.decode()
        # Cover blocks and the four-column info bar.
        self.assertIn("master-v3-editorial", html)
        self.assertIn("ed3-cover-top", html)
        self.assertIn("ed3-infobar", html)
        # The light grey page is part of the v3 identity and is injected from
        # the template so it never leaks into the shared report bundle.
        self.assertIn("@page { background: #EAECEF; }", html)
        # Order lines (column widths on <col>) and the totals block.
        self.assertIn("ed3-table", html)
        self.assertIn("<colgroup>", html)
        self.assertIn("ed3-totals", html)
        self.assertIn("master_product_pdf/qr", html)

    def test_07_v2_keeps_commercial_fields(self):
        """The v2 layout must keep printing the fields the 19.0 template printed."""
        from odoo import fields

        self.partner.write(
            {"vat": "1234567890", "street": "Test Street 1", "city": "Istanbul"}
        )
        self.env.company.write({"street": "Company Street 9", "city": "Ankara"})
        payment_term = self.env["account.payment.term"].create(
            {"name": "Probe Payment Term", "note": "Pay within 10 days."}
        )
        fiscal_position = self.env["account.fiscal.position"].create(
            {"name": "Probe Fiscal Position", "note": "Fiscal note text."}
        )
        self.order.write(
            {
                "client_order_ref": "REF-42",
                "commitment_date": fields.Datetime.now(),
                "payment_term_id": payment_term.id,
                "fiscal_position_id": fiscal_position.id,
                # 1x1 transparent PNG, base64 encoded: Image validates the payload.
                "signature": (
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
                    "2mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
                ),
                "signed_by": "Signed Customer",
            }
        )
        report = self.env.ref("master_product_pdf.master_v2_menu")
        html, _ = report._render_qweb_html(report.report_name, self.order.ids)
        html = html.decode()
        for needle in (
            "REF-42",  # client_order_ref
            "Test Street 1",  # customer address
            "1234567890",  # customer VAT number
            "Pay within 10 days.",  # payment term note
            "Fiscal note text.",  # fiscal position note
            "Signed Customer",  # buyer signature
            "Company Street 9",  # seller address in the header
            "Your Reference",
            "Delivery Date",
        ):
            self.assertIn(needle, html)

    def test_06_v2_minimal_layout(self):
        report = self.env.ref("master_product_pdf.master_v2_menu")
        html, _ = report._render_qweb_html(report.report_name, self.order.ids)
        html = html.decode()
        # Cover blocks and the four-column info bar.
        self.assertIn("master-v2-minimal", html)
        self.assertIn("ms-cover-top", html)
        self.assertIn("ms-meta", html)
        # Order lines (column widths on <col>) and the totals block.
        self.assertIn("ms-table", html)
        self.assertIn("<colgroup>", html)
        self.assertIn("ms-totals", html)
        self.assertIn("master_product_pdf/qr", html)
