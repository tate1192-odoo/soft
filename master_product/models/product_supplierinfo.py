from odoo import fields, models


class ProductSupplierinfo(models.Model):
    _inherit = 'product.supplierinfo'

    is_default = fields.Boolean(
        string='Default for Proforma',
        help='If checked, this vendor is the one shown on proforma and '
             'quotation documents when the product is the order\'s master '
             'product. Only one vendor per product template should be '
             'flagged. If none is flagged, the first vendor (lowest '
             'sequence) is used as a fallback.',
        default=False,
        index=True,
    )
