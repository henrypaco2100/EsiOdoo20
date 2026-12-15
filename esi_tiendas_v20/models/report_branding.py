from odoo import models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def _esi_report_matrix(self):
        """Branding only: no document company, accounts or tax data are changed."""
        self.ensure_one()
        company = self.sudo()
        while company.parent_id:
            company = company.parent_id
        return company
