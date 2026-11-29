Master Product PDF
==================

Technical module name: ``master_product_pdf``.

The module provides Master v1/v2/v3 quotation reports, the sales agreement
report and the proforma invoice report.

Legacy installations named ``master_pdf`` are merged automatically into
``master_product_pdf`` by the ``pre_init_hook`` on the first installation of
the renamed module. Existing XML IDs, report actions and module dependencies
are preserved.

The legacy ``/master_pdf/qr`` HTTP route remains as an alias; new reports use
``/master_product_pdf/qr``.

The ``sale_terms``, ``sale_proforma`` and ``sale_agreement`` modules must be
available in the active addons path before installing ``master_product_pdf``.
