from django.db import migrations


FORWARD_SQL = """
CREATE OR REPLACE FUNCTION fn_bitacora_append_only()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'RN12: BitacoraOperacion es inmutable (append-only). Operación % no permitida.', TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_bitacora_append_only ON bitacora_bitacoraoperacion;

CREATE TRIGGER trg_bitacora_append_only
BEFORE UPDATE OR DELETE ON bitacora_bitacoraoperacion
FOR EACH ROW
EXECUTE FUNCTION fn_bitacora_append_only();

REVOKE UPDATE, DELETE, TRUNCATE ON bitacora_bitacoraoperacion FROM PUBLIC;
"""

REVERSE_SQL = """
DROP TRIGGER IF EXISTS trg_bitacora_append_only ON bitacora_bitacoraoperacion;
DROP FUNCTION IF EXISTS fn_bitacora_append_only();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("bitacora", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
    ]
