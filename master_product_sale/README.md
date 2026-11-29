Master Product Sale
===================

master_product_sale, master_product ürün verilerini satış siparişlerinde
kullanan genişletmeleri ve banka şablonlarını içerir.

Özellikler
----------

- Satış siparişinde ilk makine ürününü master_product_id olarak seçer.
- Standart özellik ve kapasite bilgilerini ürün şablonundan siparişe kopyalar.
- sale.bank.template modeli, banka şablonu görünümleri ve menüsü.
- Onaylı siparişlerin tarihini opsiyonel olarak düzenleme izni.

Bağımlılıklar
-------------

- master_product
- sale_management
- sale_stock

Testler
-------

::

    odoo-bin -c <odoo.conf> -d <db> -i master_product_sale \
      --test-enable --test-tags /master_product_sale --stop-after-init

Mevcut sipariş veritabanında taşıma sonrası::

    odoo-bin -c <odoo.conf> -d <db> -u master_product --stop-after-init
    odoo-bin -c <odoo.conf> -d <db> -i master_product_sale --stop-after-init
