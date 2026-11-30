from odoo import fields, models
from odoo.exceptions import UserError

from .redmine_client import RedmineClient


class ResUsers(models.Model):
    _inherit = "res.users"

    # groups=base.group_system : les autres utilisateurs ne peuvent pas lire la clé ;
    # chaque utilisateur y accède pour lui-même via SELF_READABLE/WRITEABLE_FIELDS.
    redmine_api_key = fields.Char(
        string="Clé API Redmine",
        groups="base.group_system",
        copy=False,
        help="Redmine > Mon compte > Clé d'accès API (colonne de droite).",
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ["redmine_api_key"]

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ["redmine_api_key"]

    def _redmine_has_key(self):
        self.ensure_one()
        return bool(self.sudo().redmine_api_key)

    def _redmine_client(self):
        self.ensure_one()
        _ = self.env._
        base_url = self.env["ir.config_parameter"].sudo().get_param("redmine_connector.url")
        if not base_url:
            raise UserError(_("L'URL Redmine n'est pas configurée (Paramètres > Projet > Redmine)."))
        key = self.sudo().redmine_api_key
        if not key:
            raise UserError(_("Renseignez votre clé API Redmine dans Mes préférences > onglet Redmine."))
        return RedmineClient(self.env, base_url, key)

    def action_redmine_test_connection(self):
        self.ensure_one()
        user = self._redmine_client().get_current_user()
        name = " ".join(filter(None, [user.get("firstname"), user.get("lastname")])) or user.get("login")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "title": self.env._("Connexion Redmine OK"),
                "message": self.env._("Connecté en tant que %(name)s", name=name),
            },
        }
