{
    "name": "Redmine Connector",
    "version": "20.0.1.0.0",
    "category": "Services/Project",
    "summary": "Liaison projets Odoo <-> Redmine : création, import, liaison, wiki infos serveur",
    "description": """
Redmine Connector
=================
* Import des projets Redmine dans Odoo
* Liaison d'un projet Odoo existant à un projet Redmine existant
* Création automatique du projet Redmine à la création d'un projet Odoo
* Infos serveur PROD / PREPROD (URL, identifiants, SSH/FTP, basic auth)
  poussées dans le wiki Redmine
* Smart buttons « Demandes » et « Wiki » vers Redmine
* Clé API Redmine propre à chaque utilisateur
""",
    "author": "joliPixel",
    "website": "https://jolipixel.fr",
    "license": "LGPL-3",
    "depends": ["project", "mail"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/ir.model.access.csv",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
        "wizard/redmine_project_wizard_views.xml",
        "views/project_project_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "redmine_connector/static/src/js/project_form_redmine.js",
        ],
    },
    "installable": True,
    "application": False,
}
