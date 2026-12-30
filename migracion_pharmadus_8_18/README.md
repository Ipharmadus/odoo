# Migración Pharmadus 8 18

Utilidades de consola para migrar datos de Pharmadus desde Odoo 8 hacia Odoo 18 sin acoplar la lógica al módulo Odoo.

## Estructura

- `config.example.json`: ejemplo de configuración para conexiones origen y destino.
- `scripts/odoo_xmlrpc.py`: cliente XML-RPC reutilizable.
- `scripts/migrate_product_specifications.py`: primer script para migrar los campos de la pestaña "Especificaciones" de `product.template`, incluido el aviso de producción (`production_warning` en Odoo 8 → `pharmadus_production_warning` en Odoo 18).
- `scripts/set_transport_subline_price_zero.py`: pone el precio de venta (`product.template.list_price`) a 0 en todas las plantillas de la sublínea «PH - Prest - Transporte» (activas y archivadas). Simula por defecto, es idempotente y admite `--revert-out`.
- `scripts/migrate_product_extra_categories.py`: pasa las categorías extra de Odoo 8 (`categ_ids`, las ramas bajo `NoContable`) a etiquetas `product.tag` del producto en Odoo 18. Excluye `NoContable`, `Departamento`, `Para_Comisiones`, `Farmacia` y `Horeca`.
- `scripts/migrate_product_expiry.py`: migra `use_time` de Odoo 8 a `expiration_time` (grupo `activar`), calcula `alert_time` como un tercio de la caducidad más 60 días, reinicia `use_time` y `removal_time` y activa `use_expiration_date`. Por defecto ejecuta `--sugerencias todas`: los productos que en SIGI solo tenían alerta también reciben `expiration_time = alert_time` y `alert_time = 60` (o `alert_time - 1` si es menor).
- `scripts/migrate_user_signatures.py`: migra firmas de `res.users.signature_moved1` a `res.users.pharmadus_signature_image`.
- `scripts/migrate_customer_valued_picking.py`: marca `res.partner.valued_picking` en todos los clientes de Odoo 18.
- `scripts/create_production_lines.py`: crea las líneas de producción de SIGI (modelo `mrp.routing` de Odoo 8) como centros de trabajo de Odoo 18, con su etiqueta.
- `scripts/export_source_lines_map.py` y `scripts/add_production_line_operations.py`: exportan desde Odoo 8 la primera línea de cada plantilla de producto y añaden a cada BoM de Odoo 18 una operación con esa línea.
- `scripts/normalize_lot_states.py`: traduce los estados de lote heredados de Odoo 8 (`draft`, `in_rev`, `revised`, vacío) a la selección del módulo `stock_lot_state` de Odoo 18 y bloquea los lotes rechazados.
- `scripts/check_pricelists.py`: revisa (y opcionalmente corrige) las tarifas de venta de los clientes comparando Odoo 8 con Odoo 18.
- `scripts/audit_product_expiry.py`: audita las fechas de caducidad de SIGI y propone `use_expiration_date`, `expiration_time` y `alert_time` para cada plantilla, sin escribir nada.
- `scripts/migrate_lot_sequences.py`: asigna a los productos de Odoo 18 el secuenciador de lote que tienen en Odoo 8 (`product.template.sequence_id` → `lot_sequence_id`), creando en destino las secuencias que falten.
- `scripts/fix_legacy_crons.py`: repara crones y workflows heredados de la migración (nombres de cron desincronizados, crones obsoletos de `queue_job`, filtros de `sale_automatic_workflow` y código de crones con API antigua).
- `scripts/propagate_lot_expiry_dates.py`: lleva a los lotes la caducidad configurada en el producto (caducidad y consumo preferente), tratando aparte las fechas marcador de «no caduca».
- `scripts/fill_receipt_lot_names.py`: rellena el nombre de lote sugerido (`lot_name`) en las líneas de recepciones abiertas importadas de Odoo 8, con la secuencia de lote del producto. Simula por defecto y con `--write` guarda la reversión.
- `scripts/create_bookmarks.py`: crea los marcadores del módulo `bookmark` («Expediciones
  pendientes», con su chip del filtro «Expediciones pendientes», y «Hoja Transportista», con el
  filtro «No enviadas» y agrupación por día y transportista de Operaciones de almacén >
  Expediciones, para `montse.garcia`, `diego.garcia` y `soraya.moreno`), con sus chips de
  búsqueda ya resueltos. También crea filtros `ir.filters`: para esas tres personas «Por defecto»
  del Resumen de inventario (`/odoo/inventory`) y «Entregas» del listado de Entregas
  (`/odoo/deliveries`); y para `sandra.garcia` y `javier.decastro` los filtros «Quants» y
  «Ubicaciones internas» de `stock.quant` (`/odoo/action-2540`) y «Movimientos pendientes» de
  `stock.move.line` (`/odoo/action-2338`). Los marcadores «Quants» y «Movimientos pendientes» se
  retiraron del script el 2026-12-19.
- `scripts/mark_bank_account_required.py`: marca la opción «Cuenta bancaria requerida»
  (`account.payment.method.bank_account_required`) en todos los métodos de pago salientes de la base
  de destino, archivados incluidos. No migra nada del origen: es un ajuste de configuración.
- `scripts/configure_sepa_dd_journals.py`: añade el método de pago entrante SEPA Direct Debit v02
  (`account_banking_sepa_direct_debit.sepa_direct_debit`) a los diarios `CREDITO ABANCA - 02 0104`,
  `CREDITO CAJAMAR - 80 0474`, `BANKINTER - 03 5816` y `SANTANDER - 08 9356`. Simula por defecto,
  es idempotente y avisa de los modos activos que usan el método con otro diario fijo.
- `scripts/reassign_sepa_dd_modes.py`: lleva el modo 52 («Cobro Cli - Giro SEPA Abanca») del diario
  102 al 211, y el modo 97 («Cobro Cli - Giro SEPA Credito Santander») del diario 88 al 37; valida
  IDs y nombres, simula por defecto y es idempotente.
- `scripts/fix_cobro_cli_direction.py`: corrige los modos «Cobro Cli»: pasa a `Manual Payment
  (inbound)` los que siguen en `outbound` con el método manual y ajusta `payment_order_ok` (False
  para los manuales, True para los giros SEPA Direct Debit); archivados incluidos, simula por defecto
  y es idempotente.
- `scripts/fix_popular_to_santander.py`: cambia la entidad de la cuenta de empresa 36594 de Popular a
  Santander (mismo IBAN) y lleva los modos 14 y 9 al diario 37; el modo 14 pasa a Confirming AEF y al
  modo 9 se le borra la nota. Simula por defecto y valida IDs, nombres y estado previo.
- `scripts/add_quality_control_managers.py`: añade a `sandra.garcia` y `javier.decastro` al grupo
  `quality_control_oca.group_quality_control_manager` («Control de calidad / Responsable»), que es
  el que puede validar transferencias internas cuya ubicación de origen sea Control de calidad o una
  hija suya. Simula por defecto, es idempotente y comprueba el alta tras escribir.
- `scripts/configure_stock_report_menus.py`: ajuste de datos de una sola vez de
  `ir.ui.menu.groups_id` para que los usuarios del almacén (`stock.group_stock_user`) vean
  «Almacén > Informes > Inventario» sin ser Responsable; el resto de informes de Almacén queda
  reservado a `stock.group_stock_manager`. Simula por defecto, es idempotente y guarda reversión.
- `scripts/migrate_expedition_sent.py`: copia el contador `sent` de las expediciones del 8
  (`stock.expeditions.sent`) al albarán del 18 (`stock.picking.pharmadus_expedition_sent`),
  emparejando por nombre + compañía. Solo sube el valor, incluye salidas no canceladas (aunque
  estén `assigned`) y es idempotente. Además marca los albaranes `done` con transportista de
  Pharmadus Botanicals (sin filtro de fecha) como enviados. Simula por defecto; `--write` para
  escribir.
- `scripts/migrate_edi_partner_images.py`: copia las imágenes de los
  partners EDI del 8 al 18 (99 imágenes), necesarias para los logos de los
  informes ECI. Simula por defecto; `--write` para escribir.
- `scripts/migrate_edi_reports.py`: migra los campos EDI del 8 al 18
  (`res.partner.edi_desadv/edi_partner/edi_supplier_ref/gln` y
  `sale.order.customer_branch/customer_department/customer_transmitter/top_date`).
  Simula por defecto; `--write` para escribir; idempotente.
- `scripts/remove_legacy_reports.py`: retira los informes cuyo modelo ya no existe en la base de
  destino, personalizaciones de SIGI que la migración arrastra a Odoo 18 y que siguen saliendo en el
  menú Imprimir del modelo actual (caso de la «Etiqueta cajón GTIN14» de `stock.production.lot`).
  Simula por defecto; `--write` para borrarlos y `--revert-out` para guardar la reversión.
- `scripts/remove_legacy_production_actions.py`: retira del menú de acciones de `mrp.production`
  las 8 acciones de servidor heredadas del flujo de producción de Odoo 8 (`Ready`, `Realizada`,
  `Released`, `Final qty set`, `In production`, `Esperando Materias Primas`, `Nuevo` y
  `Recomprobar disponibilidad`). Simula por defecto; con `--write` borra las acciones y guarda su
  contenido completo en la reversión.
- `scripts/uninstall_mrp_product_warning.py`: desinstala el módulo privado redundante
  `mrp_product_warning` y los módulos que dependen de él (en desarrollo,
  `popup_warning2message`). El aviso de producción ya está en
  `product.template.pharmadus_production_warning` de `pharmadus_base`. Simula por defecto; con
  `--write` desinstala, guarda la reversión y es idempotente.
- `scripts/migrate_supplier_delivery_note.py`: en el 8 el módulo `stock_reception` añade
  `stock.picking.supplier_delivery_note` («Albarán de proveedor»), campo que **no existe en el 18**.
  El script lo escribe en `stock.picking.origin` del 18 detrás del documento de origen (por defecto
  `"origin(8) albarán de proveedor"`, el albarán tras el pedido de compra; configurable con
  `--format`), emparejando por nombre + compañía. Solo pisa `origin` si sigue igual que en el 8,
  salvo `--force`; es idempotente y admite `--revert-out`. Simula por defecto; `--write` para
  escribir.
- `scripts/migrate_bom_references.py`: pasa a la referencia (`mrp.bom.code`) de las LdM del
  18 el texto del nombre de la LdM del 8 (`mrp.bom.name`) que no es el nombre del producto
  (`Lista (N)` y la etiqueta final entre corchetes), emparejando por id y avisando si el
  nombre del producto no coincide con el producto asociado.
- `scripts/clean_product_expiry_without_times.py`: desmarca «Fecha de caducidad»
  (`product.template.use_expiration_date`) en las plantillas que tienen a 0 los cuatro tiempos de la
  sección «FECHAS» (`expiration_time`, `use_time`, `removal_time`, `alert_time`). Solo escribe en la
  base de destino, simula por defecto, es idempotente y admite `--revert-out`, `--include-archived`
  y `--limit`.

## Requisitos

- Python 3.8 o superior.
- Acceso por XML-RPC a ambos Odoo.
- `migrate_user_signatures.py` y `migrate_lot_sequences.py` se ejecutan dentro de `odoo shell`, no por XML-RPC.
- El módulo con los campos de destino debe estar instalado en Odoo 18.

## Configuración

1. Copia `config.example.json` a un fichero privado, por ejemplo `config.json`.
2. Rellena credenciales, URL y bases de datos.

Ejemplo:

```json
{
  "source": {
    "url": "https://odoo8.example.com",
    "db": "odoo8_db",
    "username": "admin",
    "password": "secret",
    "verify_ssl": true
  },
  "target": {
    "url": "https://odoo18.example.com",
    "db": "odoo18_db",
    "username": "admin",
    "password": "secret",
    "verify_ssl": true
  }
}
```

Si alguno de los entornos usa un certificado interno o una cadena incompleta, puedes usar `false` temporalmente en `verify_ssl`.

## Batería completa

`run_migracion.sh` es el orquestador de referencia y vive en el repo. Ejecuta los
mismos pasos y en el mismo orden que las baterías de diciembre de 2026. Por defecto
**simula**; con `--write` escribe y guarda las reversiones.

```bash
# Simulación completa contra Comunitea
migracion_pharmadus_8_18/run_migracion.sh \
  --config migracion_pharmadus_8_18/config.json.comunitea

# Escritura completa contra Comunitea
migracion_pharmadus_8_18/run_migracion.sh \
  --config migracion_pharmadus_8_18/config.json.comunitea --write
```

- `--run-dir DIR`: directorio de la ejecución; por defecto crea
  `/home/odoo/revert/migracion_{sim,write}_AAAAMMDD_HHMMSS` (UTC).
- `--only 06,08` (números) o `--only expiry,lot_dates` (nombres): ejecuta solo esos
  pasos. No reordena dependencias: por ejemplo `03` necesita el mapa que genera `02`.
- `--timeout SEGUNDOS`: tiempo máximo por paso (7200 por defecto).
- Deja `status.tsv`, `runner.log`, un log por paso y el marcador `DONE` en
  `<run-dir>/<sim|write>/`; las reversiones van a `<run-dir>/revert/`.
- El paso `06 expiry` pasa siempre `--sugerencias todas`, que además es el valor por
  defecto del script.
- El paso `04b transport_price` ejecuta `set_transport_subline_price_zero.py` justo
  después de `04 specs` y antes de `05 tags`: deja a 0 el precio de venta de las
  plantillas cuya sublínea es «PH - Prest - Transporte».
- Incluye, tras la fase bancaria (`14`), los ajustes de medios de pago aplicados el
  2026-12-17: `14b sepa_dd_journals` (`configure_sepa_dd_journals.py`), `14c sepa_dd_modes`
  (`reassign_sepa_dd_modes.py`), `14d cobro_cli_direction` (`fix_cobro_cli_direction.py`) y
  `14e popular_santander` (`fix_popular_to_santander.py`). Son idempotentes y se ejecutan en
  ese orden. El paso `14f quality_managers` añade a Sandra y Javier al grupo
  `quality_control_oca.group_quality_control_manager` («Control de calidad / Responsable»).
  El paso `14g stock_report_menus` ejecuta `configure_stock_report_menus.py`, que ajusta los
  grupos de los menús de Almacén > Informes. `migrate_user_signatures.py` no entra en la
  batería: requiere `odoo shell`.
- No se detiene al primer paso con error: continúa para dejar el estado completo y
  termina con código 1 si alguno devolvió `rc != 0`.

Los `run_*.sh` de `/home/odoo/revert/migracion_*/` son lanzadores fechados de
ejecuciones pasadas, no el script de referencia.

## Primer script disponible

`scripts/migrate_product_specifications.py` migra estos campos de `product.template`:

- `pharmadus_quantity`
- `pharmadus_elements_per_outer_box`
- `pharmadus_elements_per_display_box`
- `pharmadus_elements_per_full_box`
- `pharmadus_line_id`
- `pharmadus_subline_id`
- `pharmadus_packaging_type_id`
- `pharmadus_base_form_id`
- `pharmadus_garment_id`
- `pharmadus_purchase_line_id`
- `pharmadus_purchase_subline_id`
- `pharmadus_grouping_id`
- `pharmadus_subgrouping`
- `pharmadus_production_warning`

Los many2one se resuelven por `name`, no por `xml_id`.

Para `pharmadus_subline_id` y `pharmadus_purchase_subline_id`, el script también filtra por la línea ya resuelta en Odoo 18 para evitar asignaciones incorrectas cuando existan nombres repetidos.

## Mapeo de campos

Correspondencia principal entre Odoo 8 y Odoo 18:

| Odoo 8 | Odoo 18 | Notas |
|---|---|---|
| `qty` | `pharmadus_quantity` | Se normaliza a entero mínimo 1. |
| `line` | `pharmadus_line_id` | Coincidencia por `name`. |
| `subline` | `pharmadus_subline_id` | Coincidencia por `name` y por la línea ya resuelta en destino. |
| `container_id` | `pharmadus_packaging_type_id` | Coincidencia por `name`. |
| `base_form_id` | `pharmadus_base_form_id` | Coincidencia por `name`. |
| `clothing` | `pharmadus_garment_id` | `dressed` -> `Vestida`, `naked` -> `Desnuda`. |
| `purchase_line` | `pharmadus_purchase_line_id` | Coincidencia por `name`. |
| `purchase_subline` | `pharmadus_purchase_subline_id` | Coincidencia por `name` y por la línea de compra ya resuelta en destino. |
| `grouping` | `pharmadus_grouping_id` | Coincidencia por `name`. |
| `subgrouping` | `pharmadus_subgrouping` | Texto directo. |
| `packing_internal` | `pharmadus_elements_per_outer_box` | Se lleva el valor real; admite 0. |
| `packing` | `pharmadus_elements_per_display_box` | Se lleva el valor real; admite 0. |
| `box_elements` | `pharmadus_elements_per_full_box` | Se normaliza a entero mínimo 1. |
| `production_warning` | `pharmadus_production_warning` | Texto directo. La migración de módulo `18.0.1.5.0` copia o renombra la columna automáticamente al actualizar `pharmadus_base`. |

Notas sobre los numéricos:

- `qty` y `box_elements` se normalizan a entero mínimo 1: si el origen viene vacío, a cero o con un valor no válido, el script escribe `1`.
- `packing_internal` y `packing` se llevan tal cual vengan de Odoo 8, **0 incluido**: el modelo admite 0 en caja contenedora y expositora. Si vienen vacíos o no numéricos se escribe `0`, y los negativos se recortan a `0`.
- La correspondencia de cajas se basa en la estructura de la vista "Specs" de Odoo 8.
- `production_warning` (Odoo 8) se copia tal cual a `pharmadus_production_warning` (Odoo 18), como texto libre; es el aviso que se muestra al fabricar el producto.
- **Sublínea sin línea**: el modelo de Odoo 18 exige que la sublínea pertenezca a la línea, y en Odoo 8 hay 27 plantillas activas con sublínea y sin línea (y casos con la línea sin resolver en destino). En esos casos se limpia la sublínea en destino y se avisa; se cuentan en `warnings_subline_without_line`.
- Los catálogos se resuelven solo con registros de la compañía del producto o sin compañía; si el único candidato es de otra compañía no se asigna.
- Un error de escritura no aborta la pasada: se informa como `ERROR destino ...`, se cuenta en `errors` y se sigue con el siguiente producto.

## Uso

Simulación sin escribir cambios:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_specifications.py \
  --config migracion_pharmadus_8_18/config.json
```

Escritura real:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_specifications.py \
  --config migracion_pharmadus_8_18/config.json \
  --write
```

Limitar volumen para pruebas:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_specifications.py \
  --config migracion_pharmadus_8_18/config.json \
  --limit 20
```

Migrar solo productos concretos del origen:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_specifications.py \
  --config migracion_pharmadus_8_18/config.json \
  --product-ids 10,25,30
```

Cambiar el campo de emparejamiento del producto:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_specifications.py \
  --config migracion_pharmadus_8_18/config.json \
  --match-field name
```

## Notas importantes

- El script busca el producto destino por el campo indicado en `--match-field`. Por defecto usa `default_code`.
- Si no encuentra producto destino, lo informa y lo omite.
- Si encuentra más de un producto destino con el mismo valor de emparejamiento, lo informa y lo omite.
- Si un valor de catálogo no encuentra coincidencia en Odoo 18, lo informa y no toca ese campo en el producto destino.
- El script no crea productos ni valores de catálogo. Solo asigna valores ya existentes en Odoo 18.

## Caducidad y alerta de producto

`scripts/migrate_product_expiry.py` aplica el mismo criterio que la auditoría de fechas (ver
más abajo) sobre `product.template` de Odoo 18:

- **Grupo `activar`** (`use_time > 0` en Odoo 8):
  `expiration_time = use_time`; `alert_time` = el de SIGI si está entre 0 y `use_time`, y si
  no `use_time // 3 + 60`, acotado a `use_time - 1`.
- **Grupo `revisar_solo_alerta`** (`use_time = 0` y `alert_time > 0`, 345 productos): en SIGI
  solo avisaban, pero ese aviso es el margen de caducidad real del producto. Se aplican
  **por defecto** (el script usa `--sugerencias todas`): `expiration_time = alert_time` y
  `alert_time = min(60, max(1, alert_time - 1))`. Para limitar la pasada al grupo histórico
  `activar`, hay que pedirlo expresamente con `--sugerencias activar`.
- El resto de productos se omite: `life_time` y `removal_time` valen 0 en todas las fichas de
  SIGI, y las fechas de sus lotes son autocumplimentadas o el marcador `2999-12-30`.
- Pone `use_time = 0` y `removal_time = 0` en los productos que escribe, para que `use_date`,
  `removal_date` y `expiration_date` del lote caigan en la misma fecha (SIGI manejaba una sola).
- Activa `use_expiration_date` en todo producto escrito.

El emparejamiento se resuelve precargando el destino por `--match-field` (una sola lectura) en
lugar de una búsqueda por producto: la pasada completa tarda 2 segundos en vez de 10 minutos.

Simulación sin escribir cambios:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_expiry.py \
  --config migracion_pharmadus_8_18/config.json
```

Escritura real:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_expiry.py \
  --config migracion_pharmadus_8_18/config.json \
  --write
```

Desde el 2026-12-19 el valor por defecto de `--sugerencias` es `todas`, así que la
escritura normal ya incluye los productos que solo tenían alerta (caso de Mezcla 515 en
Comunitea). Si se quiere limitar al grupo histórico `activar`:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_expiry.py \
  --config migracion_pharmadus_8_18/config.json \
  --sugerencias activar --write
```

Limitar volumen para pruebas:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_product_expiry.py \
  --config migracion_pharmadus_8_18/config.json \
  --limit 20
```

## Auditoría de fechas de caducidad

`scripts/audit_product_expiry.py` no escribe nada: lee SIGI, agrega las fechas de los lotes y
genera un CSV con la propuesta de `use_expiration_date`, `expiration_time` y `alert_time`
para cada plantilla de producto del destino.

### Por qué hace falta deducirlo

En Odoo 8 no existe `use_expiration_date`. `product_expiry` calcula las cuatro fechas del
lote al crearlo a partir de los enteros `life_time`, `use_time`, `removal_time` y
`alert_time` del producto, y las deja vacías cuando el entero vale 0. Además, el módulo
propio `product_preferential_consumption` (`/odoo/buildout/project-addons/`) reescribe el
default de `use_date` para redondearlo a fin de mes (`duration_type = end_month` en todas
las fichas de SIGI) y **lo rellena siempre, aunque `use_time` sea 0**, con lo que los lotes
de productos sin consumo preferente quedan con `use_date` = día de creación. Por eso
`use_date` no sirve como señal; `life_date` sí, porque `life_time` vale 0 en todas las
fichas y solo se rellena a mano (y muchos lotes llevan `2999-12-30` como "no caduca").

### Criterio de la propuesta

| Situación | `sugerencia` | `expiration_time` | `alert_time` |
|---|---|---|---|
| `use_time > 0` | `activar` | `use_time` | `alert_time` de SIGI si es menor que `use_time`; si no, `use_time // 3 + 60` |
| `use_time = 0` y `alert_time > 0` | `revisar_solo_alerta` | `alert_time` (margen confirmado; se aplica por defecto) | `min(60, max(1, alert_time - 1))` |
| `use_time = 0`, `alert_time = 0` y lotes con `life_date` medible | `revisar_por_lotes` | mediana de `life_date - create_date` | `expiration_time // 3 + 60` |
| `use_time = 0`, `alert_time = 0` y `life_date` no medible (2999, igual a la creación) | `revisar_fecha_atipica` | — | — |
| `use_time = 0`, `alert_time = 0` y `life_time` o `removal_time` > 0 | `revisar_otros_tiempos` | `life_time` o `removal_time` | `expiration_time // 3 + 60` |
| sin días ni `life_date` | `no_activar` | — | — |

El CSV incluye, por plantilla, los cuatro enteros de SIGI, `duration_type`, el recuento de
lotes totales y con cada fecha, la `life_date` mínima y máxima, el número de lotes medidos,
la mediana en días, la sugerencia con su motivo y el estado actual de la plantilla en el
destino (`id`, `use_expiration_date`, `expiration_time`, `alert_time`).

```bash
cd /opt/pharmadus/odoo/custom/src/pharmadus
python3 migracion_pharmadus_8_18/scripts/audit_product_expiry.py \
  --config migracion_pharmadus_8_18/config.json \
  --csv /home/odoo/revert/expiry_audit_devel.csv
```

Opciones: `--csv`, `--limit`, `--skip-target` (no lee el destino). Tarda unos 27 segundos
con los 39.804 lotes de SIGI.

### Foto de SIGI (2026-10-21)

3.940 plantillas: `life_time` y `removal_time` a 0 en todas; `use_time > 0` en 1.256;
`alert_time > 0` y `use_time = 0` en 345; el resto (2.339) sin ningún día, y de ellas solo
237 tienen lotes con `life_date`, que resultan ser el marcador `2999-12-30` o la fecha de
creación. De las 500 plantillas con `life_date` tecleada, 211 están en `activar` y 52 en
`revisar_solo_alerta`, con medianas de 666, 727, 1.092, 1.457 y 1.823 días, coherentes con
el `use_time` de la ficha.

Estado del destino en esa fecha: Comunitea no tiene ni una plantilla con
`use_expiration_date`; devel lo tiene marcado en 2.527 de las 3.617 plantillas que
coinciden por `default_code`, incluidas 1.235 sin ninguna fecha (pestaña «Fechas» visible
pero vacía), y le faltan 74 que sí deberían llevarlo. Devel además no tiene 323 de las
3.940 plantillas de SIGI (Comunitea solo 8).

## Firmas de usuario

`scripts/migrate_user_signatures.py` migra las firmas de usuario desde la columna local heredada `res_users.signature_moved1` al campo `pharmadus_signature_image` de Odoo 18.

El script debe ejecutarse dentro de `odoo shell`, usa el `env` local, no usa XML-RPC y solo escribe la firma cuando el campo destino está vacío.

Simulación sin escribir cambios:

```bash
docker compose -f /opt/pharmadus/devel.yaml exec -T odoo \
  odoo shell -d devel --no-http <<'PY'
import sys
sys.path.insert(0, '/opt/odoo/custom/src/pharmadus')
from migracion_pharmadus_8_18.scripts.migrate_user_signatures import main
main(env, [])
PY
```

Escritura real:

```bash
docker compose -f /opt/pharmadus/devel.yaml exec -T odoo \
  odoo shell -d devel --no-http <<'PY'
import sys
sys.path.insert(0, '/opt/odoo/custom/src/pharmadus')
from migracion_pharmadus_8_18.scripts.migrate_user_signatures import main
main(env, ['--write'])
env.cr.commit()
PY
```

`odoo shell` revierte la transacción al salir, así que el ejemplo **debe** terminar con `env.cr.commit()`;
sin esa línea la simulación informa de los cambios pero no se guarda ninguno.

Limitar a usuarios concretos:

```bash
docker compose -f /opt/pharmadus/devel.yaml exec -T odoo \
  odoo shell -d devel --no-http <<'PY'
import sys
sys.path.insert(0, '/opt/odoo/custom/src/pharmadus')
from migracion_pharmadus_8_18.scripts.migrate_user_signatures import main
main(env, ['--user-ids', '10,14,15'])
PY
```

## Albaran valorado en clientes

`scripts/migrate_customer_valued_picking.py` marca `valued_picking = True` en todos los partners cliente del Odoo 18 configurado en `target` (`customer_rank > 0`).

El script usa XML-RPC contra el entorno destino y no necesita leer nada desde Odoo 8, aunque reutiliza el mismo `config.json` del paquete.

Escribe **por lotes** (300 clientes por llamada): con decenas de miles de clientes, una escritura individual tardaría horas. Es idempotente: omite los que ya tienen la casilla.

Simulacion sin escribir cambios:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_customer_valued_picking.py \
  --config migracion_pharmadus_8_18/config.json
```

Escritura real:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_customer_valued_picking.py \
  --config migracion_pharmadus_8_18/config.json \
  --write
```

Limitar volumen para pruebas:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_customer_valued_picking.py \
  --config migracion_pharmadus_8_18/config.json \
  --limit 20
```

Limitar a partners concretos:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_customer_valued_picking.py \
  --config migracion_pharmadus_8_18/config.json \
  --partner-ids 10,14,15
```

## Canales de venta

`scripts/migrate_sale_channels.py` migra los canales de `sale.channel` desde
Odoo 8 y los asigna, cuando existe una coincidencia inequívoca por número, a
pedidos y facturas de Odoo 18. Los **albaranes quedan fuera a propósito**: en SIGI
no existe `stock.picking.sale_channel_id` y en Odoo 18 el campo es calculado
(`store=False`) desde el pedido, así que no hay nada que volcar ni donde
escribirlo.

Los canales se emparejan por nombre y se leen **incluyendo los archivados**
(`active_test: False`): en SIGI hay canales dados de baja (p. ej. `WhatsApp`) que
siguen asignados a pedidos y facturas antiguas, y sin eso esos documentos se
quedaban sin canal. El canal se crea en destino con el mismo estado que en SIGI,
de modo que si allí está archivado aquí también, y nadie lo puede usar.

El script es idempotente: reutiliza canales con el mismo nombre, no sobrescribe
un canal ya asignado en destino y omite coincidencias ambiguas o inexistentes.
Sin `--write` solo muestra las operaciones previstas.

Las dos fases (pedidos, facturas) se saltan con un aviso si en destino el campo
`sale_channel_id` no existe o es **no almacenado** (`store=False`), porque
escribir en él no persiste nada. En `devel` hoy no hay ni siquiera el modelo
`sale.channel`: llegará con el backup de la base de Comunitea; hasta entonces el
script solo informa de que las fases están omitidas.

Se lanza desde la máquina de desarrollo, que es la que llega a los dos servidores
(`odoo18` no alcanza `sigi.pharmadus.com:9170` ni `10.10.1.11:9160`).

Simulación limitada:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_sale_channels.py \
  --config migracion_pharmadus_8_18/config.json \
  --limit 20
```

Escritura real, después de realizar un backup:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_sale_channels.py \
  --config migracion_pharmadus_8_18/config.json \
  --write
```

En bases grandes, `--batch` hace la misma asignación en bloque: lee las claves de
un lado y de otro por páginas y escribe por canal, en bloques de 300. Baja de una
llamada por registro a una por bloque (en `pharmadus.odootea.com` pasó de ~11
registros/s a minutos para 200.000 registros). El filtro de compañías usa las
compañías **del usuario** (`company_ids`), no las que puede leer: con las legibles
se intentaban escribir registros de otras compañías y fallaba cada bloque.
Además, si un bloque falla se **parte a la mitad** hasta aislar los registros
problemáticos, de modo que una sola factura no tumba las 300:

Resultado en Comunitea (2026-10-28): 33 canales (32 activos y WhatsApp archivado),
**107.747 pedidos** asignados (0 sin canal) y **97.483 facturas**. Quedaron 49
facturas canceladas sin asignar porque su diario pertenece a otra compañía y el
usuario no puede leerlo (inconsistencia de datos de origen).

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_sale_channels.py \
  --config migracion_pharmadus_8_18/config.json --batch --write
```

Se pueden limitar canales o documentos concretos con `--channel-ids`,
`--order-ids` y `--invoice-ids`, o quedarse solo con una fase con
`--only orders|invoices`. Los pedidos se emparejan por `name`; las facturas
usan `number` en Odoo 8 y `name` en Odoo 18. Los registros que no cumplan una
coincidencia única se informan y no se modifican.

## Tarifas de venta

`scripts/check_pricelists.py` revisa las tarifas de venta de los clientes entre
Odoo 8 y Odoo 18 (no migra el catálogo: compara lo que hay a cada lado y, si se
le pide, corrige las asignaciones).

- **Catálogo**: tarifas por nombre a cada lado (las que sólo están en uno) y
  número de reglas (`product.pricelist.item`) por tarifa.
- **Clientes**: por compañía, la tarifa de `ir_property` en Odoo 8 contra el
  campo company-dependent `specific_property_product_pricelist` de 18, que es el
  valor explícito (`property_product_pricelist` es computado y devuelve el
  efectivo, con la tarifa por defecto de la compañía como respaldo).
- **Estados**: `ok`, `ok_por_defecto` (la tarifa de SIGI es la de por defecto y
  Odoo 18 no guarda valor explícito), `falta`, `distinta`,
  `tarifa_inexistente_en_destino`, `cliente_no_existe_en_destino` y
  `sobra_en_destino` (tarifa puesta en 18 que no viene de SIGI).
- Descarta las propiedades de clientes borrados: `ir_property.res_id` es una
  referencia sin clave ajena y en SIGI 57.711 de las 98.644 apuntan a clientes que
  ya no existen.
- Sólo revisa las compañías asignadas al usuario de `--config`.

Informe (sin escribir) y CSV de diferencias:

```bash
python3 migracion_pharmadus_8_18/scripts/check_pricelists.py \
  --config migracion_pharmadus_8_18/config.json \
  --csv /tmp/pricelists_diff.csv
```

Con `--write` rellena las que falten; con `--overwrite` corrige también las
distintas:

```bash
python3 migracion_pharmadus_8_18/scripts/check_pricelists.py \
  --config migracion_pharmadus_8_18/config.json --write --overwrite
```

La tarifa de **respaldo** (la que se aplica al cliente sin tarifa propia) también
se revisa. En Odoo 8 es la propiedad por defecto (`ir_property` con `res_id`
NULL, una por compañía); en Odoo 18 es la primera tarifa activa de la compañía
por `sequence, id, name` sin grupos de país. `--write-defaults` baja la secuencia
de la tarifa de SIGI para que sea esa primera:

```bash
python3 migracion_pharmadus_8_18/scripts/check_pricelists.py \
  --config migracion_pharmadus_8_18/config.json --write-defaults
```

Las tarifas de **compra** se informan pero no se pueden aplicar: Odoo 18 no tiene
el campo `property_product_pricelist_purchase` (ni un respaldo equivalente), así
que las tarifas de proveedor de SIGI no se usan en el 18.

Resultado en el entorno de desarrollo: 33.060 pares cliente-compañía revisados,
32.961 correctos, 24 sin tarifa, 18 distintas, 57 con tarifa inexistente en 18,
875 puestas sólo en 18 y 2.109 clientes que no existen en desarrollo.

## Líneas de producción

`scripts/create_production_lines.py` replica las **líneas de producción** de Odoo 8.
En SIGI no eran centros de trabajo: eran registros de `mrp.routing` (17 rutas con
código `LIN01`, `FUS01`, `EMS01`…). Odoo 18 ya no tiene ese modelo, así que se crean
como centros de trabajo (`mrp.workcenter`) con el mismo código y nombre, más la
etiqueta de centro de trabajo `Línea de producción` para poder separarlas con un
filtro de las etapas de proceso (Acopio, Acondicionamiento, Fabricación…).

Características:

- El listado de líneas está en el propio script, con el id y las OF históricas de cada
  ruta en Odoo 8 como comentario.
- Es idempotente: empareja por `code`, no duplica y no sobrescribe el nombre de un
  centro existente (también detecta centros archivados).
- Crea los centros con capacidad 1, eficiencia 100 % y coste horario 0, equivalentes a
  los valores que tenían las rutas en Odoo 8.
- Sin `--write` solo informa de lo que haría.

Simulación (contra el destino del `config.json`):

```bash
python3 migracion_pharmadus_8_18/scripts/create_production_lines.py \
  --config migracion_pharmadus_8_18/config.json
```

Escritura real, después de realizar un backup:

```bash
python3 migracion_pharmadus_8_18/scripts/create_production_lines.py \
  --config migracion_pharmadus_8_18/config.json \
  --write
```

Opciones útiles:

- `--codes LIN01,FUS01`: procesa solo esas líneas (comprueba el código antes de escribir).
- `--tag-name "Otra etiqueta"`: cambia el nombre de la etiqueta agrupadora.
- `--no-tag`: crea los centros sin etiqueta.
- `--target-url http://127.0.0.1:18069`: sobrescribe la URL de destino, útil para probar
  contra el proxy local de desarrollo cuando `odoo.pharmadus.com` no es alcanzable.
- `--timeout 60`: timeout de las llamadas XML-RPC.

## Añadir la línea de producción a las BoMs

La línea de producción de Odoo 8 (`mrp.routing`) se representa en Odoo 18 como **una
operación de la BoM** cuyo centro de trabajo es el de esa línea: el nombre de la operación es
el nombre de la línea (por ejemplo `Linea 01`) y el centro de trabajo lleva su código
(`LIN01`). Odoo 18 no tiene ningún campo de línea en la BoM, así que este es el sitio donde
vive.

El flujo va en dos fases porque no suele haber conectividad simultánea a SIGI y al Odoo 18.

Fase 1, donde Odoo 8 sea alcanzable: exporta `producto -> primera línea` a un JSON. La
"primera línea" se elige ordenando los **códigos de línea alfabéticamente** (`--order code`,
que es el valor por defecto); con `--order id` se usa el id de `mrp.routing`.

```bash
python3 migracion_pharmadus_8_18/scripts/export_source_lines_map.py \
  --config migracion_pharmadus_8_18/config.json \
  --out sigi_lines_map.json --write
```

Fase 2, donde Odoo 18 sea alcanzable: añade a cada BoM la operación de la línea de su
producto (secuencia 10, duración manual 0 minutos).

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/add_production_line_operations.py \
  --config migracion_pharmadus_8_18/config.json --map sigi_lines_map.json

# escritura, guardando fichero de reversión
python3 migracion_pharmadus_8_18/scripts/add_production_line_operations.py \
  --config migracion_pharmadus_8_18/config.json --map sigi_lines_map.json \
  --write --revert-out /tmp/add_line_operations_revert.json
```

Notas:

- Es **idempotente**: si la BoM ya tiene una operación con ese nombre y ese centro de trabajo,
  no crea otra.
- Por defecto **elimina** las operaciones que ya tuviera la BoM (`--keep-existing` para no
  hacerlo). Borrar una operación **no** elimina órdenes de trabajo: `mrp.workorder.operation_id`
  no tiene `ondelete='cascade'`.
- `--limit N` procesa solo las primeras N BoMs (pruebas) y `--target-url` permite apuntar al
  proxy local de desarrollo cuando el destino del `config.json` no sea alcanzable.
- Con `--write` se guarda un fichero de reversión con las operaciones creadas y las eliminadas.
- Resultado en el entorno de desarrollo: 1.462 BoMs activas, 1.368 con línea en origen,
  **1.368 operaciones creadas** (una por BoM), 6 BoMs con operaciones sustituidas y 94 BoMs sin
  línea en origen que conservan sus operaciones de etapa.
- El criterio de orden importa: con los códigos alfabéticos, respecto al orden por id cambian
  de línea 149 plantillas de producto (159 BoMs en el entorno de desarrollo). Las líneas bajan
  mucho en `REP01` (Reprocesado, que ordena casi al final) y suben en `LIN05` y `EMS01`.
- Nota de rendimiento: borrar operaciones por el ORM es muy lento en esta base porque el modelo
  hereda `mail.thread` y arrastra `mail_message` (millones de filas). Para borrados masivos
  conviene hacerlo en SQL teniendo en cuenta las claves ajenas que apuntan a
  `mrp.routing.workcenter` (`mrp_workorder`, `stock_move`, `mrp_bom_line`, `mrp_bom_byproduct`
  y las dos tablas de relación).

## Estados de lote

`scripts/normalize_lot_states.py` normaliza el campo `state` de `stock.lot`. Los lotes llegaron al
entorno de Odoo 18 dentro del volcado de la base de datos de Odoo 8, así que conservan el vocabulario
de origen (`draft`, `in_rev`, `revised`, `approved`, `rejected`) mientras que el módulo
`stock_lot_state` sólo define `pending`, `approved` y `rejected`. Los valores heredados no aparecen
en los filtros del módulo, dejan el statusbar vacío y no aplican el bloqueo de solo lectura.

Mapeo por defecto, conservador (ningún lote pasa a aprobado sin decisión humana):

| Odoo 8 | Odoo 18 |
| --- | --- |
| `draft` (New) | `pending` |
| `in_rev` (Revision Q) | `pending` |
| `revised` (Revised) | `pending` |
| vacío / NULL | `pending` |
| `rejected` | `rejected` + `locked = True` |

`approved` y `pending` se dejan como están. El mapeo se puede cambiar con `--map ORIGEN=DESTINO`
(repetible, `-` representa el estado vacío), por ejemplo `--map revised=approved`.

Simulación:

```bash
python3 migracion_pharmadus_8_18/scripts/normalize_lot_states.py \
  --config migracion_pharmadus_8_18/config.json
```

Escritura real, con ficheros de reversión:

```bash
python3 migracion_pharmadus_8_18/scripts/normalize_lot_states.py \
  --config migracion_pharmadus_8_18/config.json \
  --write --revert-out /tmp/lot_states_revert.json
```

Notas:

- Es **idempotente**: sólo busca los valores heredados que aparecen en el mapeo, así que una segunda
  pasada no encuentra nada que hacer.
- Los lotes con **cantidades reservadas** no se bloquean, porque el constreñimiento de
  `stock_lock_lot` lo prohíbe. Se informan como `CONFLICTO` y su `state` sí se normaliza.
- La escritura usa `tracking_disable` (y `bypass_lock_permission_check` al bloquear) para no generar
  `mail.message` ni exigir el grupo de bloqueo. `--with-tracking` conserva el seguimiento.
- **Multi-compañía**: el script usa `allowed_company_ids` con todas las compañías del usuario de
  `target` y avisa de las que no tiene. En el entorno de desarrollo el usuario del `config.json`
  sólo tiene la compañía 1 y hay lotes en las compañías 6, 8 y 10, así que hay que añadírselas a
  `res.users.company_ids` (o usar un usuario multi-compañía) para una pasada completa.
- **Reversión**: se generan dos ficheros, `<nombre>.json` (detalle por lote) y `<nombre>.sql` (el que
  se ejecuta). Tiene que ser SQL porque el ORM de Odoo 18 rechaza escribir valores fuera de la
  selección del módulo (`ValueError: Wrong value for stock.lot.state: 'draft'`). El `.sql` se aplica
  con `docker compose -f devel.yaml exec -T db psql -U odoo -d devel < lot_states_revert.sql`.
- Estado del entorno de desarrollo (2026-10-19): 46.767 lotes, de los que 11.669 están en `draft`,
  20 en `revised`, 3 en `in_rev` y 11 sin estado —**11.703 a normalizar**— y los 83 rechazados
  siguen sin `locked`. Los 5.381 lotes creados en Odoo 8 después del volcado (2025-10-28) no están
  en desarrollo.
- Tras la pasada completa del 2026-10-28 sobre la base restaurada de Comunitea (52.148 lotes, cuatro
  compañías): 12.276 lotes pasados a `pending` y los 83 rechazados bloqueados, con **0 estados
  heredados**. Los ficheros de reversión fueron `lot_states_c{1,6,8,10}.json`/`.sql`.

## Secuenciadores de lote

`scripts/migrate_lot_sequences.py` replica en Odoo 18 el secuenciador de lote que cada producto tiene
asignado en SIGI: `product.template.sequence_id` (módulo `product_lot_sequence` de Pexego, el lote se
numera con `stock.production.lot.make_sscc`) → `product.template.lot_sequence_id` del módulo OCA
`product_lot_sequence` de Odoo 18 (con `product_lot_sequence.policy = product`).

Empareja el producto por `default_code` (sin mayúsculas ni espacios sobrantes) y la secuencia por
nombre normalizado y, si no es inequívoco, por prefijo; si no existe, la crea con
`code = stock.lot.serial`. Copia prefijo, sufijo, relleno, incremento e implementación, y **no toca**
el siguiente número salvo con `--numbers source`.

SIGI no es alcanzable desde `odoo18` (`sigi.pharmadus.com:9170` no responde y `10.10.1.11:9160` no
tiene ruta), así que el origen se vuelca a CSV en la máquina de SIGI y se aplica desde aquí:

```bash
# en la máquina de SIGI
psql -h 127.0.0.1 -p 5534 -U administrador -d odoo_pharmadus -c "\copy (
  select t.id as tmpl_id, t.default_code, t.name as tmpl_name, t.active as tmpl_active,
         s.id as seq_id, s.name as seq_name, s.code as seq_code, s.prefix, s.suffix,
         s.padding, s.number_increment, s.number_next, s.implementation,
         s.active as seq_active, s.company_id
    from product_template t join ir_sequence s on s.id = t.sequence_id
   order by t.id) TO '/tmp/sigi_lot_sequences.csv' WITH (FORMAT csv, HEADER)"

# en odoo18: primero simulación y luego, si cuadra, con --write
docker compose -f /opt/pharmadus/devel.yaml exec -T odoo odoo shell -d devel --no-http <<'PY'
import sys
sys.path.insert(0, '/opt/odoo/custom/src/pharmadus')
from migracion_pharmadus_8_18.scripts.migrate_lot_sequences import main
main(env, ['--source-csv', '/tmp/sigi.csv'])
PY
```

Notas:

- **Mejor con `odoo shell` que por XML-RPC**: la regla multi-compañía de `product.template` solo deja
  ver las plantillas de las compañías del usuario, y el usuario de `config.json` tiene solo la
  compañía 1 (5.076 de las 7.825 referencias). Con `env` (sudo) se ven las 10.117 plantillas.
- `odoo shell` **revierte la transacción al salir**: con `--write` el script hace `commit` al final.
- El CSV se copia al contenedor, que no monta `/tmp` del host:
  `docker compose -f devel.yaml cp /tmp/sigi_lot_sequences.csv odoo:/tmp/sigi.csv`.
- Las secuencias de SIGI se emparejan normalizando el nombre (allí hay dobles espacios, p. ej.
  `LET  (LOTE ETIQUETAS)`) y, si el nombre está repetido en destino, se desempata por prefijo.
- Estado del entorno de desarrollo (2026-10-21): 10.055 productos con secuencia en SIGI (445
  secuencias distintas, 10.053 referencias), de los que 7.825 existen en Odoo 18 → 6.227 ya tenían la
  secuencia correcta y 1.598 se han asignado. Quedan **2.228 productos de SIGI que todavía no existen
  en Odoo 18** (compañías 3 y 16 y altas posteriores) y que el script informa como
  `no existen en destino`. Después de la pasada hay 7.825 plantillas con secuencia y 454 secuencias
  `stock.lot.serial`. Es idempotente: la segunda pasada no encuentra nada que hacer.

## Crones y workflows heredados

`scripts/fix_legacy_crons.py` repara los restos de una migración en la capa de automatizaciones.
Es idempotente y sin `--write` solo informa.

Qué corrige:

- **Nombres de cron**: `ir.cron.cron_name` es un campo calculado y almacenado a partir del nombre de
  su acción, y la migración lo deja congelado. En el entorno de desarrollo había 76 crones llamados
  «Base: Auto-vacuum internal data»; se recalcula desde la acción.
- **Crones obsoletos de `queue_job`**: los que llaman a `requeue_stuck_jobs`, método que no existe en
  18.0 (allí el módulo solo define el cron diario `model.autovacuum()`). Se eliminan junto con su
  acción huérfana.
- **Filtros de los workflows de venta**: `sale.workflow.process` con `order_filter_id`,
  `create_invoice_filter_id`, `validate_invoice_filter_id`, `sale_done_filter_id` o
  `payment_filter_id` vacíos. Sin ellos el cron «Automatic Workflow Job» falla cada minuto con
  `ValueError: Expected singleton: ir.filters()`. Se rellenan con los `ir.filters` que crea el
  módulo, sin sobrescribir los ya asignados.
- **Crones con API antigua** (`model.run([<id>],)`): firma que en 18.0 lanza `TypeError:
  IrActionsServer.run() takes 1 positional argument but 2 were given`. Dos opciones, excluyentes:
  - `--repair-legacy-api-crons`: los reescribe como `env['ir.actions.server'].browse(<id>).run()`.
  - `--deactivate-legacy-api-crons`: los deja inactivos (`active = False`) sin tocar el código.
    Es lo recomendable en un entorno neutralizado.
  **Ojo**: en el volcado de Comunitea hay 38 activos de estos y muchos son automatizaciones que
  salen al exterior (marketplaces, PrestaShop); repararlos las reactiva, desactivarlos no.
- **Automatizaciones con código heredado**: las que cuelgan de una acción (o de una acción hija) que
  usa `object` o `cr.`, globals de Odoo 8 que ya no existen y que abortan la escritura que las
  dispara (p. ej. al marcar `is_outdated_bom` en una orden de fabricación).
  `--deactivate-legacy-automations` las desactiva; sin ese modificador solo se listan.
- **Automatización conocida de duración del lote final**: `--repair-known-automations` reescribe la
  acción hija de «Correción tipo duración del lote final de producción» (`mrp.production`) al ORM de
  Odoo 18 (`records`, `write`) y le añade la condición de que la MO esté abierta (`state` distinto de
  `done` y `cancel`): copia `product_id.duration_type` al `lot_producing_id` solo en ese caso. Las
  MOs cerradas conservan el `duration_type` histórico de su lote. Se ejecuta antes de
  `--deactivate-legacy-automations`; `run_migracion.sh` ya lo pasa en el paso 00. Sin el flag solo
  lista la que aún tenga el código Odoo 8; si ya está reparada no hace nada.
- **«Aprobado automático de lotes» NO se repara**: es una automatización obsoleta de Odoo 8 (sus
  campos `compliant_qualification` y `analysis_passed` ya no existen). En Odoo 18 el aprobado
  automático es el flag de ruta `pharmadus_auto_approve_lot` de `pharmadus_base`
  (`stock.lot._pharmadus_auto_approve_if_configured`, que además registra `approved_by` y
  `approved_date`). `--deactivate-legacy-automations` la desactiva aunque alguien le hubiera puesto
  ya un código compatible.

Simulación (no escribe):

```bash
python3 migracion_pharmadus_8_18/scripts/fix_legacy_crons.py \
  --config migracion_pharmadus_8_18/config.json
```

Escritura, borrando además crones concretos y guardando la reversión:

```bash
python3 migracion_pharmadus_8_18/scripts/fix_legacy_crons.py \
  --config migracion_pharmadus_8_18/config.json \
  --delete-crons 83 --write --revert-out /home/odoo/revert/crons_revert.json
```

- `--delete-crons 83,84`: elimina esos `ir.cron` y, si la acción queda huérfana, también la acción.
- `--repair-legacy-api-crons`: reescribe el código de API antigua (opt-in por el motivo de arriba).
- `--deactivate-legacy-api-crons`: deja inactivos los crones con API antigua, sin tocar el código:

```bash
python3 migracion_pharmadus_8_18/scripts/fix_legacy_crons.py \
  --config migracion_pharmadus_8_18/config.json \
--deactivate-legacy-api-crons --write
```

- `--repair-known-automations`: repara la automatización conocida de duración del lote final antes de
  desactivar las heredadas; se combina con `--deactivate-legacy-automations` como hace
  `run_migracion.sh`. Si no se indica, solo se lista. El antiguo «Aprobado automático de lotes» no
  se repara: queda para desactivar como obsoleto.

- La reversión JSON guarda los valores anteriores y, para los crones eliminados, su nombre y el
  código de la acción; para los desactivados, el estado `active` previo, para poder reactivarlos
  a mano; y en `automation_code_repairs`, el `before_code`/`after_code` de las automatizaciones
  conocidas reparadas.

Resultado en el entorno de desarrollo (2026-10-28): 2 crones eliminados (161 «Jobs Garbage Collector»
de un `queue_job` antiguo y 83 «Desmarcar presupuesto tras 35 minutos»), 8 filtros rellenados en los
workflows `Automatic` y `Manual`, 67 nombres de cron corregidos y el cron 85 funcionando. Quedan 7
crones con el nombre «Base: Auto-vacuum internal data»: son los autovacuum legítimos de Odoo, cuyo
nombre de acción es realmente ese. Los 38 crones con API antigua quedan solo informados.

## Fechas de caducidad de los lotes

`scripts/propagate_lot_expiry_dates.py` lleva a los lotes la caducidad que se acaba de configurar en
el producto. Hace falta porque Odoo **no recalcula** las fechas de los lotes existentes: los campos
son `store=True` y el cálculo solo rellena huecos.

Para cada lote de un producto con `use_expiration_date` y `expiration_time > 0`:

- Si no tiene `expiration_date`, toma **la mayor** de sus fechas de consumo preferente y de alerta.
  En SIGI había una sola fecha, y el módulo `product_preferential_consumption` rellenaba `use_date`
  aunque el producto no tuviera consumo preferente, así que cuando la alerta es posterior es la
  alerta la que vale.
- Rellena `use_date` con la caducidad (los productos migrados tienen `use_time = 0`), pero no pisa un
  consumo ya informado cuando la caducidad ya existía.
- `--set-removal` rellena también `removal_date`.
- `--recompute-alert-date` recoloca la alerta a `expiration_date - alert_time` días. Por defecto se
  conserva la de SIGI, con lo que en los lotes deducidos la alerta queda en la misma fecha que la
  caducidad.
- Los lotes con fechas marcador (`>= --marker-from`, por defecto 2100-01-01, la convención de SIGI
  para «no caduca») se informan y se omiten, salvo `--include-markers`.

Simulación:

```bash
python3 migracion_pharmadus_8_18/scripts/propagate_lot_expiry_dates.py \
  --config migracion_pharmadus_8_18/config.json
```

Escritura, con reversión aplicable:

```bash
python3 migracion_pharmadus_8_18/scripts/propagate_lot_expiry_dates.py \
  --config migracion_pharmadus_8_18/config.json \
  --write --revert-out /home/odoo/revert/lot_expiry_dates.json
```

La reversión se aplica con `--restore-from`:

```bash
python3 migracion_pharmadus_8_18/scripts/propagate_lot_expiry_dates.py \
  --config migracion_pharmadus_8_18/config.json \
  --restore-from /home/odoo/revert/lot_expiry_dates.json --write
```

Resultado en el entorno de desarrollo (2026-10-28), tras migrar la caducidad de 1.602 productos:
22.466 lotes revisados, 20.621 actualizados, 1.746 ya correctos, 97 sin ninguna fecha y 2 con fecha
marcador omitidos.

## Envases y pallets del lote

En SIGI, cada recepción deja en el lote el tipo de envase, cuántos envases y cuántos pallets trajo:
`container_type` (many2one a `stock.container.type`), `container_number` y `pallets`. En Odoo 18 ese
dato vive en `stock.lot.pharmadus_packaging_type_id`, `pharmadus_package_count` y
`pharmadus_pallet_count`, que es lo que pinta la pestaña «Recepción» de la ficha del lote.

`scripts/migrate_lot_packaging.py` lo lleva de un sitio a otro. El volcado conservó los valores
antiguos en tres columnas de `stock_lot` (`container_type`, `container_number` y `pallets`) que en
Odoo 18 ya **no** son campos del modelo, así que no se pueden leer por ORM ni por XML-RPC: el script
va a SIGI y escribe en destino, que es lo único que funciona también contra Comunitea.

Emparejamiento:

- **Lote destino**: por `product_id` + `name`, que es la clave única de SIGI. No se usan los ids de
  lote porque el volcado no los conservó de forma fiable en la cola (los últimos lotes de SIGI no
  coinciden); los ids de producto sí.
- **Tipo de envase**: por nombre normalizado (minúsculas, sin acentos, singular y sin lo que va
  detrás de la barra), con alias para `UND` → `Unidad/es suelta/s`.

Correspondencia observada:

| SIGI | Odoo 18 | Lotes en SIGI |
| --- | --- | ---: |
| Cajas | Caja/s | 5.616 |
| Sacos | Saco/s | 2.131 |
| Rollos | Rollos/s | 1.366 |
| Bobinas | Bobina/s | 1.354 |
| BigBag | BigBag/s | 777 |
| Bolsas | Bolsa/s | 464 |
| Palet y Palets | Palet/s | 569 |
| UND | Unidad/es suelta/s | 388 |
| Botella | Botella/s | 85 |
| Conos | Cono/s | 29 |
| Bote | Bote/s | 20 |
| Estuche | Estuche/s | 10 |
| Expositor | Expositor/es | 1 |

`Kraft/s` y `Tarro/s` existen en Odoo 18 y no en SIGI: se quedan como están.

`Conos` (hilo de algodón, 29 lotes entre 2016 y 2026, con consumo a diario) faltaba en el catálogo
del módulo: el CSV `data/pharmadus.product.packaging.type.csv` traía 14 tipos y no estaba. Se ha
añadido `pharmadus_packaging_cono_s` («Cono/s») y el módulo pasa a 18.0.1.0.1. En destino sale en
la siguiente actualización de `pharmadus_base`, sin hacer nada a mano.

`--create-types` queda como red de seguridad para el futuro: crea en destino el tipo que falte, pero
hace falta el permiso «Extra Rights/Product Creation», que el usuario de migración no tiene.

Cotejo previo (2026-10-29): de los 12.810 lotes de SIGI con tipo de envase, el 98,9 % de los pares
(producto, lote) caen en el lote que ya traía esos mismos valores en las columnas heredadas.

Duplicados: 512 pares (producto, lote) aparecen varias veces en Odoo 18 y no siempre son copias
exactas (el mismo lote con distinto número de envases). Por defecto se escribe solo en el candidato
que conserva el id de SIGI, que acierta en 500 de los 512; los 12 restantes se listan en un CSV.
`--on-duplicate all` escribe en todos y `--on-duplicate skip` en ninguno.

Solo rellena huecos: no pisa un valor ya informado salvo `--overwrite`. Es idempotente.

Simulación y escritura, contra desarrollo:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_lot_packaging.py \
  --config migracion_pharmadus_8_18/config.json

python3 migracion_pharmadus_8_18/scripts/migrate_lot_packaging.py \
  --config migracion_pharmadus_8_18/config.json \
  --write --revert-out /home/odoo/revert/lot_packaging.json
```

Contra producción, cambiando solo la configuración:

```bash
python3 migracion_pharmadus_8_18/scripts/migrate_lot_packaging.py \
  --config migracion_pharmadus_8_18/config.json.comunitea \
  --write --revert-out /home/odoo/revert/lot_packaging_prod.json
```

La reversión se aplica con `--restore-from` (probada: deja los lotes como estaban y una pasada
posterior los vuelve a rellenar).

Resultado en desarrollo (2026-10-29), sobre 12.810 lotes con tipo de envase en SIGI:

- 12.780 escritos: 12.251 directos, 500 resueltos por id entre duplicados y 29 de `Conos` tras
  añadir el tipo al catálogo del módulo.
- 12 duplicados sin resolver (CSV) y 18 lotes creados en SIGI después del volcado, que todavía no
  están en Odoo 18.
- Cotejo posterior de 200 lotes al azar contra SIGI: 200 con el mismo tipo, envases y pallets.

Aviso: los albaranes impresos leen estos datos de `stock.move.line`, no del lote. Esta migración no
toca las líneas de movimiento, así que los albaranes históricos se siguen imprimiendo sin envases;
solo los nuevos, creados con el asistente de lotes, los llevan.

## Marcadores de usuario

`scripts/create_bookmarks.py` **crea** los marcadores del módulo `bookmark` que usa almacén y los
filtros `ir.filters` definidos en el script. No los migra de otra base: están definidos en el propio
script, con sus chips de búsqueda, y se crean tal cual en la base indicada (por defecto producción),
así que no depende de que devel los tenga ni de que sus ids coincidan.

Los marcadores «Quants» y «Movimientos pendientes» de `sandra.garcia` y `javier.decastro` se
retiraron del script el 2026-12-19: ahora esos dos menús usan filtros guardados (`ir.filters`),
descritos más abajo.

| Marcador | Modelo | Acción | Chips | Usuarios |
| --- | --- | --- | --- | --- |
| Expediciones pendientes | `stock.picking` | `stock.action_picking_tree_outgoing` (menú `stock.menu_stock_root`, Operaciones de almacén > Entregas) | chip «favorito» que aplica el filtro `ir.filters` «Expediciones pendientes» (no es el filtro por defecto de Entregas) | `montse.garcia`, `diego.garcia`, `soraya.moreno` |
| Hoja Transportista | `stock.picking` | `pharmadus_stock_shipping.action_pharmadus_expeditions` (menú `pharmadus_stock_shipping.menu_pharmadus_expeditions`, Operaciones de almacén > Expediciones) | filtro «No enviadas» + agrupado por «Día» (`date_done:day`) y «Transportista» (`carrier_id`) | `montse.garcia`, `diego.garcia`, `soraya.moreno` |

Además de los marcadores, el script crea para `montse.garcia`, `diego.garcia` y `soraya.moreno`
el filtro por defecto `ir.filters` «Por defecto» de `stock.picking.type` / acción
`stock.stock_picking_type_action` (`/odoo/inventory`). La definición es la del filtro que tenía
`montse.garcia` en producción sin la tarjeta «Recepciones»: deja visibles solo las tarjetas
«Consumo para uso interno», «Devoluciones de Material» y «Descuadres de Inventario». Es un filtro
privado de cada usuario (`user_id`), así que se crea uno por persona.

También crea para las mismas tres personas el filtro por defecto `ir.filters` «Entregas» de
`stock.picking` / acción `stock.action_picking_tree_outgoing` (`/odoo/deliveries`), con el dominio
que deja las salidas confirmadas, en espera o asignadas. Es la copia del filtro que tenía
`montse.garcia` en producción. Al ser el mismo usuario, modelo y acción que el filtro del marcador
«Expediciones pendientes», este último deja de ser el filtro por defecto (sigue disponible como
chip «favorito» del marcador).

Detalles que resuelve el script:

- **Ubicaciones por nombre**: los dominios llevan ubicaciones (`CY01/Control de calidad`,
  `CY01/Devoluciones de Material`, `CY01/Rechazado Calidad`) que se buscan por `complete_name` en
  destino, porque sus ids no coinciden entre bases (en producción la de rechazado es 263 y en
  desarrollo 260).
- **Acción, menú y vista de búsqueda** por xmlid, declarados en cada marcador: `stock.picking`
  tiene dos acciones distintas (Entregas y Expediciones) y cada una usa su propia vista de búsqueda.
- **Chips con el usuario destinatario**: `search.history` tiene su propia lista de usuarios y una
  regla de registro que solo los enseña a ellos; sin eso el marcador se abre sin filtros.
- **Filtros y chips «favorito»**: `ir.filters` es privado de cada usuario (`user_id`) y el chip de
  tipo `favorite` de `search.history` apunta a ese registro por `favorite_id`, así que cada usuario
  necesita **su** filtro y **su** chip. El filtro del marcador «Expediciones pendientes» se crea con
  `is_default = False` (el chip lo sigue aplicando al abrir el marcador); el filtro por defecto de
  esa acción es «Entregas», que se crea aparte y apaga cualquier otro predeterminado del mismo
  usuario, modelo y acción, como hace la interfaz al marcar «filtro por defecto».
- **`use_in_bookmark` no se fuerza**: no decide si el chip se aplica al abrir el marcador (eso lo
  hace `suggest_ids`); el módulo lo usa para saber si el chip es exclusivo de un marcador y puede
  borrarse con él. Los chips compartidos por dos marcadores (los de Montse) quedan en `False`.
- **Idempotente**: si el usuario ya tiene el marcador (mismo nombre y acción) lo salta y solo enlaza
  chips que le falten; si el filtro por defecto ya existe y coincide (dominio, contexto, orden y
  `is_default`) no lo toca.

Desde el 2026-12-19 `create_bookmarks.py` crea también, para `sandra.garcia` y `javier.decastro`,
dos filtros privados de `stock.quant` sobre la acción `stock.dashboard_open_quants`
(`/odoo/action-2540`, «Update Quantity»). Ambos agrupan por `location_id` (`context`
`{'group_by': ['location_id']}`, `sort = []`):

- **Quants** (`is_default = True`): las quants de las ubicaciones Control de calidad, Devoluciones
  de Material y Rechazado Calidad, con el dominio
  `["|", ("location_id.location_id", "=", <Control de calidad>), ("location_id", "in", [<Devoluciones de Material>, <Rechazado Calidad>])]`.
  Los ids de las ubicaciones se resuelven por `complete_name` (en producción 95, 66 y 166).
- **Ubicaciones internas** (`is_default = False`): todas las quants de ubicaciones internas,
  `[("location_id.usage", "=", "internal")]`.

Ambos son `ir.filters` privados de cada persona: Sandra ya los tiene creados y el script los
reconoce sin tocarlos; para Javier se crean en la primera ejecución.

También el 2026-12-19 Sandra creó el filtro guardado **«Movimientos pendientes»** de
`stock.move.line` sobre la acción `stock.stock_move_line_action` (`/odoo/action-2338`,
«Moves History»); el script lo crea para los mismos dos usuarios con `is_default = True`,
`context = {'group_by': ['location_id']}` y `sort = ["id desc"]`. Su dominio es el mismo filtro
de las tres ubicaciones sobre `picking_location_id`, más «no terminados»:
`["&", "|", ("picking_location_id.location_id", "=", <Control de calidad>), ("picking_location_id", "in", [<Devoluciones de Material>, <Rechazado Calidad>]), ("state", "not in", ["done", "draft", "cancel"])]`.
Los ids se resuelven por `complete_name`, igual que en «Quants».

```bash
python3 migracion_pharmadus_8_18/scripts/create_bookmarks.py            # simulación
python3 migracion_pharmadus_8_18/scripts/create_bookmarks.py --write    # creación
python3 migracion_pharmadus_8_18/scripts/create_bookmarks.py \
  --user diego.garcia@pharmadus.com --write                            # solo una persona
```

`--user` (repetible) limita la pasada a esos logins: solo se tocan los marcadores en los que están
fijados. Sin él se hacen todos los marcadores para sus usuarios. `--target` apunta a otra base y
`--revert-out` guarda los ids creados (marcadores, filtros por defecto y chips) para poder borrarlos.

Ejecutado el 2026-10-30 sobre producción: 2 marcadores y 5 chips para `sandra.garcia` (usuario 16)
y los mismos 2 + 5 para `javier.decastro` (usuario 263). La definición del script se comparó chip a
chip contra los originales de devel, sin diferencias.

Añadido el 2026-11-24: el marcador «Expediciones pendientes» de Operaciones de almacén > Entregas y
su filtro por defecto. `montse.garcia` (usuario 99) ya los tenía creados a mano (marcador 6, filtro
4798) y el script los reconoce sin tocarlos; para `diego.garcia` (usuario 194) creó el filtro 4799,
el chip 14 y el marcador 7, con la misma definición que los de Montse (dominio
`picking_type_code = outgoing` y `state not in done, cancel`, `context {'group_by': []}`,
`sort ["name"]`, `is_default = True`). La simulación posterior da «YA ESTA» para los cuatro
usuarios. Reversión en `/home/odoo/revert/bookmarks_diego_20261124.json`.

El 2026-11-25 se añadió `soraya.moreno` (usuario 272), que no tenía nada: el script creó el filtro
4800, el chip 15 y el marcador 8, con los mismos campos que los de Montse y Diego. La simulación
posterior da «YA ESTA» para los cinco usuarios (sandra, javier, montse, diego y soraya). Reversión
en `/home/odoo/revert/bookmarks_soraya_20261125.json`.

El 2026-12-01 se añadió «Hoja Transportista», el marcador de Operaciones de almacén > Expediciones
con el filtro «No enviadas» y agrupado por día y transportista. `montse.garcia` ya lo tenía creado a
mano (marcador 10, chips 16-18 compartidos con su marcador «Expediciones»); el script lo reconoce sin
tocarlo y no cambia el `use_in_bookmark` de sus chips. Para `diego.garcia` creó los chips 19-21 y el
marcador 11, y para `soraya.moreno` los chips 22-24 y el marcador 12, con la acción
`pharmadus_stock_shipping.action_pharmadus_expeditions` y la vista
`pharmadus_stock_shipping.view_pharmadus_expeditions_search`. La simulación posterior da «YA ESTA»
para los tres. Reversión en `/home/odoo/revert/bookmarks_hoja_transportista_20261201.json`.

La ejecución final con `--write` sobre producción (2026-12-01) da «YA ESTA» para los cinco usuarios y
no crea nada, así que no genera fichero de reversión. En devel, esa misma pasada creó para
`javier.decastro` los marcadores «Quants» y «Movimientos pendientes» que le faltaban (ids 19 y 20);
la pasada siguiente ya da «YA ESTA» para todos.

El 2026-12-15 se detectó que en producción no había **ningún** marcador (ni para Sandra ni para el
resto): `res.bookmark` y `search.history` estaban vacíos y no quedaban los `ir.filters`
«Expediciones pendientes». No es solo que se reinstalase el módulo: **la base `prod` se volvió a
volcar/recargar el 2026-12-14** (el 9/12 la migración ya se había ejecutado sobre otra base recién
volcada, según `/home/odoo/revert/migracion_prod_20261209/RESUMEN.md`). Pruebas:

- Todos los módulos propios tienen su registro de `ir.module.module` creado el 14/12 a las 10:58 y
  escrito a las 16:56-17:59 UTC; el `bookmark` se reinstaló, y por eso sus tablas y los `ir.filters`
  se perdieron. El 14/12 se instala/actualiza el módulo; no hay escrituras con `write_date` del 9/12.
- Los datos base tienen `write_date` del 1/12 (194.658 albaranes, 42.094 lotes, 182.561 asientos…).
- Falta casi todo lo que escribió la batería del 9/12: 0 de los 17 centros de trabajo de línea
  (frente a 17), 153 operaciones (frente a 1.539), 0 plantillas con campos de especificaciones
  (frente a 3.936), 168 plantillas con secuencia de lote (frente a 3.542), 8.864 estados de lote
  heredados sin normalizar, 0 lotes con tipo de envase (frente a 12.998), 0 clientes con
  `valued_picking` (frente a 43.059), 0 `mrp.bom.code` (frente a 2.483), 0
  `pharmadus_expedition_sent` (frente a 94.860) y 0 marcadores.
- El 14/12 solo se re-aplicó una parte: EDI (8.044 pedidos con `customer_transmitter`, 102
  partners con `edi_desadv`), expiración de productos (2.872 plantillas con
  `use_expiration_date`) y parte de los canales de venta (12.496 asientos), todo con `write_date`
  del 14/12.

Se volvió a ejecutar `create_bookmarks.py --write` contra Comunitea: recreó los 10 marcadores, 22
chips y 3 filtros por defecto (ids de marcadores 1-10; filtros 4803-4805), con reversión en
`/home/odoo/revert/bookmarks_20261215.json`.

Se relanzó la batería completa el 2026-12-15 (08:01–08:57 UTC): el resultado está en
`/home/odoo/revert/migracion_prod_20261215/RESUMEN.md`. El único bloqueo fue la automatización
heredada 3 (acción hija 1817), que abortaba la creación de operaciones de LdM con
`NameError: name 'object' is not defined`; se desactivaron las automatizaciones heredadas 2 y 3 con
`fix_legacy_crons.py --deactivate-legacy-automations` (reversión en
`/home/odoo/revert/migracion_prod_20261215/revert/legacy_automations.json`) y se relanzó
`03 bom_ops` (1.424 operaciones; 1.691 de LdM en total). Los pasos 18 y 20 terminan con código 1
solo por incidencias de la fuente (250 expediciones y 42 pedidos EDI sin correspondencia); el resto
termina con 0. Sigue pendiente `migrate_user_signatures.py`, que requiere `odoo shell` sobre `prod`.

## Cuenta bancaria requerida en los métodos de pago salientes

`scripts/mark_bank_account_required.py` marca la opción **«Cuenta bancaria requerida»**
(`account.payment.method.bank_account_required`) en **todos los métodos de pago salientes** de la
base de destino. No lee nada del origen: es un ajuste de configuración de Odoo 18, así que sirve
igual para `devel` (`config.json`) que para Comunitea (`config.json.comunitea`, **producción**).

- **Qué implica:** la opción la añade `account_payment_mode` (OCA) y la consume
  `account_payment_order`. Con ella marcada, al confirmar una orden de pago (`draft2open`) se exige
  la cuenta bancaria del **diario** (`journal_id.bank_account_id`) y la del **proveedor** en cada
  línea (`payment_line.partner_bank_id`); si falta alguna, la confirmación falla con «Missing bank
  account on bank journal» o «Missing Partner Bank Account».
- **Qué marca:** los métodos con `payment_type = outbound`, **archivados incluidos**
  (`active_test: False`): los archivados siguen colgados de órdenes y asientos antiguos y la opción
  se evalúa al confirmarlas. Los entrantes no se tocan salvo que se pida `--payment-type
  inbound|both`.
- **Idempotente:** solo escribe los métodos que tienen la opción desmarcada y después relee la base
  para comprobarlo. `--method-ids` limita la pasada a unos ids concretos.

```bash
# simulación (no escribe nada)
python3 migracion_pharmadus_8_18/scripts/mark_bank_account_required.py \
  --config migracion_pharmadus_8_18/config.json
# escritura
python3 migracion_pharmadus_8_18/scripts/mark_bank_account_required.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write
```

Resultado del 2026-11-04: **11 métodos salientes** en cada base y los 11 marcados.

| Base | Ya marcados | Marcados por el script | Métodos que faltaban |
| --- | --- | --- | --- |
| `devel` | 5 | 6 | `manual`, `check_printing`, `csb34`, `csb3401`, `conf_popular`, `confirming_aef` |
| Comunitea (`prod`) | 7 | 4 | `manual`, `check_printing`, `csb34`, `csb3401` |

Los cinco SEPA Credit Transfer (v02–v05 y `pain.001.003.03`) ya venían marcados en las dos bases.

**Efecto a tener en cuenta en producción** (comprobado el 2026-11-04, tras la escritura): de los 29
diarios de banco **14 no tienen cuenta bancaria** (p. ej. `BANCO SABADELL - 03 2011`, `Pagarés`,
`Talones`, `Cheques`, `Devoluciones de efectos`), así que una orden con esos diarios ya no se podrá
confirmar. Y de las **20 órdenes de pago en borrador** con método `manual` (`Pago Pro -
Transferencia *`), **5 tienen alguna línea sin cuenta bancaria de proveedor** (`2025/062`,
`2025/065`, `2025/145`, `2025/185` y `2025/273`; 11 líneas de 120): tampoco se confirmarán hasta
rellenar el dato. Es justo lo que la opción pretende exigir, pero conviene repasar esas órdenes
antes de confirmarlas. Volver atrás es desmarcar el campo en los métodos afectados.

## Método de pago SEPA Direct Debit v02 en los diarios

`scripts/configure_sepa_dd_journals.py` añade a los diarios indicados la línea de método de pago
entrante (`account.payment.method.line`) del método
`account_banking_sepa_direct_debit.sepa_direct_debit` («SEPA Direct Debit v02 (recommended)»;
`pain.008.001.02`). En español ese registro se muestra como **«Adeudo directo SEPA para clientes»**:
no lleva «v02» en el nombre visible. Además hay dos registros heredados `v03` y `v04` con el mismo
código `sepa_direct_debit`, que no se tocan. El script localiza el método por XML ID y, si falta,
por código + tipo + versión PAIN, no por el nombre.

Diarios de `JOURNAL_NAMES`:

- `CREDITO ABANCA - 02 0104` (id 211)
- `CREDITO CAJAMAR - 80 0474` (id 106)
- `BANKINTER - 03 5816` (id 113)
- `SANTANDER - 08 9356` (id 37)

No es un modo de pago (`account.payment.mode`) sino el método que acepta cada diario en su pestaña
**Pagos entrantes**. Comportamiento:

- **Idempotente:** si el diario ya tiene una línea con ese método, no duplica nada.
- Al crear la línea copia la cuenta de cobros pendientes (`payment_account_id`) de la línea manual
  entrante del propio diario (en Comunitea, `000002 Outstanding Receipts`, id 18882).
- Simula por defecto; `--write` crea las líneas y después relee la base para comprobar que los
  cuatro diarios aceptan el método.
- Avisa (sin fallar) de los modos activos que usan este método con un diario fijo que no está en la
  lista. En la simulación del 2026-12-17 sobre Comunitea aparecen los modos 52 «Cobro Cli - Giro SEPA
  Abanca» (diario 102, `ABANCA - 01 8173`) y 97 «Cobro Cli - Giro SEPA Credito Santander» (diario
  88, `CRÉDITO SANTANDER ESPAÑOL - 17 3453`). Esos dos diarios no están en `JOURNAL_NAMES`: para que
  esos modos cumplan la restricción de `account_payment_mode` hay que añadirlos a la lista o
  cambiarles el diario fijo con `scripts/reassign_sepa_dd_modes.py`.

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/configure_sepa_dd_journals.py \
  --config migracion_pharmadus_8_18/config.json.comunitea
# escritura
python3 migracion_pharmadus_8_18/scripts/configure_sepa_dd_journals.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write
```

Resultado de la ejecución del 2026-12-17 en Comunitea: se crearon las líneas **1263** (diario 211),
**1264** (106), **1265** (113) y **1266** (37), todas con la cuenta 18882; la simulación posterior ya
no tiene nada pendiente.

## Diario fijo de los modos de adeudo directo SEPA 52 y 97

`scripts/reassign_sepa_dd_modes.py` cambia el diario fijo de los dos modos de domiciliación de
clientes que quedaban apuntando a diarios sin el método:

| Modo | Nombre | Diario actual | Diario nuevo |
| --- | --- | --- | --- |
| 52 | Cobro Cli - Giro SEPA Abanca | 102 `ABANCA - 01 8173` | 211 `CREDITO ABANCA - 02 0104` |
| 97 | Cobro Cli - Giro SEPA Credito Santander | 88 `CRÉDITO SANTANDER ESPAÑOL - 17 3453` | 37 `SANTANDER - 08 9356` |

Los IDs de los modos y de los diarios se comprueban contra los nombres esperados. En SIGI y en
Comunitea los IDs coinciden (52/97 y 102/88 como origen, 211/37 como destino), pero si en otra base
no coincidieran el script se detiene antes de escribir. También exige que el diario actual sea el de
origen (o ya el de destino, para ser idempotente), que el modo esté activo y sea entrante, y que el
diario destino tenga habilitado el método del modo (si no, recuerda ejecutar antes
`configure_sepa_dd_journals.py`). Simula por defecto y, al escribir, relee los modos para comprobar
que quedan en el diario destino.

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/reassign_sepa_dd_modes.py \
  --config migracion_pharmadus_8_18/config.json.comunitea
# escritura
python3 migracion_pharmadus_8_18/scripts/reassign_sepa_dd_modes.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write
```

Resultado de la ejecución del 2026-12-17 en Comunitea: los modos 52 y 97 quedan apuntando a los
diarios 211 y 37 respectivamente; la comprobación posterior no dio errores y la simulación
siguiente ya no tiene cambios pendientes.

## Dirección y órdenes de pago de los modos «Cobro Cli»

`scripts/fix_cobro_cli_direction.py` corrige los modos `account.payment.mode` cuyo nombre empieza
por «Cobro Cli»:

- Los que siguen con `payment_type = outbound` y método `[manual] Manual Payment (outbound)` pasan a
  `[manual] Manual Payment (inbound)`. `payment_type` es un campo relacionado con el método.
- Ajusta **`payment_order_ok`**: a `False` en los «Cobro Cli» con método manual inbound y a `True`
  en los giros de domiciliación SEPA (`sepa_direct_debit`). El desplegable de órdenes de cobro usa
  `[('payment_order_ok', '=', True), ('payment_type', '=', 'inbound')]`, así que solo deben quedar
  seleccionables los cuatro giros SEPA.
- Incluye los archivados (siguen asignados a documentos históricos y deben ser coherentes si se
  consultan o reactivan). No toca los «Pago Pro» ni cambia el método de los giros SEPA.

Antes de escribir exige que todos los modos outbound del ámbito usen exactamente el método manual
outbound, que su diario (fijo o variable) exista, sea de la misma compañía y tenga habilitado el
método manual inbound; si algo no cuadra, se detiene. Idempotente; simula por defecto y, al
escribir, relee todos los modos «Cobro Cli» para comprobar tanto la dirección como
`payment_order_ok`.

Solo corrige la definición de los modos, no reasigna documentos históricos: los pedidos y facturas
de compra antiguos que venían usando modos «Cobro Cli» (sobre todo el modo 9) hay que revisarlos
aparte si se quiere coherencia total.

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/fix_cobro_cli_direction.py \
  --config migracion_pharmadus_8_18/config.json.comunitea
# escritura
python3 migracion_pharmadus_8_18/scripts/fix_cobro_cli_direction.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write
```

Resultado de la ejecución del 2026-12-17 en Comunitea: los **26 modos outbound manual** (24 activos
y 2 archivados) pasaron a `Manual Payment (inbound)`; los **30 modos «Cobro Cli»** quedan entrantes
(4 SEPA Direct Debit + 26 manual inbound). Además se dejó `payment_order_ok=True` solo en los cuatro
giros SEPA (52, 84, 92 y 97) y `False` en los otros 26, con lo que el desplegable de órdenes de
cobro queda únicamente con esos cuatro giros. La simulación posterior ya no tiene nada pendiente.

## Paso de Popular a Santander, modos 9 y 14 y Confirming AEF

`scripts/fix_popular_to_santander.py` recoge el resto de correcciones relacionadas con la
desaparición de Banco Popular:

- **Cuenta bancaria 36594** (`ES79 0075 0197 4305 0017 3453`): pasa el banco de 248
  `POPULAR ESPAÑOL` a 57 `SANTANDER`. No toca el IBAN ni el número de cuenta; `bank_name` y
  `bank_bic` son relacionadas y el diario 88 se actualiza desde la cuenta. No renombra el banco 248
  (está compartido por muchas cuentas de terceros).
- **Modo 14** `Pago Pro - Confirming Credito Santander`: diario 88 → 37 (`SANTANDER - 08 9356`) y
  método 17 (`conf_popular`, huérfano) → 19 (`[confirming_aef] Confirming AEF`).
- **Modo 9** `Cobro Cli - Transferencia Credito Santander`: diario 88 → 37 y se le borra la nota.

Valida IDs y nombres de cuenta, diarios, métodos y modos, que el estado de partida sea el esperado
(88 / método 17 / banco 248) y que el diario 37 tenga habilitados Confirming AEF en salida y Manual
Payment en entrada (lo exige la restricción de `account_payment_mode`). Simula por defecto y, al
escribir, vuelve a leerlo todo. Avisa de que el modo 14 queda con Confirming AEF pero sin contrato
AEF (`aef_confirming_contract`) ni modalidad (`aef_confirming_modality`); son datos que hay que poner
con el banco antes de generar ficheros. La otra cuenta de empresa que sigue en `POPULAR ESPAÑOL`
(25089, diario 42 `POPULAR - 13 0600_no usar`) no se toca: no es la del diario 88.

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/fix_popular_to_santander.py \
  --config migracion_pharmadus_8_18/config.json.comunitea
# escritura
python3 migracion_pharmadus_8_18/scripts/fix_popular_to_santander.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write
```

Resultado de la ejecución del 2026-12-17 en Comunitea: la cuenta 36594 queda en el banco 57
`SANTANDER` sin cambiar el IBAN; el modo 14 pasa al diario 37 con Confirming AEF y el modo 9 al diario
37 sin nota. La simulación posterior ya no tiene cambios pendientes. Después se cargaron los datos AEF
del modo 14: `aef_confirming_contract` = `3XO` (el campo AEF «Nº Contrato / Nº Sufijo» lleva el
mnemónico de Santander; el número de contrato de 18 cifras no cabe junto a él en los 20 caracteres del
campo), modalidad `1` y tipo `T`; se regeneró el fichero de prueba `PAY0005.txt`.

## Altas en el grupo Control de calidad/Responsable

`scripts/add_quality_control_managers.py` añade a `sandra.garcia@pharmadus.com` (id 16) y
`javier.decastro@pharmadus.com` (id 263) al grupo
`quality_control_oca.group_quality_control_manager` («Control de calidad / Responsable»).
Solo escribe en destino, simula por defecto y es idempotente: únicamente añade el grupo a quien
no lo tenga y, al final, relee `groups_id` y comprueba `has_group`. El alta es la que permite
validar las transferencias internas que salen de Control de calidad o de una sububicación suya
(ver la condición en `pharmadus_base/models/stock_picking.py`).

```bash
python3 migracion_pharmadus_8_18/scripts/add_quality_control_managers.py \
  --config migracion_pharmadus_8_18/config.json.comunitea
python3 migracion_pharmadus_8_18/scripts/add_quality_control_managers.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write \
  --revert-out /home/odoo/revert/quality_control_managers_20261219.json
```

La reversión guarda los usuarios añadidos; para quitarlos se escribe el grupo con el comando
`(3, group_id)` en su `groups_id`. El paso `14f quality_managers` de `run_migracion.sh` lo
ejecuta en la batería completa.

## Menús de informes de almacén para usuarios

`scripts/configure_stock_report_menus.py` es un ajuste de **datos de una sola vez** (no es código
de módulo): escribe `ir.ui.menu.groups_id` por XML-RPC para que:

- **Almacén > Informes** (`stock.menu_warehouse_report`) y su hijo **Inventario**
  (`stock.menu_valuation`) incluyan `stock.group_stock_user` («Almacén / Usuario»).
- Los otros hijos de «Informes» (`stock.menu_product_stock`, `stock.stock_move_line_menu`,
  `stock.stock_move_menu` y `stock_account.menu_valuation`) queden solo para
  `stock.group_stock_manager` («Almacén / Responsable»).

Así todos los usuarios del almacén ven únicamente **Almacén > Informes > Inventario**, sin
añadirlos a Responsable ni tocar sus grupos. Simula por defecto, es idempotente y con
`--revert-out` guarda los grupos anteriores de los menús cambiados.

```bash
python3 migracion_pharmadus_8_18/scripts/configure_stock_report_menus.py \
  --config migracion_pharmadus_8_18/config.json.comunitea
python3 migracion_pharmadus_8_18/scripts/configure_stock_report_menus.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write \
  --revert-out /home/odoo/revert/stock_report_menu_groups_20261219.json
```

## Informes heredados que apuntan a un modelo que ya no existe

`scripts/remove_legacy_reports.py` retira de la base de destino los informes (`ir.actions.report`)
cuyo campo `model` no existe en `ir.model`. Son personalizaciones que en SIGI se crearon desde la
interfaz (por eso su plantilla QWeb lleva el módulo `__export__`) y que la migración arrastra a Odoo
18: si el modelo cambió de nombre (`stock.production.lot` pasó a `stock.lot` en Odoo 17), el informe
ya no se puede imprimir, pero **sigue saliendo en el menú Imprimir** del modelo al que está
enlazado, porque `binding_model_id` apunta al `ir.model` actual y ese enlace sobrevive a la
migración.

- **Caso actual:** «Etiqueta cajón GTIN14» (informe 1825, plantilla QWeb
  `__export__.ir_ui_view_etiqueta_eco_lote`, modelo `stock.production.lot`), enlazado a `stock.lot`
  en las dos bases. Lo sustituyen las **«Etiquetas de cajones»** de `product_gtin_codes` (asistente
  desde el lote, con el GTIN-14 elegible e impresión en PDF), así que se retira del menú.
- **Qué no toca:** la plantilla QWeb heredada se queda en la base, huérfana. Es la única copia del
  diseño de SIGI que hay dentro de Odoo 18 y no se muestra en ningún sitio; el script la lista en la
  simulación y en la reversión para que se sepa cuál es.
- **Simulación por defecto e idempotente:** sin `--write` solo informa y, si no queda ningún
  informe huérfano, no hace nada. Al terminar relee la base y comprueba el menú Imprimir tal como lo
  pide el cliente web (`ir.actions.actions.get_bindings`).
- `--report-ids` limita la pasada a unos ids concretos y `--revert-out` guarda un JSON con todos los
  campos de los informes borrados para recrearlos a mano (la plantilla QWeb sigue en la base).

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/remove_legacy_reports.py \
  --config migracion_pharmadus_8_18/config.json
# escritura, guardando la reversión
python3 migracion_pharmadus_8_18/scripts/remove_legacy_reports.py \
  --config migracion_pharmadus_8_18/config.json --write \
  --revert-out /home/odoo/revert/legacy_reports_revert.json
```

Resultado del 2026-11-19: en `devel` se borró el informe 1825 y el menú Imprimir del lote quedó con
los seis informes legítimos (PDF y ZPL del lote, las dos etiquetas de recepción y las de aprobado y
rechazado). En Comunitea (`prod`) la simulación encuentra el mismo informe 1825: está pendiente
retirarlo también allí, lo natural es hacerlo cuando se instale el módulo que aporta la etiqueta
sustituta.

## Albarán de proveedor en el documento de origen

En SIGI el módulo `stock_reception` añade `stock.picking.supplier_delivery_note` («Albarán de
proveedor»). Ese campo **no existe en Odoo 18**, así que el dato se perdía en la migración.
`scripts/migrate_supplier_delivery_note.py` lo conserva escribiéndolo en el campo
`stock.picking.origin` del 18 detrás del documento de origen (el pedido de compra), separados por un
solo espacio:

```text
origin(18) = "<origin(8)> <albarán de proveedor>"    # --format origin-note (por defecto)
```

El orden y el formato se eligen con `--format`:

| Valor | Resultado |
| --- | --- |
| `origin-note` (por defecto) | `PO14091 A6-5014` |
| `note-origin` | `A6-5014 PO14091` |
| `origin-alb-note` | `PO14091 ALB A6-5014` |

- **Emparejamiento:** nombre de albarán + compañía, igual que `migrate_expedition_sent.py`; los
  nombres coinciden entre los dos Odoo (`CY01\IN\00034`). Solo lee del origen, nunca escribe en SIGI.
- **Escritura conservadora:** solo pisa `origin` del 18 cuando sigue siendo igual al del 8. Si
  alguien lo ha tocado en el 18 (albarán recreado, origen anotado a mano) se informa como
  **conflicto** y se deja intacto; `--force` lo pisa.
- **Idempotente:** los albaranes ya concatenados se reconocen y no se reescriben. Entran todos los
  estados, también cancelados y `assigned`, porque el dato es informativo.
- `--revert-out` guarda un JSON con el `origin` anterior de cada albarán escrito; `--limit` limita
  la pasada para probar y `--strict` sale con error si quedan conflictos o albaranes sin
  correspondencia.

```bash
# simulación (no escribe nada)
python3 migracion_pharmadus_8_18/scripts/migrate_supplier_delivery_note.py \
  --config migracion_pharmadus_8_18/config.json
# escritura, guardando la reversión
python3 migracion_pharmadus_8_18/scripts/migrate_supplier_delivery_note.py \
  --config migracion_pharmadus_8_18/config.json --write \
  --revert-out /home/odoo/revert/supplier_delivery_note_revert.json
```

Resultado de la simulación previa del 2026-11-19 (antes de ejecutar) en las dos bases:

| Concepto | `devel` | Comunitea (`prod`) |
| --- | ---: | ---: |
| Con albarán de proveedor en SIGI | 8.273 | 8.273 |
| En blanco (solo espacios) | 65 | 65 |
| Claves únicas (compañía + nombre) | 8.208 | 8.208 |
| Encontrados en el 18 | 8.145 | 8.200 |
| Ya concatenados | 0 | 0 |
| **Pendientes de escribir** | **8.144** | **8.197** |
| Conflictos (`origin` cambiado en el 18) | 1 | 3 |
| Sin correspondencia en el 18 | 63 | 8 |

- `devel` es una copia anterior a SIGI: los 63 sin correspondencia son recepciones posteriores a la
  copia (nombres por encima de `CY01\IN\11262`, el máximo de esa base). El único conflicto es un
  albarán con el mismo nombre pero otro origen.
- En **producción** los 3 conflictos son `origin` anotados a mano por almacén el mismo 2026-11-19
  (`CY01\IN\11249`: `PO13964 123`; `CY01\IN\11338`: `PO14091   ALB A6-5014`; `CY01\IN\11357`:
  `PO14061  ALB A6-5017`); el script no los toca, `--force` para normalizarlos. Los 8 sin
  correspondencia son las recepciones más recientes de SIGI, que aún no están en esa base. **La
  base de producción es viva**: los números pueden cambiar entre pasadas.
- **Ejecutado el 2026-11-19** (13:15–13:20, hora local): **8.144 albaranes escritos en `devel`**
  (8.144/8.144 revalidados al terminar, 0 errores) y **8.197 en Comunitea (`prod`)** (8.197/8.197
  revalidados, 0 errores). Al repetir la simulación, las dos bases dan «Ya concatenados» = 8.144 /
  8.197 y «Pendientes de escribir» = 0: el script es idempotente también contra las bases reales.
  Quedan sin tocar los conflictos (1 / 3) y los albaranes sin correspondencia (63 / 8) descritos
  arriba.
- Reversión guardada en `/home/odoo/revert/supplier_delivery_note_devel_20261119-121516.json`
  (8.144 registros, con su `origin` anterior) y `supplier_delivery_note_prod_20261119-121633.json`
  (8.197 registros).

## Fecha de caducidad sin tiempos configurados

La casilla **«Fecha de caducidad»** (`product.template.use_expiration_date`) activa la gestión de
caducidad, pero no aporta nada si los cuatro tiempos de la sección **«FECHAS»** están a cero. En la
migración quedaron **1.327 plantillas activas en `devel` y 1.331 en Comunitea** con la casilla
marcada y todos los tiempos a 0 (palets, bolsas, etiquetas, cajas…); con ella activa, el alta de un
lote les calcula una fecha de caducidad igual a la de recepción.

`scripts/clean_product_expiry_without_times.py` desmarca la casilla en esos productos:

- **Campos que mira:** `expiration_time` («Tiempo de vida producto»), `use_time` («Duración del
  producto»), `removal_time` («Tiempo eliminación producto») y `alert_time` («Tiempo de alerta
  producto»). Basta con que uno sea distinto de 0 para no tocar el producto; los valores vacíos
  cuentan como 0.
- **Solo destino:** no lee el origen. Sirve igual para `devel` (`config.json`) que para Comunitea
  (`config.json.comunitea`, producción).
- **Solo activas por defecto:** con `--include-archived` entra también el archivado (567 más en cada
  base: 1.894 en `devel` y 1.898 en Comunitea).
- **Idempotente y con reversión:** al repetir ya no encuentra nada; `--revert-out` guarda los ids
  desmarcados para poder volver a marcarlos, y al final relee para comprobar que la casilla quedó
  desmarcada. `--limit` limita la pasada para pruebas.

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/clean_product_expiry_without_times.py \
  --config migracion_pharmadus_8_18/config.json
# escritura, guardando la reversión
python3 migracion_pharmadus_8_18/scripts/clean_product_expiry_without_times.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write \
  --revert-out /home/odoo/revert/product_expiry_flags_prod.json
```

Resultado de la simulación previa (2026-11-19, antes de ejecutar):

| Concepto | `devel` | Comunitea (`prod`) |
| --- | ---: | ---: |
| Plantillas activas con la casilla marcada | 2.929 | 2.880 |
| Con algún tiempo configurado (no se tocan) | 1.602 | 1.549 |
| **A desmarcar** | **1.327** | **1.331** |

- **Ejecutado el 2026-11-19** (13:25, hora local): **1.327 plantillas desmarcadas en `devel`** y
  **1.331 en Comunitea (`prod`)**, con 0 errores y 0 pendientes al releer. Al repetir la simulación,
  las dos bases dan «con los cuatro tiempos a 0» = 0 y «Nada que hacer»: quedan con la casilla las
  1.602 / 1.549 que sí tienen algún tiempo configurado. Los tiempos no se han tocado.
- Reversión guardada en `/home/odoo/revert/product_expiry_flags_devel_20261119.json` (1.327
  registros) y `product_expiry_flags_prod_20261119.json` (1.331), para volver a marcar la casilla si
  hiciera falta.
- Quedan **567 plantillas archivadas** en cada base con el mismo caso; no se han tocado porque el
  script procesa solo activas por defecto (`--include-archived` para incluirlas).

## Referencia de las LdM desde el nombre del 8

En Odoo 8 el nombre de la lista de materiales (`mrp.bom.name`) lleva delante el número de
lista y, a veces, detrás una etiqueta entre corchetes:

```text
Lista (1): 8 de Marzo (Canela Regaliz) ECO LTTA 20 pir [Dsd Intermedio-ProtocoloGenerico]
```

En Odoo 18 la LdM ya no tiene nombre; el texto que no es el producto se guarda en
`mrp.bom.code` («Referencia»). `scripts/migrate_bom_references.py`:

- empareja las LdM de origen y destino por `mrp.bom.id` (la migración conservó los ids) y
  comprueba que las dos apuntan a la misma plantilla de producto;
- quita del nombre el nombre del producto asociado (plantilla o variante), limpia los
  separadores que quedan (dos puntos, espacios, guiones) y escribe el resto en `code`;
- si el nombre del producto que aparece en la LdM no coincide con el producto asociado, lo
  avisa con el detalle. Aun así calcula la referencia con lo que queda al quitar el
  producto, para que un despiste no deje la referencia vacía;
- solo escribe lo que cambia. Si el destino ya tiene otra referencia distinta, no la pisa
  salvo `--overwrite`. Es idempotente y admite `--limit`, `--revert-out` y `--report-out`.

Ejemplo del mapeo:

| Odoo 8 `mrp.bom.name` | Odoo 18 `mrp.bom.code` |
| --- | --- |
| `Lista (1): 8 de Marzo (Canela Regaliz) ECO LTTA 20 pir [Dsd Intermedio-ProtocoloGenerico]` | `Lista (1) [Dsd Intermedio-ProtocoloGenerico]` |
| `Lista (0): Helps Feminin 20 PL 1426/4` | `Lista (0)` |
| `Lista (102): Piramides Te Azul/Oolong Tea 20 (I) (CAUTIVA) COL [Dsd Prod. España]` | `Lista (102) [Dsd Prod. España]` |
| `Organic Relax LTTA Env. Indv. (1und) [Desde producto terminado]` | `[Desde producto terminado]` |
| `Mint LTTA 20` | *(vacío: el nombre era solo el producto)* |

Los avisos de nombre distinto se imprimen en dos bloques («revisar» y «solo mayúsculas,
acentos o espacios»); el CSV de `--report-out` lleva una fila por LdM revisada, con
`product_match`, la referencia calculada y el detalle. Las LdM archivadas también se
procesan y quedan en el CSV, pero sus avisos no se mezclan con los de las activas.

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/migrate_bom_references.py \
  --config migracion_pharmadus_8_18/config.json --report-out /tmp/bom_refs.csv

# escritura, guardando la reversión
python3 migracion_pharmadus_8_18/scripts/migrate_bom_references.py \
  --config migracion_pharmadus_8_18/config.json --write \
  --revert-out /home/odoo/revert/bom_references_devel.json \
  --report-out /home/odoo/revert/bom_references_devel.csv
```

Resultado de la simulación en `devel` (2026-12-02):

| Concepto | `devel` |
| --- | ---: |
| LdM en origen | 2.649 (1.592 activas / 1.057 archivadas) |
| LdM en destino | 2.637 (1.587 activas / 1.050 archivadas) |
| Emparejadas por id | 2.637 |
| Activas en origen sin LdM en destino | 9 |
| **Referencias a escribir** | **2.475** |
| Sin texto extra (referencia vacía) | 162 |
| Avisos de nombre distinto (activas) | 34 |
| Avisos solo de formato (activas) | 12 |

Las 9 LdM activas del 8 sin correspondencia en el 18 son posteriores a la migración
(ids 21802 y siguientes) y se listan en la simulación; no se pueden migrar hasta que exista su
LdM en destino. Los avisos de nombre distinto incluyen casos como `MÉJICO` delante del
producto, `(MZL)` que falta en el nombre de la LdM, `Mecla` por `Mezcla` o `170g` por
`120g`; la referencia calculada conserva el texto extra que haya alrededor del producto.

## Nombres de lote sugeridos en recepciones importadas

`scripts/fill_receipt_lot_names.py` rellena `stock.move.line.lot_name` en las recepciones
abiertas importadas de Odoo 8, para que muestren el mismo nombre de lote sugerido que las
que nacen de un pedido de compra nuevo.

El módulo `pharmadus_base` rellena ese campo solo al crear la línea de movimiento
(`default_get`, `onchange` y `create` de `stock.move.line`, con
`_pharmadus_get_lot_name_from_sequence`). Las líneas que llegan en el volcado de Odoo 8 ya
existen y no pasan por ese `create`, así que quedan con `lot_name` vacío aunque el producto
tenga secuencia. No se recalcula al abrir el albarán.

El script:

- recorre los albaranes de entrada abiertos (ni `done` ni `cancel`) de tipos de operación
  que crean lotes (`use_create_lots`);
- busca sus líneas sin `lot_id` ni `lot_name`;
- se queda con los productos que tienen trazabilidad y `lot_sequence_id`;
- llama a `ir.sequence.next_by_id()` de la secuencia del producto, igual que el hook, y
  escribe el resultado en `lot_name`;
- es idempotente: una segunda pasada no encuentra líneas pendientes;
- simula por defecto; con `--write` guarda la reversión (`--revert-out`, que restaura
  `lot_name` pero no rebobina las secuencias porque `next_by_id()` sí las consume);
- admite `--limit`, `--picking-ids`, `--verbose` y `--restore-from`.

Uso contra Comunitea:

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/fill_receipt_lot_names.py \
  --config migracion_pharmadus_8_18/config.json.comunitea

# escritura, guardando la reversión
python3 migracion_pharmadus_8_18/scripts/fill_receipt_lot_names.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write --verbose \
  --revert-out /home/odoo/revert/fill_receipt_lot_names_prod_20261216/revert.json
```

Resultado en Comunitea (`prod`, 2026-12-16): en la primera pasada, 103 líneas de 101
productos y 9 secuencias; en la re-ejecución completa posterior a la recarga de la base se
rellenaron **104 líneas** con **0 errores** y 0 pendientes en la simulación posterior. La
reversión de esta última pasada está en
`/home/odoo/revert/migracion_prod_20261216_1410/revert/lot_names.json` (104 líneas; no
rebobina las secuencias).

## Acciones de servidor heredadas del flujo de producción

`scripts/remove_legacy_production_actions.py` retira del menú de acciones de `mrp.production`
las ocho acciones de servidor que quedaron de Odoo 8:

- `@ 2 - Avanzar flujo producción a "Ready"`
- `@ 6 - Avanzar flujo producción a "Realizada" (usar si devuelve y no avanza error min() arg )`
- `@ 5 - Avanzar flujo producción a "Released" (usar si no consume pero libera)`
- `@ 4 - Avanzar flujo producción a "Final qty set"`
- `@ 3 - Avanzar flujo producción a "In production"`
- `@ Avanzar flujo producción a "Esperando Materias Primas"`
- `@ Avanzar flujo producción a "Nuevo"`
- `@ 1 - Recomprobar disponibilidad`

En Odoo 8 avanzaban el flujo antiguo de la orden; al migrar quedaron como
`ir.actions.server` enlazadas a `mrp.production` (`binding_model_id` con `binding_type =
'action'`), así que seguían apareciendo en el menú de acciones del formulario. Su código usa
`object`, `cr` y `model.run([...])`, que no existen en Odoo 18: si se pulsan, fallan.

El script:

- localiza las acciones por nombre normalizado (sin acentos, mayúsculas ni espacios
  sobrantes) y comprobando que son de `mrp.production`; no toca las demás acciones del
  modelo;
- antes de borrar comprueba que no estén referenciadas por crones, automatizaciones, otra
  acción padre ni que pertenezcan a una automatización; si lo están, las omite y lo avisa;
- como `ir.actions.server` no tiene campo `active`, las retira con `unlink` (desaparecen el
  menú y la acción) y guarda en `--revert-out` el contenido completo de las acciones
  borradas para poder recrearlas;
- es idempotente y sin `--write` solo simula; al terminar relee el menú de acciones con
  `ir.actions.actions.get_bindings`;
- en `run_migracion.sh` es el paso `17b production_actions`.

Uso contra Comunitea:

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/remove_legacy_production_actions.py \
  --config migracion_pharmadus_8_18/config.json.comunitea

# escritura, guardando la reversión
python3 migracion_pharmadus_8_18/scripts/remove_legacy_production_actions.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write \
  --revert-out /home/odoo/revert/migracion_prod_20261228_legacy_actions/revert/production_actions.json
```

Resultado en Comunitea (`prod`, 2026-12-28): se localizaron las **8** acciones heredadas y se
borraron con **0 errores**; el menú Action de `mrp.production` quedó con las **8** acciones
estándar (Post WIP Accounting Entry, Mark as Done, Unreserve, Split, Merge, Plan based on
Components Availability, Lock/Unlock y Scrap). La reversión está en
`/home/odoo/revert/migracion_prod_20261228_legacy_actions/revert/production_actions.json`.

## Módulo redundante de aviso de producción

`scripts/uninstall_mrp_product_warning.py` garantiza que quede desinstalado el módulo privado
`mrp_product_warning` (Comunitea/pharmadus), porque el aviso de producción ya vive en
`product.template.pharmadus_production_warning` de `pharmadus_base`.

El script:

- lee `ir.module.module` e `ir.module.module.dependency` y calcula el cierre de dependientes
  inversos de `mrp_product_warning`;
- desinstala también los dependientes instalados: en desarrollo, `popup_warning2message`;
- sin `--write` solo simula; con `--write` usa `button_immediate_uninstall`, la misma vía que el
  botón de la interfaz, y guarda en `--revert-out` los módulos y su estado previo;
- verifica después que todos quedan en estado `uninstalled`; es idempotente;
- en `run_migracion.sh` es el paso `25 redundant_modules`.

Uso:

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/uninstall_mrp_product_warning.py \
  --config migracion_pharmadus_8_18/config.json.comunitea

# escritura, guardando la reversión
python3 migracion_pharmadus_8_18/scripts/uninstall_mrp_product_warning.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write \
  --revert-out /home/odoo/revert/migracion_prod/revert/redundant_modules.json
```

Resultado en desarrollo (2026-12-28): se desinstalaron `mrp_product_warning` y
`popup_warning2message`; `pharmadus_base` conservó los 393 avisos en
`product.template.pharmadus_production_warning`. En Comunitea (`prod`) ambos módulos ya
estaban desinstalados, por lo que la simulación no encuentra nada que hacer.

## Precio 0 de los productos de la sublínea PH - Prest - Transporte

`scripts/set_transport_subline_price_zero.py` pone el **precio de venta**
(`product.template.list_price`) a 0 en todas las plantillas cuya sublínea es
«PH - Prest - Transporte»: los transportistas y las recogidas de sede, que en
Odoo 18 quedaron con el precio por defecto (1,00). No toca el coste
(`standard_price`, que ya está a 0) ni las tarifas de venta (estas plantillas no
tienen reglas fijas propias).

- Solo lee y escribe en el Odoo 18 de la sección `target`: sirve igual para
  `devel` (`config.json`) que para Comunitea (`config.json.comunitea`, producción).
- Procesa las plantillas **activas y archivadas**; con `--active-only` se limita a
  las activas.
- Simula por defecto; con `--write` escribe el precio por bloques de 200,
  guarda en `--revert-out` el `list_price` anterior de cada plantilla y relee
  para comprobar que todas quedan a 0. Es idempotente: omite las que ya están a 0.
- En `run_migracion.sh` es el paso `04b transport_price`, justo después de
  `04 specs` (necesita que la sublínea ya esté asignada en destino) y antes de
  `05 tags`.
- Admite `--limit` y `--sample` para pruebas.

```bash
# simulación
python3 migracion_pharmadus_8_18/scripts/set_transport_subline_price_zero.py \
  --config migracion_pharmadus_8_18/config.json

# escritura, guardando la reversión
python3 migracion_pharmadus_8_18/scripts/set_transport_subline_price_zero.py \
  --config migracion_pharmadus_8_18/config.json.comunitea --write \
  --revert-out /home/odoo/revert/transport_price_zero_prod.json
```

Resultado de la simulación inicial (2026-12-29): en `devel` hay 36 plantillas con
la sublínea, 1 ya a 0 y 35 a 1,00; en Comunitea (`prod`) hay 37, 36 a 1,00 (una de
ellas archivada) y 1 ya a 0. Todas tienen `standard_price = 0`.
