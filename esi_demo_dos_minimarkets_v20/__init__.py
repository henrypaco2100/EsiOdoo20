from . import models
from . import wizard

def post_init_hook(env):
    # Odoo >=17: post_init_hook(env)
    env['esi.retail.demo.setup'].sudo()._ensure_demo()
