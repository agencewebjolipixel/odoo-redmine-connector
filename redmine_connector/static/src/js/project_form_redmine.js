/** @odoo-module **/
/**
 * Après l'enregistrement d'un projet dont les infos serveur ont changé :
 * si le serveur signale que le wiki Redmine contient déjà du contenu non issu
 * d'Odoo (état « conflict »), on demande confirmation avant de l'écraser.
 * Si ce patch ne se charge pas, le bandeau + bouton « Écraser » du formulaire
 * restent disponibles comme solution de repli.
 */
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";

const SERVER_FIELD = /^(prod|preprod)_/;

patch(FormController.prototype, {
    async onRecordSaved(record, changes) {
        const result = await super.onRecordSaved(...arguments);
        const serverInfoChanged = Object.keys(changes || {}).some((f) => SERVER_FIELD.test(f));
        if (
            record.resModel === "project.project" &&
            serverInfoChanged &&
            record.data.redmine_wiki_state === "conflict"
        ) {
            this.env.services.dialog.add(ConfirmationDialog, {
                title: _t("Wiki Redmine déjà renseigné"),
                body: _t(
                    "La page wiki Redmine de ce projet contient déjà des informations qui n'ont pas été écrites par Odoo.\n\nVoulez-vous les écraser avec les infos serveur saisies dans Odoo ?"
                ),
                confirmLabel: _t("Écraser le wiki"),
                cancelLabel: _t("Garder le wiki actuel"),
                confirm: async () => {
                    await this.env.services.orm.call("project.project", "action_redmine_wiki_force_push", [
                        [record.resId],
                    ]);
                    await record.load();
                },
                cancel: () => {},
            });
        }
        return result;
    },
});
