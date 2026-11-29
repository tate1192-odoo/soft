# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import SUPERUSER_ID, api


_SALE_XML_IDS = {
    "access_sale_bank_template",
    "action_sale_bank_template",
    "master_quotation_view_list",
    "master_sale_order_view_form",
    "master_sale_order_view_list",
    "master_view_sales_order_filter",
    "menu_bank_invoice_template_sale",
    "model_sale_bank_template",
    "model_sale_order",
    "sale_bank_template_form_view",
    "sale_bank_template_list_view",
    "sale_bank_template_search_view",
}
_SALE_XML_ID_PREFIXES = (
    "field_sale_bank_template__",
    "field_sale_order__",
    "selection__sale_bank_template__",
)


def _move_sale_xml_ids(env):
    data = env["ir.model.data"].sudo().search([("module", "=", "master_product")])
    for item in data:
        if item.name not in _SALE_XML_IDS and not item.name.startswith(
            _SALE_XML_ID_PREFIXES
        ):
            continue
        target = env["ir.model.data"].sudo().search(
            [
                ("module", "=", "master_product_sale"),
                ("name", "=", item.name),
            ]
        )
        if target:
            item.unlink()
        else:
            item.write({"module": "master_product_sale"})


def _remove_pdf_jpeg_artifacts(env):
    for module_name in ("master_product_pdf", "master_pdf", "silver_pdf"):
        view = env.ref(
            f"{module_name}.master_product_template_image_view_form",
            raise_if_not_found=False,
        )
        if view:
            view.unlink()
        env["ir.model.data"].sudo().search(
            [
                ("module", "=", module_name),
                ("name", "=", "master_product_template_image_view_form"),
            ]
        ).unlink()

    env["ir.model.data"].sudo().search(
        [
            ("module", "=", "master_product"),
            ("name", "=", "field_product_product__pdf_jpeg"),
        ]
    ).unlink()
    # The field row belongs to this module (state='base'), so unlinking it
    # outside uninstall mode raises "This column contains module data".
    env["ir.model.fields"].sudo().with_context(_force_unlink=True).search(
        [
            ("model", "in", ("product.product", "product.template")),
            ("name", "=", "pdf_jpeg"),
        ]
    ).unlink()


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    _move_sale_xml_ids(env)
    _remove_pdf_jpeg_artifacts(env)

    menu = env.ref(
        "master_product_sale.menu_bank_invoice_template_sale",
        raise_if_not_found=False,
    )
    action = env.ref(
        "master_product_sale.action_sale_bank_template",
        raise_if_not_found=False,
    )
    if menu and action:
        menu.write({"action": f"ir.actions.act_window,{action.id}"})
