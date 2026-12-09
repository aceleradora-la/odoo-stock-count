from odoo import api, models


class ReportStockCountSheet(models.AbstractModel):
    _name = "report.stock_count.report_count_sheet"
    _description = "Hoja de conteo"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env["stock.count"].browse(docids)
        docs._check_can_print_sheet()
        return {"doc_ids": docids, "doc_model": "stock.count", "docs": docs}
