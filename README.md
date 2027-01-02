# Rentabilité solaire

[English version](README.en.md)

Combien votre installation solaire et vos batteries vous ont rapporté, quand elles seront amorties, et combien coûte vraiment le kWh qu'elles produisent ou restituent. Pour Home Assistant, installable par HACS.

- **En lecture seule** : l'intégration ne pilote rien et n'écrit sur aucun appareil.
- **Toute marque** : les compteurs sont des entités quelconques (Enphase, SolarEdge, Fronius, Huawei, Shelly, Linky, Modbus…).
- **Investissements datés** : les panneaux, puis une ou plusieurs batteries, un routeur d'eau chaude, une extension ; chacun suivi séparément et dans le total.
- **Le passé compte** : les gains sont recalculés heure par heure depuis la mise en service, à partir des statistiques longue durée de Home Assistant, et une installation plus ancienne peut reporter ses chiffres d'avant.

## L'écosystème

Autonome, elle se sert aussi de ce que d'autres intégrations publient quand elles sont là :

- une intégration de tarifs qui fournit le service `prix_passes` : prix d'achat et de revente de chaque heure passée, corrections de prix suivies automatiquement ;
- une intégration de batteries qui publie des compteurs côté prise et la part réseau / solaire de la charge ;
- une intégration de routeur d'eau chaude qui publie l'énergie routée vers le ballon ;
- dans l'autre sens, un pilote d'énergie peut lire l'usure par kWh publiée ici (`cycle_wear`).

## Installation

1. HACS → Intégrations → menu ⋮ → Dépôts personnalisés → `https://github.com/JVmaisGpeur/ha-rentabilite-solaire`, catégorie Intégration.
2. Installez « Rentabilité solaire », redémarrez Home Assistant.
3. Paramètres → Appareils et services → Ajouter une intégration → « Rentabilité solaire ».

L'assistant compte cinq écrans : devise ; compteurs (ceux du tableau Énergie sont proposés) ; prix (une intégration de tarifs proposée d'office si elle est installée, sinon une entité prix ou une grille) ; le solaire ; vos batteries (compteurs côté prise proposés quand une intégration de batteries les publie). Le passé est ensuite calculé en tâche de fond : la carte montre une barre de progression.

Tout le reste se fait dans **Configurer** : ajouter, modifier ou retirer un investissement (solaire, batterie, routeur ECS, autre), une extension de batterie, une dépense ou un remplacement, un composant et sa garantie, les compteurs, une nouvelle grille de prix datée, les réglages avancés (hausse des prix 3 %/an, taux d'actualisation, rendement des batteries tant que l'historique est court).

**Suppression** : quand vous supprimez l'intégration de Home Assistant, ses entités, son historique calculé et ses rappels de garantie sont effacés aussi. Vos compteurs et leur historique ne sont pas touchés. Retirez ensuite la carte de vos tableaux de bord.

## Comment elle compte

Chaque kWh est valorisé au prix qu'il aurait coûté au moment où il a été utilisé (prix moyen de l'heure, pondéré par le temps), et chacun reçoit sa part, sans double comptage :

| Investissement | Gain de l'heure |
| --- | --- |
| Solaire | autoconsommation directe × prix d'achat + injection × prix de revente + (charge solaire des batteries + énergie routée) × prix de revente |
| Batterie | énergie rendue × prix d'achat − charge réseau × prix d'achat − charge solaire × prix de revente |
| Routeur ECS | énergie routée × (prix de référence de l'eau chaude − prix de revente) ; prix des heures creuses du jour par défaut |

- **Batteries** : compteurs côté prise, pertes comprises. Le gain peut être négatif. C'est la définition habituelle des économies d'une batterie : ce qu'elle a évité d'acheter, moins ce que ses recharges ont coûté.
- **Partage solaire / batterie** : 10 kWh stockés, 9 kWh rendus à 0,25 € = 2,25 € ; avec revente à 0,10 € : 1,00 € au solaire, 1,25 € à la batterie ; sans contrat : 0 € et 2,25 €.
- **Amortissement** : coût net = coût TTC − aides + intérêts du crédit + dépenses et remplacements + frais annuels cumulés. Taux = gains ÷ coût net. Date estimée : gains des 12 derniers mois prolongés année par année avec la hausse des prix et la perte de rendement ; « provisoire » la première année.
- **Prix du kWh solaire** : prévu = coût sur toute la vie ÷ production attendue de toute la vie ; réel = part du coût déjà consommée ÷ production mesurée. Exemple : 6 000 €, 4 000 kWh/an, 25 ans, −0,5 %/an → 0,064 €/kWh.
- **Coût de stockage** : coût de la batterie ÷ kWh qu'elle rendra (capacité × cycles × rendement, cycles = le plus petit de « garantis » et « mesurés par an × durée de vie »). Exemple : 2 500 €, 5 kWh, 250 cycles/an, 10 ans, 90 % → 0,22 €/kWh. Avec des extensions, la moyenne des modules pondérée par la capacité.
- **Usure par kWh restitué** : coût de la batterie (frais annuels exclus) ÷ (capacité × cycles garantis × rendement). C'est ce que coûte un kWh restitué de plus ; elle ne dépend pas de l'usage fait jusqu'ici, alors que le coût de stockage monte quand la batterie sert peu. Même exemple avec 6 000 cycles garantis : 0,09 €/kWh.
- **Prix complet du kWh restitué** : coût de stockage + coût de l'énergie chargée ÷ rendement.
- **« Estimé »** : report d'avant Home Assistant, part solaire de la charge sans capteurs de provenance (solaire tant que la production de l'heure le permet), production répartie au prorata des kWc, prix manquant remplacé par le plus proche connu, part d'une extension.

### Prix et corrections

- **Avec une intégration de tarifs** (service `prix_passes`) : chaque heure garde le prix et l'offre en vigueur à ce moment. Si une grille est corrigée avec une date passée, l'intégration de tarifs le signale et seule la période touchée est recalculée.
- **Avec une entité prix** : ses moyennes horaires enregistrées ; une correction passée n'y est pas visible.
- **Avec une grille saisie** : Base ou heures pleines / creuses avec leurs plages, datée ; ajoutez une grille à chaque changement.

## Carte

<p align="center"><img src="https://raw.githubusercontent.com/JVmaisGpeur/ha-rentabilite-solaire/main/docs/apercu-carte.png" alt="Carte Rentabilité solaire. Aperçu avec des valeurs d'exemple" width="520"></p>

Livrée avec l'intégration et chargée toute seule :

```yaml
type: custom:solar-payback-card
show_curve: true         # courbe d'amortissement
show_investments: true   # par investissement
show_batteries: true     # batteries
show_monthly: true       # bilan mensuel (12 ou 24 mois)
show_energy: true        # autoconsommation et autoproduction
```

Seule la synthèse est affichée par défaut : gains totaux, jauge d'amortissement, date estimée, prix du kWh solaire comparé au réseau. Chaque bloc a son bouton « i ». Un appui sur un investissement ouvre la page de l'intégration pour le corriger.

## Entités et services

Chaque investissement est un appareil ; l'appareil « Installation » porte les totaux.

Services :
- `solar_payback.add_expense` : dépense ou remplacement daté (prévu ou fait, sous garantie ou non) ;
- `solar_payback.rebuild_history` : recalcul du passé, depuis une date ou depuis le début ;
- `solar_payback.export_report` : récapitulatif CSV par mois dans le dossier de configuration (`solar_payback_report.csv`).

Une notification prévient 3 mois avant la fin de la garantie d'un composant. Les diagnostics téléchargeables ne contiennent ni noms ni entités.

## Contrat d'interface

Clés stables (`translation_key`), en anglais ; noms affichés traduits.

| Clé | Unité | Appareil | Contenu |
| --- | --- | --- | --- |
| `savings_total`, `savings_today`, `savings_month`, `savings_year` | € | Chacun + Installation | Gains cumulés et par période |
| `net_cost` | € | Chacun + Installation | Coût net à date |
| `payback_progress` | % | Chacun + Installation | Taux d'amortissement |
| `payback_date`, `payback_remaining` | date, ans | Chacun + Installation | Date estimée (attribut `provisional`), temps restant |
| `energy_cost_actual`, `energy_cost_lifetime` | €/kWh | Solaire | Prix du kWh produit, réel et prévu |
| `storage_cost` | €/kWh | Batterie | Coût de stockage : prix de la batterie réparti sur les kWh qu'elle rendra au rythme actuel (attribut `usable_capacity`) |
| `cycle_wear` | €/kWh | Batterie | Usure d'un kWh restitué de plus, sur les cycles garantis (attribut `usable_capacity`) ; depuis la 1.0.5 |
| `delivered_energy_cost` | €/kWh | Batterie | Prix complet du kWh restitué |
| `round_trip_efficiency` | % | Batterie | Rendement mesuré côté prise (attributs `measured`, `overestimated`) |
| `equivalent_cycles` | cycles | Batterie | Cycles équivalents depuis la mise en service |
| `self_consumption_rate`, `self_sufficiency_rate` | % | Installation | Autoconsommation et autoproduction, 12 derniers mois |
| `grid_price_now` | €/kWh | Installation | Prix d'achat utilisé en ce moment |

`cycle_wear` est la seule valeur faite pour une décision (recharger ou non) ; les autres informent, `storage_cost` compris. Chaque capteur porte en attribut `estimated`, et les capteurs d'amortissement `provisional` et la hausse des prix supposée.

## Limites connues

- Les gains sont calculés à partir des statistiques longue durée : un compteur sans `state_class` (total ou total_increasing) n'en a pas.
- Les heures en cours apparaissent quelques minutes après chaque heure pleine (12 minutes après).
- Avec plusieurs installations sur un onduleur commun, la répartition au prorata des kWc ignore l'orientation.

## Licence

MIT