from odoo import api, models


class AccountAccount(models.Model):
    _inherit = 'account.account'

    @api.depends('code', 'name')
    @api.depends_context('formatted_display_name', 'company', 'uid')
    def _compute_display_name(self):
        # Use the native compact label also for formatted many2one selectors.
        # Preserve native code visibility and company-specific account codes.
        compact = self.with_context(formatted_display_name=False)
        super(AccountAccount, compact)._compute_display_name()
        for account, label in zip(self, compact):
            account.display_name = label.display_name
