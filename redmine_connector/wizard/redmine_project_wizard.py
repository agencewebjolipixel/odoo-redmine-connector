from odoo import api, fields, models
from odoo.fields import Command
from odoo.exceptions import UserError
from odoo.tools import plaintext2html


def _key(name):
    return (name or "").strip().lower()


class RedmineProjectWizard(models.TransientModel):
    _name = "redmine.project.wizard"
    _description = "Import / liaison de projets Redmine"

    mode = fields.Selection([("import", "Importer"), ("link", "Lier")], required=True, default="import")
    project_id = fields.Many2one("project.project", string="Projet Odoo")
    line_ids = fields.One2many("redmine.project.choice", "wizard_id", string="Projets Redmine")
    choice_id = fields.Many2one(
        "redmine.project.choice",
        string="Projet Redmine",
        domain="[('wizard_id', '=', id), ('linked_project_id', '=', False)]",
    )

    @api.model
    def _open_wizard(self, mode, project=None):
        client = self.env.user._redmine_client()
        remote_projects = client.list_projects()

        Project = self.env["project.project"].with_context(active_test=False)
        linked = {p.redmine_project_id: p for p in Project.search([("redmine_project_id", ">", 0)])}
        unlinked_by_name = {}
        for p in Project.search(["|", ("redmine_project_id", "=", False), ("redmine_project_id", "=", 0)]):
            unlinked_by_name.setdefault(_key(p.name), p)

        lines = []
        for r in sorted(remote_projects, key=lambda r: _key(r.get("name"))):
            linked_project = linked.get(r["id"])
            match = False if linked_project else unlinked_by_name.get(_key(r.get("name")))
            lines.append(Command.create({
                "redmine_id": r["id"],
                "name": r.get("name"),
                "identifier": r.get("identifier"),
                "description": r.get("description") or "",
                "homepage": r.get("homepage") or "",
                "parent_name": (r.get("parent") or {}).get("name"),
                "linked_project_id": linked_project.id if linked_project else False,
                "match_project_id": match.id if match else False,
            }))

        wizard = self.create({
            "mode": mode,
            "project_id": project.id if project else False,
            "line_ids": lines,
        })
        if mode == "link" and project:
            same = wizard.line_ids.filtered(
                lambda l: not l.linked_project_id and _key(l.name) == _key(project.name)
            )[:1]
            wizard.choice_id = same
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Importer depuis Redmine") if mode == "import" else self.env._("Lier à un projet Redmine"),
            "res_model": self._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def action_open_import(self):
        return self._open_wizard("import")

    def action_select_all(self):
        self.line_ids.filtered(lambda l: not l.linked_project_id).selected = True
        return self._reopen()

    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_import(self):
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.selected and not l.linked_project_id)
        if not lines:
            raise UserError(self.env._("Sélectionnez au moins un projet Redmine non encore lié."))
        Project = self.env["project.project"].with_context(redmine_no_create=True, redmine_no_sync=True)
        projects = Project.browse()
        for line in lines:
            if line.match_project_id and not line.match_project_id.redmine_project_id:
                line.match_project_id.with_context(redmine_no_sync=True).write(line._link_vals())
                projects |= line.match_project_id
            else:
                vals = line._link_vals()
                vals.update({
                    "name": line.name,
                    "description": plaintext2html(line.description) if line.description else False,
                    "prod_site_url": line.homepage or False,
                })
                projects |= Project.create(vals)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Projets importés depuis Redmine"),
            "res_model": "project.project",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", projects.ids)],
            "target": "current",
        }

    def action_link(self):
        self.ensure_one()
        if not self.project_id or not self.choice_id:
            raise UserError(self.env._("Choisissez le projet Redmine à lier."))
        vals = self.choice_id._link_vals()
        if not self.project_id.prod_site_url and self.choice_id.homepage:
            vals["prod_site_url"] = self.choice_id.homepage
        self.project_id.with_context(redmine_no_sync=True).write(vals)
        self.project_id.message_post(body=self.env._(
            "Projet lié au projet Redmine « %(name)s » (%(ident)s).",
            name=self.choice_id.name, ident=self.choice_id.identifier,
        ))
        return {"type": "ir.actions.act_window_close"}


class RedmineProjectChoice(models.TransientModel):
    _name = "redmine.project.choice"
    _description = "Projet Redmine (choix)"
    _order = "name"

    wizard_id = fields.Many2one("redmine.project.wizard", required=True, ondelete="cascade")
    selected = fields.Boolean(string="Importer")
    redmine_id = fields.Integer(string="ID Redmine", required=True)
    name = fields.Char(string="Nom", required=True)
    identifier = fields.Char(string="Identifiant")
    description = fields.Text()
    homepage = fields.Char(string="Site")
    parent_name = fields.Char(string="Projet parent")
    linked_project_id = fields.Many2one("project.project", string="Déjà lié à")
    match_project_id = fields.Many2one(
        "project.project",
        string="Projet Odoo du même nom",
        help="À l'import, ce projet Odoo existant sera lié au lieu d'en créer un nouveau.",
    )

    @api.depends("name", "identifier")
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.name} ({line.identifier})" if line.identifier else line.name

    def _link_vals(self):
        self.ensure_one()
        return {
            "redmine_project_id": self.redmine_id,
            "redmine_identifier": self.identifier,
            "redmine_wiki_state": "not_synced",
            "redmine_wiki_hash": False,
            "redmine_wiki_message": False,
        }
