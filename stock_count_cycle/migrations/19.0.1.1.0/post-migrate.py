from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Las reglas dejaron de crear tareas al supervisor: se quitan las que quedaron.
    env["stock.count.rule"]._remove_generation_tasks()
