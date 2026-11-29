# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMasterProduct(TransactionCase):
    def test_01_product_extensions_are_registered(self):
        template_fields = self.env["product.template"]._fields
        for field_name in (
            "gtip_code",
            "proforma_name",
            "product_model",
            "standard_features",
            "capacity_information",
            "installation_info",
            "origin_id",
            "product_kind",
        ):
            self.assertIn(field_name, template_fields)
        self.assertIn("is_default", self.env["product.supplierinfo"]._fields)

    def test_02_removed_pdf_image_is_not_defined(self):
        self.assertNotIn("pdf_jpeg", self.env["product.product"]._fields)
        self.assertNotIn("pdf_jpeg", self.env["product.template"]._fields)
