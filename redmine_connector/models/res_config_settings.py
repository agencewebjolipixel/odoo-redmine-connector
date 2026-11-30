from odoo import fields, models

DEFAULT_MODULES = "issue_tracking,time_tracking,wiki,calendar,gantt,kanban,checklists"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    redmine_url = fields.Char(
        string="URL Redmine",
        config_parameter="redmine_connector.url",
    )
    redmine_wiki_page = fields.Char(
        string="Page wiki des infos serveur",
        config_parameter="redmine_connector.wiki_page",
        default="Wiki",
        help="Titre de la page wiki Redmine où Odoo écrit les infos serveur. "
        "« Wiki » = page d'accueil du wiki du projet.",
    )
    redmine_auto_create = fields.Boolean(
        string="Créer le projet dans Redmine à la création dans Odoo",
        config_parameter="redmine_connector.auto_create",
        default=True,
    )
    redmine_modules = fields.Char(
        string="Modules Redmine activés à la création",
        config_parameter="redmine_connector.modules",
        default=DEFAULT_MODULES,
        help="Noms techniques séparés par des virgules.",
    )
