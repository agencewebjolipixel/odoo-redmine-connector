import hashlib
import logging
import re
import unicodedata

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

from .res_config_settings import DEFAULT_MODULES

_logger = logging.getLogger(__name__)

SERVER_PROTOCOLS = [
    ("sftp", "SFTP"),
    ("ssh", "SSH"),
    ("ftp", "FTP"),
    ("ftps", "FTPS"),
]

# Suffixes communs aux environnements PROD et PREPROD
ENV_SUFFIXES = [
    "site_url",
    "url",
    "user",
    "password",
    "server_protocol",
    "server_host",
    "server_port",
    "server_user",
    "server_password",
    "server_path",
]
PREPROD_EXTRA = ["basic_auth_user", "basic_auth_password"]

# Champs dont la modification déclenche la mise à jour du wiki Redmine
WIKI_FIELDS = (
    [f"prod_{s}" for s in ENV_SUFFIXES]
    + [f"preprod_{s}" for s in ENV_SUFFIXES]
    + [f"preprod_{s}" for s in PREPROD_EXTRA]
)

TODO = "_à compléter_"


def _slugify(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if not s or not s[0].isalpha():
        s = f"p-{s}".strip("-")
    return s[:90].strip("-")


def _normalize(text):
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(line.rstrip() for line in lines).strip()


def _hash(text):
    return hashlib.sha256(_normalize(text).encode()).hexdigest()


class ProjectProject(models.Model):
    _inherit = "project.project"

    # ------------------------------------------------------------------
    # Liaison Redmine
    # ------------------------------------------------------------------
    redmine_project_id = fields.Integer(string="ID projet Redmine", copy=False, index=True, tracking=True)
    redmine_identifier = fields.Char(string="Identifiant Redmine", copy=False, tracking=True)
    redmine_issues_url = fields.Char(string="URL demandes Redmine", compute="_compute_redmine_urls")
    redmine_wiki_url = fields.Char(string="URL wiki Redmine", compute="_compute_redmine_urls")

    redmine_wiki_state = fields.Selection(
        [
            ("not_synced", "Non synchronisé"),
            ("synced", "À jour"),
            ("conflict", "Contenu existant à confirmer"),
            ("error", "Erreur"),
        ],
        string="État du wiki Redmine",
        default="not_synced",
        copy=False,
    )
    redmine_wiki_message = fields.Char(string="Message wiki Redmine", copy=False)
    redmine_wiki_hash = fields.Char(copy=False)
    redmine_wiki_last_sync = fields.Datetime(string="Dernière synchro wiki", copy=False)

    # ------------------------------------------------------------------
    # Infos serveur PROD
    # ------------------------------------------------------------------
    prod_site_url = fields.Char(string="URL du site (PROD)")
    prod_url = fields.Char(string="URL back-office (PROD)")
    prod_user = fields.Char(string="Utilisateur back-office (PROD)")
    prod_password = fields.Char(string="Mot de passe back-office (PROD)")
    prod_server_protocol = fields.Selection(SERVER_PROTOCOLS, string="Protocole (PROD)")
    prod_server_host = fields.Char(string="Serveur (PROD)")
    prod_server_port = fields.Char(string="Port (PROD)")
    prod_server_user = fields.Char(string="Utilisateur SSH/FTP (PROD)")
    prod_server_password = fields.Char(string="Mot de passe SSH/FTP (PROD)")
    prod_server_path = fields.Char(string="Chemin (PROD)")

    # ------------------------------------------------------------------
    # Infos serveur PREPROD
    # ------------------------------------------------------------------
    preprod_site_url = fields.Char(string="URL du site (PREPROD)")
    preprod_url = fields.Char(string="URL back-office (PREPROD)")
    preprod_user = fields.Char(string="Utilisateur back-office (PREPROD)")
    preprod_password = fields.Char(string="Mot de passe back-office (PREPROD)")
    preprod_basic_auth_user = fields.Char(string="Basic auth utilisateur (PREPROD)")
    preprod_basic_auth_password = fields.Char(string="Basic auth mot de passe (PREPROD)")
    preprod_server_protocol = fields.Selection(SERVER_PROTOCOLS, string="Protocole (PREPROD)")
    preprod_server_host = fields.Char(string="Serveur (PREPROD)")
    preprod_server_port = fields.Char(string="Port (PREPROD)")
    preprod_server_user = fields.Char(string="Utilisateur SSH/FTP (PREPROD)")
    preprod_server_password = fields.Char(string="Mot de passe SSH/FTP (PREPROD)")
    preprod_server_path = fields.Char(string="Chemin (PREPROD)")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _redmine_param(self, key, default=False):
        return self.env["ir.config_parameter"].sudo().get_param(f"redmine_connector.{key}", default)

    def _redmine_ref(self):
        self.ensure_one()
        return self.redmine_identifier or self.redmine_project_id

    @api.depends("redmine_project_id", "redmine_identifier")
    def _compute_redmine_urls(self):
        base = (self._redmine_param("url") or "").rstrip("/")
        for project in self:
            if base and project.redmine_project_id:
                root = f"{base}/projects/{project._redmine_ref()}"
                project.redmine_issues_url = f"{root}/issues"
                project.redmine_wiki_url = f"{root}/wiki"
            else:
                project.redmine_issues_url = False
                project.redmine_wiki_url = False

    @api.constrains("redmine_project_id")
    def _check_redmine_project_unique(self):
        for project in self.filtered("redmine_project_id"):
            other = self.with_context(active_test=False).search_count(
                [("redmine_project_id", "=", project.redmine_project_id), ("id", "!=", project.id)]
            )
            if other:
                raise UserError(self.env._("Ce projet Redmine est déjà lié à un autre projet Odoo."))

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)
        ctx = self.env.context
        if (
            ctx.get("redmine_no_create")
            or ctx.get("install_mode")
            or ctx.get("import_file")
            or self._redmine_param("auto_create", "True") in (False, "False", "0", "")
            or not self._redmine_param("url")
        ):
            return projects
        for project in projects.filtered(lambda p: not p.redmine_project_id):
            if getattr(project, "is_template", False):
                continue
            if not self.env.user._redmine_has_key():
                project.message_post(body=self.env._(
                    "Projet non créé dans Redmine : aucune clé API Redmine sur votre compte."
                ))
                continue
            try:
                project._redmine_create_remote()
            except UserError as e:
                _logger.warning("Redmine project creation failed for %s: %s", project.name, e)
                project.message_post(body=self.env._("Échec de la création dans Redmine : %(err)s", err=str(e)))
        return projects

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get("redmine_no_sync") and set(vals) & set(WIKI_FIELDS):
            self.filtered("redmine_project_id")._redmine_wiki_sync()
        return res

    # ------------------------------------------------------------------
    # Création côté Redmine
    # ------------------------------------------------------------------
    def _redmine_unique_identifier(self, client):
        base = _slugify(self.name)
        candidate, i = base, 2
        while client.get_project(candidate):
            candidate = f"{base}-{i}"
            i += 1
        return candidate

    def _redmine_create_remote(self):
        self.ensure_one()
        if self.redmine_project_id:
            raise UserError(self.env._("Ce projet est déjà lié à Redmine."))
        client = self.env.user._redmine_client()
        modules = [m.strip() for m in (self._redmine_param("modules") or DEFAULT_MODULES).split(",") if m.strip()]
        values = {
            "name": self.name,
            "identifier": self._redmine_unique_identifier(client),
            "description": html2plaintext(self.description or "") if self.description else "",
            "homepage": self.prod_site_url or "",
            "is_public": False,
            "enabled_module_names": modules,
        }
        remote = client.create_project(values)
        self.with_context(redmine_no_sync=True).write({
            "redmine_project_id": remote["id"],
            "redmine_identifier": remote.get("identifier") or values["identifier"],
        })
        self.message_post(body=self.env._(
            "Projet créé dans Redmine (identifiant : %(ident)s).", ident=self.redmine_identifier
        ))
        # Wiki tout neuf : on écrit directement la page avec les champs (vides ou non).
        self._redmine_wiki_sync(force=True)

    # ------------------------------------------------------------------
    # Wiki
    # ------------------------------------------------------------------
    def _redmine_wiki_title(self):
        return self._redmine_param("wiki_page") or "Wiki"

    def _redmine_wiki_render(self):
        self.ensure_one()

        def val(value, code=False):
            if value in (False, None) or not str(value).strip():
                return TODO
            value = str(value).strip()
            if not code:
                return value
            return f"`` {value} ``" if "`" in value else f"`{value}`"

        protocols = dict(SERVER_PROTOCOLS)

        def env_block(prefix, label, basic_auth=False):
            g = lambda suffix: self[f"{prefix}_{suffix}"]  # noqa: E731
            out = [
                f"## {label}",
                "",
                f"**site :** {val(g('site_url'))}",
                f"**url :** {val(g('url'))}",
                f"**user :** {val(g('user'), True)}",
                f"**pass :** {val(g('password'), True)}",
                "",
            ]
            if basic_auth:
                out += [
                    f"### Basic auth {label}",
                    "",
                    f"**user :** {val(g('basic_auth_user'), True)}",
                    f"**pass :** {val(g('basic_auth_password'), True)}",
                    "",
                ]
            out += [
                f"### SSH / FTP {label}",
                "",
                f"**protocole :** {val(protocols.get(g('server_protocol')))}",
                f"**serveur :** {val(g('server_host'))}",
                f"**port :** {val(g('server_port'))}",
                f"**user :** {val(g('server_user'), True)}",
                f"**pass :** {val(g('server_password'), True)}",
                f"**chemin :** {val(g('server_path'), True)}",
                "",
            ]
            return out

        lines = [
            f"# {self.name} - Wiki",
            "",
            "> Infos serveur gérées depuis Odoo : toute modification faite ici "
            "sera écrasée à la prochaine mise à jour depuis Odoo.",
            "",
        ]
        lines += env_block("prod", "PROD")
        lines += env_block("preprod", "PREPROD", basic_auth=True)
        return "\n".join(lines)

    def _redmine_wiki_sync(self, force=False):
        """Pousse les infos serveur dans le wiki Redmine.

        Sans ``force`` : si la page contient déjà du contenu qui n'a pas été écrit
        par Odoo (hash différent du dernier envoi), on n'écrase pas et on passe
        l'état à ``conflict`` ; l'interface demande alors confirmation.
        """
        _ = self.env._
        title = self._redmine_wiki_title()
        for project in self.filtered("redmine_project_id"):
            project = project.with_context(redmine_no_sync=True)
            try:
                client = self.env.user._redmine_client()
                ref = project._redmine_ref()
                text = project._redmine_wiki_render()
                current = client.get_wiki_text(ref, title)
                if (
                    not force
                    and current
                    and _normalize(current)
                    and _hash(current) not in (project.redmine_wiki_hash, _hash(text))
                ):
                    project.write({
                        "redmine_wiki_state": "conflict",
                        "redmine_wiki_message": _(
                            "La page wiki « %(title)s » contient déjà des informations "
                            "non issues d'Odoo. Confirmez pour les écraser.", title=title,
                        ),
                    })
                    continue
                client.put_wiki_text(ref, title, text, _("Infos serveur mises à jour depuis Odoo"))
                # On relit la page pour stocker le hash exact conservé par Redmine.
                stored = client.get_wiki_text(ref, title)
                project.write({
                    "redmine_wiki_state": "synced",
                    "redmine_wiki_message": False,
                    "redmine_wiki_hash": _hash(stored if stored is not None else text),
                    "redmine_wiki_last_sync": fields.Datetime.now(),
                })
            except UserError as e:
                project.write({"redmine_wiki_state": "error", "redmine_wiki_message": str(e)})

    # ------------------------------------------------------------------
    # Actions (boutons)
    # ------------------------------------------------------------------
    def action_redmine_create(self):
        for project in self:
            project._redmine_create_remote()
        return True

    def action_redmine_open_link_wizard(self):
        self.ensure_one()
        return self.env["redmine.project.wizard"]._open_wizard("link", project=self)

    def action_redmine_unlink(self):
        self.with_context(redmine_no_sync=True).write({
            "redmine_project_id": False,
            "redmine_identifier": False,
            "redmine_wiki_hash": False,
            "redmine_wiki_state": "not_synced",
            "redmine_wiki_message": False,
            "redmine_wiki_last_sync": False,
        })
        return True

    def action_redmine_wiki_push(self):
        self._redmine_wiki_sync(force=False)
        return True

    def action_redmine_wiki_force_push(self):
        self._redmine_wiki_sync(force=True)
        return True

    def _redmine_open_url(self, url):
        if not url:
            raise UserError(self.env._("Ce projet n'est pas lié à Redmine ou l'URL Redmine n'est pas configurée."))
        return {"type": "ir.actions.act_url", "url": url, "target": "new"}

    def action_redmine_open_issues(self):
        self.ensure_one()
        return self._redmine_open_url(self.redmine_issues_url)

    def action_redmine_open_wiki(self):
        self.ensure_one()
        return self._redmine_open_url(self.redmine_wiki_url)

    # Boutons dans le panneau de droite de la vue « Mises à jour » du projet
    def _get_stat_buttons(self):
        buttons = super()._get_stat_buttons()
        if self.redmine_project_id:
            buttons += [
                {
                    "icon": "bug",
                    "text": self.env._("Redmine demandes"),
                    "number": "",
                    "action_type": "object",
                    "action": "action_redmine_open_issues",
                    "show": True,
                    "sequence": 90,
                },
                {
                    "icon": "book",
                    "text": self.env._("Redmine wiki"),
                    "number": "",
                    "action_type": "object",
                    "action": "action_redmine_open_wiki",
                    "show": True,
                    "sequence": 91,
                },
            ]
        return buttons
