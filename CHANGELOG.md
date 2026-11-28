# Changelog

## 1.0.0 – 28/11/2026

Première version.

- Investissements datés : solaire (une ou plusieurs installations, compteur propre ou commun au prorata des kWc), batteries (compteurs côté prise, un ou plusieurs additionnés, extensions datées), routeur ECS, autre ; aides, frais annuels, crédit, durée de vie, composants et garanties, dépenses et remplacements faits ou prévus.
- Gains heure par heure, au prix de chaque heure : Tarifs électricité (service `prix_passes`, corrections suivies), une entité prix, ou une grille saisie datée (Base, heures pleines / creuses). Partage sans double comptage entre solaire, batteries et routeurs ; part solaire de la charge mesurée avec Zendure 1.7.0, sinon estimée.
- Amortissement par investissement et au total : coût net, taux, date estimée (provisoire la première année), projection avec la hausse des prix et la perte de rendement.
- Prix du kWh solaire réel et prévu (LCOE, actualisé en option), coût de stockage des batteries (lu par le Chef d'orchestre ≥ 1.4.0), prix complet du kWh restitué, rendement côté prise, cycles équivalents, autoconsommation et autoproduction.
- Reconstruction du passé en tâche de fond, report d'avant Home Assistant, agrégats journaliers conservés même après une purge de l'historique, rattrapage après une coupure.
- Carte : synthèse, courbe d'amortissement, par investissement, batteries, bilan mensuel, énergie ; un bouton « i » par bloc ; français et anglais.
- Services `add_expense`, `rebuild_history`, `export_report` ; notification 3 mois avant une fin de garantie ; diagnostics sans donnée personnelle.