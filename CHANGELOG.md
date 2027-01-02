# Changelog

## 1.0.6 – 02/01/2027

- **Page affichée par HACS / la boutique de Home Assistant** : cette page est celle de la version installée. Elle est remise à jour, et ses images viennent désormais de la dernière version : avant une mise à jour, vous voyez la carte qui va s'installer. Aucun changement dans l'intégration, rien à nettoyer. / The page shown by HACS is the one of the installed version: it is now up to date and its images always come from the latest version. No change in the integration.

## 1.0.5 – 26/12/2026

- **Nouveau capteur « Usure par kWh restitué »** (`cycle_wear`) pour chaque batterie : coût de la batterie ÷ (capacité × cycles garantis × rendement). C'est la valeur à lire par un pilote d'énergie pour décider d'une recharge.
- **Pourquoi** : après 30 jours de mesures, le coût de stockage se calcule sur les cycles réellement faits. Une batterie qui sert peu en hiver le voyait bondir, et un pilote qui le lisait comme une usure refusait toute recharge au réseau ; la batterie servait alors encore moins. Le coût de stockage garde son calcul et reste affiché, pour information.
- **Version affichée** : la fiche des appareils montrait 1.0.2 depuis deux versions ; elle suit maintenant la version installée.
- Rien à nettoyer : aucun capteur ni réglage n'est retiré.

## 1.0.4 – 25/12/2026

- **Nettoyage à la suppression** : l'historique calculé et les rappels de garantie sont effacés avec les entités. Une mise à jour ou un redémarrage garde tout ; vos compteurs ne sont pas touchés. Aucun changement de calcul.

## 1.0.3 – 16/12/2026

- **Boutons « i »** : une seule bulle ouverte à la fois ; un second appui ou un appui ailleurs dans la carte la ferme ; chaque bouton a un libellé lu par les lecteurs d'écran.
- **Textes neutres** : la carte et le README ne nomment plus d'autre intégration ; ils parlent d'« une intégration de tarifs », « une intégration de batteries » ou « un pilote d'énergie ». Aucun changement de calcul.

## 1.0.2 – 13/12/2026

- « Chef d'orchestre énergie » s'appelle maintenant **SEE – Superviseur d'énergie électrique** : textes de la carte et du README mis à jour. Aucun changement de calcul.

## 1.0.1 – 28/11/2026

- **Correction** : l'historique d'un investissement commence au premier jour où ses compteurs ont vraiment bougé, et non à sa date de mise en service. Avec des compteurs de batterie récents (remis à zéro, ou installés après la batterie), le coût de stockage sortait énorme (cycles par an mesurés sur toute la vie de la batterie) et aucune date d'amortissement n'était donnée. Les cycles par an se mesurent maintenant sur la période réellement enregistrée (au moins 30 jours, sinon les cycles garantis), et la date reste « provisoire » tant que l'historique fait moins d'un an.

## 1.0.0 – 28/11/2026

Première version.

- Investissements datés : solaire (une ou plusieurs installations, compteur propre ou commun au prorata des kWc), batteries (compteurs côté prise, un ou plusieurs additionnés, extensions datées), routeur ECS, autre ; aides, frais annuels, crédit, durée de vie, composants et garanties, dépenses et remplacements faits ou prévus.
- Gains heure par heure, au prix de chaque heure : Tarifs électricité (service `prix_passes`, corrections suivies), une entité prix, ou une grille saisie datée (Base, heures pleines / creuses). Partage sans double comptage entre solaire, batteries et routeurs ; part solaire de la charge mesurée avec Zendure 1.7.0, sinon estimée.
- Amortissement par investissement et au total : coût net, taux, date estimée (provisoire la première année), projection avec la hausse des prix et la perte de rendement.
- Prix du kWh solaire réel et prévu (LCOE, actualisé en option), coût de stockage des batteries (lu par le Chef d'orchestre ≥ 1.4.0), prix complet du kWh restitué, rendement côté prise, cycles équivalents, autoconsommation et autoproduction.
- Reconstruction du passé en tâche de fond, report d'avant Home Assistant, agrégats journaliers conservés même après une purge de l'historique, rattrapage après une coupure.
- Carte : synthèse, courbe d'amortissement, par investissement, batteries, bilan mensuel, énergie ; un bouton « i » par bloc ; français et anglais.
- Services `add_expense`, `rebuild_history`, `export_report` ; notification 3 mois avant une fin de garantie ; diagnostics sans donnée personnelle.