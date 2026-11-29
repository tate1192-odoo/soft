# -*- coding: utf-8 -*-
{
    "name": "Master Product",
    "summary": "Master product classifications, technical content and supplier defaults",
    'author': 'Softteknik Bilişim',
    "website": "https://softteknik.com",
    "license": "AGPL-3",
    "category": "Uncategorized",
    'version': '19.0.2.0.0',
    'depends': [
        'product',
    ],
    'data': [
        # 'data/product_template.xml',
        'views/product_template_view.xml',
        'views/product_supplierinfo_view.xml',
        # 'views/res_partner_bank_view.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
