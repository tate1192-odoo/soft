# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

_OLD_MODULE = "master_pdf"
_NEW_MODULE = "master_product_pdf"


def _merge_module_records(cr):
    cr.execute(
        "SELECT id, state, latest_version FROM ir_module_module WHERE name = %s",
        (_OLD_MODULE,),
    )
    old_module = cr.fetchone()
    if not old_module or old_module[1] not in ("installed", "to upgrade"):
        return False

    old_id, _old_state, old_version = old_module
    cr.execute(
        "SELECT id, state FROM ir_module_module WHERE name = %s",
        (_NEW_MODULE,),
    )
    new_module = cr.fetchone()

    if new_module:
        new_id, new_state = new_module
        if new_state == "uninstalled":
            cr.execute(
                "UPDATE ir_module_module SET state = %s, latest_version = %s "
                "WHERE id = %s",
                ("installed", old_version, new_id),
            )
        cr.execute("DELETE FROM ir_model_constraint WHERE module = %s", (old_id,))
        cr.execute("DELETE FROM ir_model_relation WHERE module = %s", (old_id,))
        cr.execute("DELETE FROM ir_module_module WHERE id = %s", (old_id,))
        cr.execute(
            "DELETE FROM ir_model_data WHERE module = 'base' "
            "AND model = 'ir.module.module' AND name = %s",
            ("module_%s" % _OLD_MODULE,),
        )
    else:
        cr.execute(
            "UPDATE ir_module_module SET name = %s WHERE id = %s",
            (_NEW_MODULE, old_id),
        )
        cr.execute(
            "UPDATE ir_model_data SET name = %s WHERE module = 'base' "
            "AND model = 'ir.module.module' AND name = %s",
            ("module_%s" % _NEW_MODULE, "module_%s" % _OLD_MODULE),
        )
    return True


def _move_xml_ids(cr):
    cr.execute(
        """
        UPDATE ir_model_data
        SET module = %s
        WHERE module = %s
          AND name NOT IN (
              SELECT name FROM ir_model_data WHERE module = %s
          )
        """,
        (_NEW_MODULE, _OLD_MODULE, _NEW_MODULE),
    )
    cr.execute(
        """
        UPDATE ir_model_data
        SET name = name || '_openupgrade_' || id,
            module = %s,
            noupdate = FALSE
        WHERE module = %s
        """,
        (_NEW_MODULE, _OLD_MODULE),
    )


def _move_report_references(cr):
    for field_name in ("report_name", "report_file"):
        cr.execute(
            "UPDATE ir_act_report_xml SET %s = replace(%s, %%s, %%s) "
            "WHERE %s LIKE %%s"
            % (field_name, field_name, field_name),
            ("master_pdf.", "master_product_pdf.", "master_pdf.%"),
        )


def pre_init_hook(env):
    """Merge the legacy ``master_pdf`` module into ``master_product_pdf``."""
    if not _merge_module_records(env.cr):
        return
    _move_xml_ids(env.cr)
    _move_report_references(env.cr)
    env.cr.execute(
        "UPDATE ir_module_module_dependency SET name = %s WHERE name = %s",
        (_NEW_MODULE, _OLD_MODULE),
    )
