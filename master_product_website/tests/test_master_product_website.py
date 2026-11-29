# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMasterProductWebsite(TransactionCase):
    def test_01_removed_catalog_field_is_not_defined(self):
        self.assertNotIn("website_catalog", self.env["product.template"]._fields)

    def test_02_website_templates_resolve(self):
        self.assertTrue(self.env.ref("master_product_website.master_product"))
        self.assertTrue(
            self.env.ref("master_product_website.s_master_product_features")
        )
