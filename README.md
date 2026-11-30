# odoo-redmine-connector

Module Odoo **`redmine_connector`** (Odoo 20.0) : fait le lien entre les projets Odoo et Redmine.

## Fonctionnalités

| Besoin | Où |
|---|---|
| Importer les projets Redmine | Projet > Configuration > **Importer depuis Redmine** (managers). Un projet Odoo du même nom est **lié** au lieu d'être dupliqué. |
| Lier un projet Odoo existant à un projet Redmine existant | Fiche projet > onglet **Redmine** > *Lier à un projet Redmine existant* |
| Créer dans Redmine à la création dans Odoo | Automatique (désactivable dans les Paramètres). Identifiant généré depuis le nom (`Mon Client` → `mon-client`, suffixe `-2` si pris). Bouton *Créer dans Redmine* sinon. |
| Infos serveur PROD / PREPROD | Fiche projet > onglet **Serveurs** : serveur, URL back-office, user/pass, basic auth (PREPROD), SSH/FTP (serveur, user/pass). |
| Wiki Redmine | À chaque enregistrement des infos serveur, la page wiki (par défaut la page d'accueil `Wiki`) est réécrite. Les champs vides restent vides (identifiants en ``` `` ``` prêts à remplir). Si la page contient déjà du contenu **non écrit par Odoo**, une fenêtre demande confirmation avant d'écraser. |
| Smart buttons | **Redmine Demandes** et **Redmine Wiki** sur la fiche projet (et dans le panneau du tableau de bord projet), vers `/projects/<identifiant>/issues` et `/wiki`. |

## Configuration

1. **Paramètres > Projet > Redmine** : URL Redmine, page wiki, création auto, modules activés.
2. Chaque utilisateur : **Mes préférences > onglet Redmine** > coller sa clé API (Redmine > Mon compte > Clé d'accès API) > *Tester la connexion*.
   Toutes les actions Redmine sont faites avec la clé de l'utilisateur connecté.

## Installation sur Odoo.sh

1. Créer un repo GitHub (privé) et pousser ce dossier : le module `redmine_connector/` doit être **à la racine** du repo.
2. Dans le repo Odoo.sh :
   ```bash
   git submodule add -b main git@github.com:<org>/odoo-redmine-connector.git odoo-redmine-connector
   git commit -m "chore: add redmine connector submodule"
   git push
   ```
3. Repo privé : Odoo.sh > Settings > **Submodules** > ajouter l'URL du repo et copier la *deploy key* dans GitHub (repo > Settings > Deploy keys).
4. Sur la branche de staging : Apps > Mettre à jour la liste > installer **Redmine Connector**.

## Notes

- Comportement du wiki : la page entière est gérée par Odoo (le contenu manuel est écrasé après confirmation).
- Les identifiants sont stockés en clair dans Odoo (comme dans le wiki Redmine) ; ils sont visibles par les utilisateurs du module Projet.
- Les erreurs Redmine ne bloquent jamais l'enregistrement : un bandeau rouge s'affiche sur le projet avec un bouton *Réessayer*.
