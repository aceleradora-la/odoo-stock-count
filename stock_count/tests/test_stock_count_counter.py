from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, TransactionCase, tagged

from .test_stock_count_phase3 import Phase3Common

FORM_VIEW = "stock_count.stock_count_view_form"


@tagged("post_install", "-at_install")
class TestStockCountCounter(Phase3Common, TransactionCase):
    """Un usuario que solo es Contador, sin permisos de Inventario, crea, confirma, inicia
    e imprime sus recuentos. Revisar, aprobar y validar sigue siendo del supervisor."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_phase3()
        cls.CounterCount = cls.Count.with_user(cls.counter)

    def _counter_count(self, **vals):
        base = {
            "warehouse_id": self.warehouse.id,
            "location_ids": [Command.set(self.shelf.ids)],
            "user_id": self.supervisor.id,
        }
        base.update(vals)
        return self.CounterCount.create(base)

    # ------------------------------------------------------------------
    # Crear, confirmar, iniciar, imprimir
    # ------------------------------------------------------------------
    def test_counter_has_no_inventory_rights(self):
        self.assertFalse(self.counter.has_group("stock.group_stock_user"))
        self.assertFalse(self.counter.has_group("stock_count.group_stock_count_manager"))

    def test_counter_creates_confirms_and_starts_from_the_form(self):
        form = Form(self.CounterCount, view=FORM_VIEW)
        self.assertEqual(form.counter_ids.ids, self.counter.ids)
        form.user_id = self.supervisor
        form.location_ids.add(self.shelf)
        count = form.save()
        self.assertEqual(count.state, "draft")
        self.assertTrue(count.name.startswith("RC/"), count.name)
        self.assertTrue(count.can_prepare)

        count.action_confirm()
        self.assertEqual(count.state, "ready")
        self.assertEqual(len(count.line_ids), 3)

        count.action_start()
        self.assertEqual(count.state, "counting")
        screw = self._line(count.sudo(), self.screw)
        self.assertEqual(screw.qty_theoretical, 100.0)
        self.assertEqual(screw.quant_id.count_line_id, screw, "el quant quedó tomado")

    def test_supervisor_defaults_to_the_one_of_the_last_count(self):
        self.assertFalse(self.CounterCount.new({}).user_id, "sin recuentos previos, se elige")
        self._create_count()
        self.assertEqual(self.CounterCount.new({}).user_id, self.supervisor)
        self.assertEqual(
            self.Count.with_user(self.supervisor).new({}).user_id,
            self.supervisor,
            "un supervisor queda a cargo de lo que crea",
        )

    def test_confirming_needs_a_supervisor(self):
        for user in (self.env["res.users"], self.counter):
            count = self._counter_count(user_id=user.id)
            with self.assertRaises(UserError):
                count.action_confirm()
            self.assertEqual(count.state, "draft")

    def test_supervisor_is_notified_of_a_count_made_by_a_counter(self):
        count = self._counter_count()
        count.action_confirm()
        # 98 de 100: no llega al umbral de reconteo ni entra en la tolerancia
        for product, quantity in ((self.screw, 98.0), (self.roller, 40.0), (self.paint, 36.0)):
            line = self._line(count.sudo(), product)
            line.with_user(self.counter).write({"qty_counted": quantity})
        count.action_finish_count()
        self.assertEqual(count.state, "review")
        self.assertEqual(count.sudo().activity_ids.user_id, self.supervisor)
        count.with_user(self.supervisor).action_approve_all()
        self.assertEqual(count.state, "done")

    def test_saving_quantities_does_not_close_the_count(self):
        count = self._counter_count()
        count.action_confirm()
        lines = self.Line.with_user(self.counter).browse(count.sudo().line_ids.ids)
        first = lines[0]
        first.write({"qty_counted": first.sudo().qty_theoretical})
        with self.assertRaises(UserError, msg="faltan líneas"):
            count.action_finish_count()
        for line in lines[1:]:
            line.write({"qty_counted": line.sudo().qty_theoretical})
        self.assertEqual(count.state, "counting", "guardar no valida")
        self.assertTrue(count.can_finish)
        result = count.action_finish_count()
        self.assertEqual(result["params"]["type"], "success")
        self.assertEqual(count.state, "done")
        self.assertFalse(count.can_finish)

    def test_the_app_closes_only_when_finishing_the_whole_count(self):
        count = self._counter_count()
        count.action_confirm()
        Line = self.Line.with_user(self.counter)
        for line in Line.browse(count.sudo().line_ids.ids):
            line.counter_set_quantity(line.sudo().qty_theoretical)
        Line.counter_finish(count.id, self.shelf.id, True)
        self.assertEqual(count.state, "counting", "terminar una ubicación no cierra")
        result = Line.counter_finish(count.id, False, False)
        self.assertEqual(result["state"], "done")

    def test_the_supervisor_is_not_told_until_there_is_something_to_approve(self):
        count = self._counter_count()
        count.action_confirm()
        sudo = count.sudo()
        self.assertFalse(sudo.activity_ids)
        self.assertNotIn("user_notification", sudo.message_ids.mapped("message_type"))
        self.assertIn(self.supervisor.partner_id, sudo.message_partner_ids)

    def test_counter_starts_a_count_of_the_supervisor(self):
        count = self._create_count()
        as_counter = count.with_user(self.counter)
        self.assertFalse(as_counter.can_prepare)
        with self.assertRaises(UserError):
            as_counter.action_confirm()
        count.action_confirm()
        as_counter.action_start()
        self.assertEqual(count.state, "counting")

    def test_counter_out_of_the_count_cannot_start_it(self):
        count = self._create_count(counter_ids=[Command.set(self.other_counter.ids)])
        count.action_confirm()
        with self.assertRaises(AccessError):
            count.with_user(self.counter).action_start()

    def test_counter_prints_the_sheet(self):
        count = self._counter_count()
        count.action_confirm()
        count.action_start()
        html = (
            self.env["ir.actions.report"]
            .with_user(self.counter)
            ._render_qweb_html("stock_count.report_count_sheet", count.ids)[0]
            .decode()
        )
        self.assertIn("Tornillo M8", html)
        self.assertIn("Pasillo A", html)

    def test_counter_undoes_its_own_count_before_starting(self):
        count = self._counter_count()
        count.action_confirm()
        count.action_draft()
        self.assertEqual(count.state, "draft")
        self.assertFalse(count.sudo().line_ids)
        count.action_cancel()
        self.assertEqual(count.state, "cancel")

        started = self._counter_count()
        started.action_confirm()
        started.action_start()
        with self.assertRaises(UserError):
            started.action_cancel()
        self.assertEqual(started.state, "counting")

        foreign = self._create_count().with_user(self.counter)
        with self.assertRaises(UserError):
            foreign.action_cancel()

    # ------------------------------------------------------------------
    # Lo que un contador no puede
    # ------------------------------------------------------------------
    def test_counter_cannot_set_thresholds_nor_state(self):
        count = self.CounterCount.with_context(
            default_state="done", default_auto_approve_tolerance_pct=100.0
        ).create(
            {
                "warehouse_id": self.warehouse.id,
                "location_ids": [Command.set(self.shelf.ids)],
                "user_id": self.supervisor.id,
                "state": "done",
                "auto_approve_tolerance_pct": 100.0,
                "recount_threshold_pct": 99.0,
                "lock_mode": "warn",
            }
        )
        self.assertEqual(count.state, "draft")
        self.assertEqual(count.auto_approve_tolerance_pct, 1.0)
        self.assertEqual(count.recount_threshold_pct, 5.0)
        self.assertEqual(count.lock_mode, "none")
        for vals in ({"auto_approve_tolerance_pct": 100.0}, {"state": "done"}):
            with self.assertRaises(AccessError):
                count.write(vals)

    def test_counter_edits_only_its_own_drafts(self):
        count = self._counter_count()
        count.write({"location_ids": [Command.set(self.other_shelf.ids)]})
        self.assertEqual(count.location_ids, self.other_shelf)
        with self.assertRaises(AccessError):
            count.unlink()
        count.action_confirm()
        with self.assertRaises(AccessError):
            count.write({"location_ids": [Command.set(self.shelf.ids)]})
        foreign = self._create_count().with_user(self.counter)
        with self.assertRaises(AccessError):
            foreign.write({"date_planned": "2026-12-31 10:00:00"})

    def test_counter_always_stays_as_counter(self):
        count = self._counter_count(counter_ids=[Command.set(self.other_counter.ids)])
        self.assertEqual(count.counter_ids, self.counter | self.other_counter)
        count.write({"counter_ids": [Command.clear()]})
        self.assertEqual(count.counter_ids, self.counter)

    def test_counter_cannot_approve_nor_validate(self):
        count = self._counter_count()
        count.action_confirm()
        for line in self.Line.with_user(self.counter).browse(count.sudo().line_ids.ids):
            line.write({"qty_counted": 10.0})
        count.action_finish_count()
        self.assertEqual(count.state, "review")
        with self.assertRaises(UserError):
            count.action_accept_first_counts()
        with self.assertRaises(AccessError):
            count.supervisor_action(count.id, "accept_all_first")
        count.sudo().line_ids.write({"state": "approved"})
        for method in ("action_apply", "action_apply_force"):
            # AccessError es un UserError
            with self.assertRaises(UserError):
                getattr(count, method)()
        self.assertEqual(count.state, "review")
        self.assertFalse(count.sudo().move_ids)

    def test_counter_loads_quantities_in_the_count_form(self):
        """Desde el formulario las cantidades llegan como cambios del recuento."""
        count = self._create_count()
        count.action_confirm()
        screw = self._line(count, self.screw)
        as_counter = count.with_user(self.counter)
        as_counter.write({"line_ids": [Command.update(screw.id, {"qty_counted": 99.0})]})
        self.assertEqual(screw.qty_counted, 99.0)
        self.assertEqual(screw.counted_by_id, self.counter)
        for command in (
            Command.update(screw.id, {"qty_theoretical": 99.0}),
            Command.delete(screw.id),
            Command.create({"product_id": self.tape.id, "location_id": self.shelf.id}),
        ):
            with self.assertRaises(AccessError):
                as_counter.write({"line_ids": [command]})

    def test_user_without_group_has_no_access(self):
        self.other_counter.write({"group_ids": [Command.unlink(self.counter_group.id)]})
        count = self._create_count()
        count.action_confirm()
        outsider = count.with_user(self.other_counter)
        with self.assertRaises(AccessError):
            outsider.action_start()
        with self.assertRaises(AccessError):
            self.Count.with_user(self.other_counter).create(
                {"location_ids": [Command.set(self.shelf.ids)]}
            )


@tagged("post_install", "-at_install")
class TestStockCountCounterTour(Phase3Common, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_phase3()

    def test_counter_creates_and_starts_from_the_app_menu(self):
        """Con el menú de la app, sin acceso a Inventario."""
        self._create_count()  # deja el supervisor por defecto
        self.counter.password = self.counter.login
        self.start_tour("/odoo/recuentos", "stock_count_counter_creates", login=self.counter.login)
        count = self.Count.search([("create_uid", "=", self.counter.id)])
        self.assertEqual(len(count), 1)
        self.assertEqual(count.state, "counting")
        self.assertEqual(count.user_id, self.supervisor)
        self.assertEqual(count.counter_ids, self.counter)
        self.assertEqual(len(count.line_ids), 3)
