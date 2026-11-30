from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .redmine_client import RedmineClient


class RedmineUserKey(models.Model):
    """Stockage des clés API Redmine, accessible uniquement en sudo / par les admins.

    Chaque utilisateur ne voit et ne modifie que sa propre clé via le champ
    calculé ``res.users.redmine_api_key``.
    """

    _name = "redmine.user.key"
    _description = "Clé API Redmine d'un utilisateur"

    user_id = fields.Many2one("res.users", required=True, ondelete="cascade", index=True)
    api_key = fields.Char(required=True)

    @api.constrains("user_id")
    def _check_unique_user(self):
        for rec in self:
            if self.search_count([("user_id", "=", rec.user_id.id)]) > 1:
                raise UserError(self.env._("Un utilisateur ne peut avoir qu'une clé API Redmine."))


class ResUsers(models.Model):
    _inherit = "res.users"

    redmine_api_key = fields.Char(
        string="Clé API Redmine",
        compute="_compute_redmine_api_key",
        inverse="_inverse_redmine_api_key",
        user_writeable=True,
        help="Redmine > Mon compte > Clé d'accès API (colonne de droite).",
    )

    def _redmine_is_admin(self):
        return self.env.su or self.env.user.has_group("base.group_system")

    def _redmine_key_record(self):
        self.ensure_one()
        return self.env["redmine.user.key"].sudo().search([("user_id", "=", self.id)], limit=1)

    def _compute_redmine_api_key(self):
        is_admin = self._redmine_is_admin()
        for user in self:
            if user == self.env.user or is_admin:
                user.redmine_api_key = user._redmine_key_record().api_key
            else:
                user.redmine_api_key = False

    def _inverse_redmine_api_key(self):
        is_admin = self._redmine_is_admin()
        for user in self:
            if user != self.env.user and not is_admin:
                raise AccessError(self.env._("Vous ne pouvez modifier que votre propre clé API Redmine."))
            rec = user._redmine_key_record()
            key = (user.redmine_api_key or "").strip()
            if key and rec:
                rec.api_key = key
            elif key:
                rec.create({"user_id": user.id, "api_key": key})
            elif rec:
                rec.unlink()

    def _redmine_has_key(self):
        self.ensure_one()
        return bool(self._redmine_key_record().api_key)

    def _redmine_client(self):
        self.ensure_one()
        _ = self.env._
        base_url = self.env["ir.config_parameter"].sudo().get_param("redmine_connector.url")
        if not base_url:
            raise UserError(_("L'URL Redmine n'est pas configurée (Paramètres > Projet > Redmine)."))
        key = self._redmine_key_record().api_key
        if not key:
            raise UserError(_("Renseignez votre clé API Redmine dans Mes préférences > onglet Redmine."))
        return RedmineClient(self.env, base_url, key)

    def action_redmine_test_connection(self):
        self.ensure_one()
        user = self.env.user._redmine_client().get_current_user()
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
