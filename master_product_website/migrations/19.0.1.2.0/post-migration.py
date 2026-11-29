# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    view = env.ref(
        "master_product_website.master_product_template_website_form_view",
        raise_if_not_found=False,
    )
    if view:
        view.unlink()
    # The field row belongs to this module (state='base'), so unlinking it
    # outside uninstall mode raises "This column contains module data".
    env["ir.model.fields"].sudo().with_context(_force_unlink=True).search(
        [("model", "=", "product.template"), ("name", "=", "website_catalog")]
    ).unlink()
    env["ir.model.data"].sudo().search(
        [
            ("module", "=", "master_product_website"),
            (
                "name",
                "in",
                (
                    "field_product_template__website_catalog",
                    "master_product_template_website_form_view",
                ),
            ),
        ]
    ).unlink()
