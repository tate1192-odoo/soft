# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMasterProductPdfNamespace(TransactionCase):
    def test_01_xml_ids_resolve_in_the_current_module(self):
        for xmlid in (
            "master_product_pdf.a4_paper_pdf",
            "master_product_pdf.master_v1_menu",
            "master_product_pdf.master_v2_menu",
            "master_product_pdf.master_v3_menu",
            "master_product_pdf.sale_agreement_menu",
            "master_product_pdf.sale_proforma_menu",
        ):
            self.assertTrue(self.env.ref(xmlid))

    def test_02_report_actions_use_the_current_module_namespace(self):
        reports = self.env["ir.actions.report"].search(
            [("report_name", "like", "master_product_pdf.%")]
        )
        self.assertEqual(len(reports), 5)
        for report in reports:
            self.assertTrue(report.report_name.startswith("master_product_pdf."))
            self.assertFalse(report.report_name.startswith("master_pdf."))
