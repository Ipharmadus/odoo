#!/usr/bin/env bash
#
# Orquestador de la bateria completa de migracion Odoo 8 -> Odoo 18.
# El script de referencia vive en el repo; los run_*.sh de
# /home/odoo/revert/migracion_*/ son lanzadores de ejecuciones concretas.
#
# Por defecto SOLO SIMULA. Con --write ejecuta la fase de escritura.
#
# Ejemplos (desde la raiz del repo):
#   migracion_pharmadus_8_18/run_migracion.sh \
#       --config migracion_pharmadus_8_18/config.json.comunitea
#   migracion_pharmadus_8_18/run_migracion.sh \
#       --config migracion_pharmadus_8_18/config.json.comunitea --write

set -u

SELF_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
REPO_DIR=$(cd -- "$SELF_DIR/.." && pwd)
SCRIPTS="$SELF_DIR/scripts"

CONFIG=""
WRITE=0
RUN_DIR=""
ONLY=""
TIMEOUT=7200

usage() {
    cat <<'EOF'
Uso:
  run_migracion.sh --config FICHERO [--write] [--run-dir DIR] [--only PASOS] [--timeout SEGUNDOS]

Sin --write solo simula. Con --write escribe y guarda reversiones en DIR/revert.
--only acepta numeros o nombres de paso separados por comas (p. ej. "06,08" o
"expiry,lot_dates"); si se omite, ejecuta la bateria completa en orden.
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --config)
            [ "$#" -ge 2 ] || { echo "Falta el valor de --config" >&2; exit 2; }
            CONFIG=$2; shift 2 ;;
        --write) WRITE=1; shift ;;
        --run-dir)
            [ "$#" -ge 2 ] || { echo "Falta el valor de --run-dir" >&2; exit 2; }
            RUN_DIR=$2; shift 2 ;;
        --only)
            [ "$#" -ge 2 ] || { echo "Falta el valor de --only" >&2; exit 2; }
            ONLY=$2; shift 2 ;;
        --timeout)
            [ "$#" -ge 2 ] || { echo "Falta el valor de --timeout" >&2; exit 2; }
            TIMEOUT=$2; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Opcion desconocida: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if [ -z "$CONFIG" ]; then
    echo "ERROR: falta --config (p. ej. migracion_pharmadus_8_18/config.json.comunitea)" >&2
    usage >&2
    exit 2
fi
if [ ! -f "$CONFIG" ]; then
    echo "ERROR: no existe el fichero de configuracion: $CONFIG" >&2
    exit 2
fi
case "$TIMEOUT" in
    ''|*[!0-9]*) echo "ERROR: --timeout debe ser un entero de segundos" >&2; exit 2 ;;
esac

# Resuelve el config antes de cambiar al directorio del repo.
CONFIG="$(cd -- "$(dirname -- "$CONFIG")" && pwd)/$(basename -- "$CONFIG")"

if [ "$WRITE" -eq 1 ]; then MODE=write; else MODE=sim; fi
if [ -n "$RUN_DIR" ]; then
    mkdir -p -- "$RUN_DIR" || exit 1
    RUN=$(cd -- "$RUN_DIR" && pwd)
else
    STAMP=$(date -u +%Y%m%d_%H%M%S)
    RUN="${MIGRACION_REVERT_DIR:-/home/odoo/revert}/migracion_${MODE}_${STAMP}"
    mkdir -p -- "$RUN" || exit 1
    RUN=$(cd -- "$RUN" && pwd)
fi
OUT="$RUN/$MODE"
REV="$RUN/revert"
mkdir -p -- "$OUT" || exit 1
if [ "$WRITE" -eq 1 ]; then mkdir -p -- "$REV" || exit 1; fi
cd "$REPO_DIR" || exit 1

: > "$OUT/status.tsv"
echo "INICIO $(date -Is) modo=$MODE config=$CONFIG" > "$OUT/runner.log"

FAILURES=0

should_run() {
    [ -z "$ONLY" ] && return 0
    local item
    local IFS=','
    for item in $ONLY; do
        if [ "$item" = "$1" ] || [ "$item" = "$2" ]; then
            return 0
        fi
    done
    return 1
}

run() {
    local n="$1" name="$2"; shift 2
    if ! should_run "$n" "$name"; then return 0; fi
    local t0 t1 rc line
    t0=$(date +%s)
    timeout "$TIMEOUT" "$@" > "$OUT/${n}_${name}.log" 2>&1
    rc=$?
    t1=$(date +%s)
    printf '%s\t%s\t%s\t%ss\n' "$n" "$name" "$rc" "$((t1-t0))" >> "$OUT/status.tsv"
    line=$(printf '[%s] %s %s rc=%s %ss' "$(date -u +%H:%M:%S)" "$n" "$name" "$rc" "$((t1-t0))")
    printf '%s\n' "$line" | tee -a "$OUT/runner.log"
    if [ "$rc" -ne 0 ]; then
        FAILURES=$((FAILURES + 1))
    fi
}

# Ejecuta un script estandar (--config ...; --write solo en modo escritura).
# El marcador --rev NOMBRE anade --revert-out "$REV/NOMBRE" solo al escribir.
run_step() {
    local n="$1" name="$2" script="$3"; shift 3
    local -a cmd=(python3 "$SCRIPTS/$script" --config "$CONFIG")
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --rev)
                if [ "$WRITE" -eq 1 ]; then cmd+=(--revert-out "$REV/$2"); fi
                shift 2 ;;
            *)
                cmd+=("$1"); shift ;;
        esac
    done
    if [ "$WRITE" -eq 1 ]; then cmd+=(--write); fi
    run "$n" "$name" "${cmd[@]}"
}

# 00: desactiva automatizaciones heredadas que abortan la creacion de operaciones de LdM.
run_step 00 legacy_automations fix_legacy_crons.py --repair-known-automations --deactivate-legacy-automations --rev legacy_automations.json
run_step 01 production_lines create_production_lines.py
# 02: --write aqui solo guarda el mapa local que necesita el paso 03.
run 02 lines_map python3 "$SCRIPTS/export_source_lines_map.py" --config "$CONFIG" --out "$RUN/sigi_lines_map.json" --write
run_step 03 bom_ops add_production_line_operations.py --map "$RUN/sigi_lines_map.json" --keep-existing --rev bom_ops.json
run_step 04 specs migrate_product_specifications.py
# 04b: los productos de la sublinea PH - Prest - Transporte (transportistas y
# recogidas) quedan con precio de venta 0. Depende de la sublinea que fija 04.
run_step 04b transport_price set_transport_subline_price_zero.py --rev transport_price_zero.json
run_step 05 tags migrate_product_extra_categories.py
# 06: --sugerencias todas incluye el grupo revisar_solo_alerta (Mezcla 515, etc.).
run_step 06 expiry migrate_product_expiry.py --sugerencias todas
run_step 07 clean_expiry clean_product_expiry_without_times.py --rev product_expiry_flags.json
run_step 08 lot_dates propagate_lot_expiry_dates.py --rev lot_expiry_dates.json
run_step 09 lot_seq migrate_lot_sequences.py
run_step 09b lot_names fill_receipt_lot_names.py --verbose --rev lot_names.json
run_step 10 lot_states normalize_lot_states.py --force --rev lot_states.json

if [ "$WRITE" -eq 1 ]; then
    DUP_OUT="$REV/lot_packaging_duplicados.csv"
else
    DUP_OUT="$OUT/lot_packaging_duplicados_sim.csv"
fi
run_step 11 packaging migrate_lot_packaging.py --rev lot_packaging.json --duplicates-out "$DUP_OUT"
run_step 12 valued migrate_customer_valued_picking.py
run_step 13 channels migrate_sale_channels.py --batch
run_step 14 bank mark_bank_account_required.py

# Ajustes de medios de pago aplicados el 2026-12-17 (idempotentes, en este orden):
# los diarios aceptan SEPA DD v02, los modos 52/97 usan esos diarios, los
# «Cobro Cli» manuales quedan entrantes y Popular->Santander / modos 9 y 14.
run_step 14b sepa_dd_journals configure_sepa_dd_journals.py
run_step 14c sepa_dd_modes reassign_sepa_dd_modes.py
run_step 14d cobro_cli_direction fix_cobro_cli_direction.py
run_step 14e popular_santander fix_popular_to_santander.py
# Sandra y Javier: grupo Control de calidad/Responsable (para validar
# transferencias internas que salen de Control de calidad).
run_step 14f quality_managers add_quality_control_managers.py --rev quality_control_managers.json
# Menús de informes: los usuarios de almacén ven solo Almacén > Informes > Inventario.
run_step 14g stock_report_menus configure_stock_report_menus.py --rev stock_report_menus.json

# create_bookmarks usa --target en vez de --config.
if [ "$WRITE" -eq 1 ]; then
    run 15 bookmarks python3 "$SCRIPTS/create_bookmarks.py" --target "$CONFIG" --write --revert-out "$REV/bookmarks.json"
else
    run 15 bookmarks python3 "$SCRIPTS/create_bookmarks.py" --target "$CONFIG"
fi

run_step 16 crons fix_legacy_crons.py --rev crons.json
run_step 17 reports remove_legacy_reports.py --rev legacy_reports.json
run_step 17b production_actions remove_legacy_production_actions.py --rev production_actions.json
run_step 18 expedition migrate_expedition_sent.py
run_step 19 edi_images migrate_edi_partner_images.py
run_step 20 edi_reports migrate_edi_reports.py
run_step 21 supplier_note migrate_supplier_delivery_note.py --rev supplier_delivery_note.json
run_step 22 bom_refs migrate_bom_references.py --rev bom_references.json --report-out "$RUN/bom_refs.csv"

if [ "$WRITE" -eq 1 ]; then
    PRICELISTS_CSV="$RUN/pricelists_diff_post.csv"
else
    PRICELISTS_CSV="$RUN/pricelists_diff.csv"
fi
run_step 23 pricelists check_pricelists.py --csv "$PRICELISTS_CSV"

# 24: la auditoria es solo lectura (no acepta --write).
run 24 audit_expiry python3 "$SCRIPTS/audit_product_expiry.py" --config "$CONFIG" --csv "$RUN/audit_expiry.csv"

# 25: retira el modulo privado redundante de aviso de produccion y sus dependientes.
run_step 25 redundant_modules uninstall_mrp_product_warning.py --rev redundant_modules.json

echo "FIN $(date -Is) errores=$FAILURES" >> "$OUT/runner.log"
touch "$OUT/DONE"
if [ "$FAILURES" -ne 0 ]; then
    echo "Bateria terminada con $FAILURES paso(s) con rc != 0. Revisa $OUT/status.tsv" >&2
    exit 1
fi
echo "Bateria terminada. Logs en $OUT"
