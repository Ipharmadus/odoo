===========================================
Pharmadus Payment Document (Extended)
===========================================

Extensión del módulo ``pharmadus_account_payment_document`` de Comunitea
(commit ``fb92869`` de la rama 18.0) para el repositorio ``Ipharmadus/odoo``.
Se renombra a ``pharmadus_account_payment_document_ext`` para no colisionar con
el módulo original si ambos repositorios están en el addons path.

Añade a las facturas de cliente (``account.move``):

- ``payment_document_delivered``: documento de pago entregado.
- ``payment_document_date``: fecha/hora de entrega del documento de pago; se
  rellena al marcar la casilla y se limpia al desmarcarla.
- ``payment_date_planned``: fecha de pago planificada (``Date``), equivalente
  al campo homónimo de Odoo 8.

Los tres campos están disponibles en el formulario y en el listado de facturas
de cliente, y se añaden filtros de búsqueda para documento entregado/no
entregado y con/sin fecha de pago planificada.

Migración de datos
==================

El ``post_init_hook`` recupera los valores de la tabla legacy
``account_invoice`` usando ``account_move.old_invoice_id``, para los campos
``payment_document_delivered``, ``payment_document_date`` y
``payment_date_planned``. Solo se actualizan las facturas que tienen algún
valor en esos campos.

Basta con instalar el módulo en la base migrada; no usa el módulo
``custom_views`` de Odoo 8.
