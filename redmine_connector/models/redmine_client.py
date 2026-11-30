"""Petit client REST pour l'API Redmine (JSON, authentification par clé API)."""

import logging
from urllib.parse import quote

import requests

from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

TIMEOUT = 20
PAGE_SIZE = 100


class RedmineClient:
    def __init__(self, env, base_url, api_key):
        self.env = env
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key

    # ------------------------------------------------------------------
    # Bas niveau
    # ------------------------------------------------------------------
    def _request(self, method, path, payload=None, params=None, allow_404=False):
        _ = self.env._
        url = f"{self.base_url}{path}"
        headers = {
            "X-Redmine-API-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        try:
            resp = requests.request(
                method, url, json=payload, params=params, headers=headers, timeout=TIMEOUT
            )
        except requests.RequestException as e:
            _logger.warning("Redmine %s %s failed: %s", method, path, e)
            raise UserError(_("Impossible de joindre Redmine (%(url)s) : %(err)s", url=self.base_url, err=e)) from e

        code = resp.status_code
        if code == 404 and allow_404:
            return None
        if code == 401:
            raise UserError(_("Clé API Redmine invalide. Vérifiez-la dans Mes préférences > Redmine."))
        if code == 403:
            raise UserError(_("Redmine refuse l'accès (%(method)s %(path)s) : droits insuffisants pour votre compte.", method=method, path=path))
        if code == 422:
            try:
                errors = ", ".join(resp.json().get("errors", []))
            except ValueError:
                errors = resp.text[:300]
            raise UserError(_("Redmine a refusé la requête : %(errors)s", errors=errors))
        if code >= 400:
            raise UserError(_("Redmine a répondu %(code)s sur %(method)s %(path)s", code=code, method=method, path=path))
        if not resp.content or not resp.content.strip():
            return {}
        try:
            return resp.json()
        except ValueError:
            return {}

    # ------------------------------------------------------------------
    # Utilisateur
    # ------------------------------------------------------------------
    def get_current_user(self):
        return self._request("GET", "/users/current.json").get("user", {})

    # ------------------------------------------------------------------
    # Projets
    # ------------------------------------------------------------------
    def list_projects(self):
        projects, offset = [], 0
        while True:
            data = self._request("GET", "/projects.json", params={"limit": PAGE_SIZE, "offset": offset})
            batch = data.get("projects", [])
            projects.extend(batch)
            offset += len(batch)
            if not batch or offset >= data.get("total_count", 0):
                return projects

    def get_project(self, ref):
        data = self._request("GET", f"/projects/{quote(str(ref))}.json", allow_404=True)
        return data and data.get("project")

    def create_project(self, values):
        return self._request("POST", "/projects.json", payload={"project": values}).get("project", {})

    # ------------------------------------------------------------------
    # Wiki
    # ------------------------------------------------------------------
    def _wiki_path(self, project_ref, title):
        return f"/projects/{quote(str(project_ref))}/wiki/{quote(title)}.json"

    def get_wiki_text(self, project_ref, title):
        """Texte de la page wiki, ou None si elle n'existe pas."""
        data = self._request("GET", self._wiki_path(project_ref, title), allow_404=True)
        if data is None:
            return None
        return (data.get("wiki_page") or {}).get("text") or ""

    def put_wiki_text(self, project_ref, title, text, comment=""):
        self._request(
            "PUT",
            self._wiki_path(project_ref, title),
            payload={"wiki_page": {"text": text, "comments": comment}},
        )
