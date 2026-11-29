"""Regression tests for the optional order-date editing of ``master_product_sale``.

Pins the behaviour the feature promises:

* a confirmed (state='sale') order date may only change for users holding the
  edit-order-date group — for the string payload the web client sends AND for
  datetime values scripts use (the module this one replaces compared a string
  to a datetime and only worked by accident);
* confirmation itself writes ``state='sale'`` and ``date_order`` in one call,
  so it must keep working for a user WITHOUT the group;
* the Sales settings toggle grants the group to every internal user and turns
  the feature off again when unticked;
* the form's Order Date field carries the readonly modifier driven by the
  computed flag.
"""

from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

EDIT_ORDER_DATE_GROUP = "master_product_sale.group_master_sale_edit_order_date"


@tagged("post_install", "-at_install")
class TestSoftSaleOrderDate(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Master Sale Customer"}
        )
        cls.salesman = cls._make_user("master_sale_salesman")
        cls.privileged = cls._make_user("master_sale_privileged", with_group=True)

    @classmethod
    def _make_user(cls, login, with_group=False):
        groups = [cls.env.ref("sales_team.group_sale_salesman").id]
        if with_group:
            groups.append(cls.env.ref(EDIT_ORDER_DATE_GROUP).id)
        return (
            cls.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": login,
                    "login": login,
                    "password": login,
                    "group_ids": [(6, 0, groups)],
                }
            )
        )

    def _order(self, user, state="sale"):
        order = (
            self.env["sale.order"]
            .with_user(user)
            .create(
                {
                    "partner_id": self.partner.id,
                    "user_id": user.id,
                }
            )
        )
        if state == "sale":
            order.action_confirm()
        return order

    def test_01_confirmed_order_date_is_locked_for_plain_user(self):
        """A user without the group cannot change a confirmed order's date."""
        order = self._order(self.salesman)
        original_date = order.date_order

        # The web client sends a string; scripts send a datetime object.
        # Both must be refused.
        for new_value in (
            fields.Datetime.to_string(fields.Datetime.now() - timedelta(days=1)),
            fields.Datetime.now() - timedelta(days=1),
        ):
            with self.assertRaises(UserError):
                order.with_user(self.salesman).write({"date_order": new_value})

        order.invalidate_recordset(["date_order"])
        self.assertEqual(order.date_order, original_date)

    def test_02_privileged_user_can_change_confirmed_order_date(self):
        order = self._order(self.privileged)
        new_date = fields.Datetime.now() - timedelta(days=2)

        order.with_user(self.privileged).write({"date_order": new_date})

        order.invalidate_recordset(["date_order"])
        self.assertEqual(order.date_order, new_date)

    def test_03_confirmation_still_works_without_the_group(self):
        """Confirming writes date_order together with state: never blocked."""
        order = self._order(self.salesman, state="draft")
        order.with_user(self.salesman).action_confirm()

        self.assertEqual(order.state, "sale")
        self.assertTrue(order.date_order)

    def test_04_draft_order_date_is_free_for_everyone(self):
        order = self._order(self.salesman, state="draft")
        new_date = fields.Datetime.now() - timedelta(hours=3)

        order.with_user(self.salesman).write({"date_order": new_date})

        order.invalidate_recordset(["date_order"])
        self.assertEqual(order.date_order, new_date)

    def test_05_other_fields_stay_writable_on_confirmed_orders(self):
        order = self._order(self.salesman)

        order.with_user(self.salesman).write({"client_order_ref": "REF-1"})

        self.assertEqual(order.client_order_ref, "REF-1")

    def test_06_settings_toggle_grants_and_revokes_the_group(self):
        """The Sales setting drives membership for every internal user."""
        settings = self.env["res.config.settings"].create(
            {"group_master_sale_edit_order_date": True}
        )
        settings.execute()
        self.env.invalidate_all()
        self.assertTrue(
            self.salesman.has_group(EDIT_ORDER_DATE_GROUP),
            "ticking the setting must grant the group to internal users",
        )

        settings = self.env["res.config.settings"].create(
            {"group_master_sale_edit_order_date": False}
        )
        settings.execute()
        self.env.invalidate_all()
        self.assertFalse(
            self.salesman.has_group(EDIT_ORDER_DATE_GROUP),
            "unticking the setting must take the group away again",
        )

    def test_07_computed_flag_follows_the_user(self):
        order = self._order(self.salesman, state="draft")

        self.assertFalse(order.with_user(self.salesman).master_sale_can_edit_order_date)
        self.assertTrue(
            order.with_user(self.privileged).master_sale_can_edit_order_date
        )

    def test_08_form_modifier_is_in_place(self):
        """The Order Date field's readonly modifier is driven by the flag."""
        inherit_arch = str(
            self.env.ref("master_product_sale.view_master_sale_order_form").arch
        )
        self.assertIn("master_sale_can_edit_order_date", inherit_arch)
        self.assertIn('name="readonly"', inherit_arch)

        # ... and the resolved form carries the modifier on the SECOND
        # date_order field (the Order Date one), not on the quotation date.
        resolved = str(
            self.env["sale.order"]
            .get_views([(self.env.ref("sale.view_order_form").id, "form")])[
                "views"
            ]["form"]["arch"]
        )
        self.assertIn(
            "not master_sale_can_edit_order_date", resolved
        )
