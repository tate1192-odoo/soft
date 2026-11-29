# Copyright 2026 - Today Softteknik (<https://www.softteknik.com>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "Master Product Sale",
    "summary": "Master product sales snapshots, bank templates and optional order-date editing",
    "category": "Sales/Sales",
    "author": "Softteknik Bilişim",
    "website": "https://softteknik.com",
    "license": "AGPL-3",
    "version": "19.0.1.1.0",
    "depends": [
        "sale_management",
        "sale_stock",
        "master_product",
    ],
    "data": [
        "security/master_product_sale_security.xml",
        "security/ir.model.access.csv",
        "views/sale_order_views.xml",
        "views/bank_template_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
