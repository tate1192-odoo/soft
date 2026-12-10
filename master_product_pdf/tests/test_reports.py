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
        # v3: "Quotation #" / "Order #" title. v1 (Executive): big right-side
        # title "Price Quotation" / "Order", number lives in the info bar.
        report_v1 = self.env.ref("master_product_pdf.master_v1_menu")
        report_v3 = self.env.ref("master_product_pdf.master_v3_menu")
        html, _ = report_v3._render_qweb_html(report_v3.report_name, self.order.ids)
        html = html.decode()
        self.assertIn("Quotation #", html)
        self.assertNotIn("Order #", html)
        html, _ = report_v1._render_qweb_html(report_v1.report_name, self.order.ids)
        html = html.decode()
        self.assertIn("Price Quotation", html)
        self.assertIn("Quotation No", html)
        self.assertIn("Validity", html)
        self.order.action_confirm()
        html, _ = report_v3._render_qweb_html(report_v3.report_name, self.order.ids)
        html = html.decode()
        self.assertIn("Order #", html)
        self.assertNotIn("Quotation #", html)
        html, _ = report_v1._render_qweb_html(report_v1.report_name, self.order.ids)
        html = html.decode()
        self.assertIn("Order</h1>", html)
        self.assertIn("Order No", html)
        self.assertNotIn("Price Quotation", html)
        self.assertNotIn("Quotation No", html)
        self.assertNotIn("Validity", html)

    def test_03_v1_uses_plutoprint_engine(self):
        report_v1 = self.env.ref("master_product_pdf.master_v1_menu")
        self.assertEqual(report_v1.pluto_pdf_engine, "pluto")
        self.assertEqual(
            report_v1.paperformat_id,
            self.env.ref("master_product_pdf.a4_paper_pluto_v1"),
        )
        # Every other report keeps the standard wkhtmltopdf pipeline for now.
        for xmlid in (
            "master_product_pdf.master_v2_menu",
            "master_product_pdf.master_v3_menu",
            "master_product_pdf.sale_agreement_menu",
            "master_product_pdf.sale_proforma_menu",
        ):
            self.assertEqual(self.env.ref(xmlid).pluto_pdf_engine, "wkhtmltopdf")

    def test_04_v1_renders_pdf_via_plutoprint(self):
        import io
        from contextlib import nullcontext
        from unittest.mock import patch

        from odoo.tools.pdf import PdfReader

        report_v1 = self.env.ref("master_product_pdf.master_v1_menu")
        report_model = type(self.env["ir.actions.report"])
        fetch_patch = patch.object(
            report_model, "_pluto_fetch_resource", return_value=(b"", "text/css")
        )
        cookie_patch = patch.object(
            report_model, "_pluto_asset_cookie", new=lambda self: nullcontext(None)
        )
        with fetch_patch, cookie_patch:
            pdf_content, report_type = report_v1.with_context(
                force_report_rendering=True
            )._render_qweb_pdf(report_v1.report_name, self.order.ids)
        self.assertEqual(report_type, "pdf")
        self.assertTrue(pdf_content.startswith(b"%PDF"))
        pages = PdfReader(io.BytesIO(pdf_content)).pages
        self.assertGreaterEqual(len(pages), 1)
        text = "".join(page.extract_text() or "" for page in pages)
        self.assertIn(self.order.name, text)
