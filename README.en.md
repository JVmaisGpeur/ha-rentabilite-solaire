# Solar payback

[Version française](README.md)

How much your solar installation and batteries have earned you, when they will pay for themselves, and what the kWh they produce or deliver really costs. For Home Assistant, installable through HACS.

- **Read-only**: nothing is controlled, nothing is written to any device.
- **Any brand**: meters are any Home Assistant energy entities.
- **Dated investments**: panels, then one or more batteries, a hot water router, an extension; each tracked separately and in the total.
- **The past counts**: savings are recalculated hour by hour from commissioning, using Home Assistant's long-term statistics; an older installation can carry over its earlier figures.

## Installation

1. HACS → Integrations → ⋮ → Custom repositories → `https://github.com/JVmaisGpeur/ha-rentabilite-solaire`, category Integration.
2. Install "Solar payback" (Rentabilité solaire), restart Home Assistant.
3. Settings → Devices & services → Add integration → "Solar payback".

The wizard has five screens: currency, meters (Energy dashboard meters suggested), prices (Electricity tariffs integration, a price entity or a grid), solar, batteries. Everything else is in **Configure**.

**Removal**: when you delete the integration from Home Assistant, its entities, computed history and warranty reminders are erased too. Your meters and their history are not touched. Then remove the card from your dashboards.

## How it counts

| Investment | Hourly gain |
| --- | --- |
| Solar | direct self-consumption × purchase price + export × resale price + (battery solar charge + routed energy) × resale price |
| Battery | delivered energy × purchase price − grid charge × purchase price − solar charge × resale price |
| Hot water router | routed energy × (hot water reference price − resale price) |

Payback: net cost = cost − subsidies + loan interest + expenses + annual fees. Date: last 12 months' savings extended year by year with the price rise and output loss; "provisional" during the first year. Storage cost: battery cost ÷ kWh it will deliver over its life at the current pace; it rises when the battery is little used. Wear per delivered kWh: battery cost ÷ (capacity × guaranteed cycles × efficiency), whatever the use so far (the one an energy controller can read).

## Card

<p align="center"><img src="https://raw.githubusercontent.com/JVmaisGpeur/ha-rentabilite-solaire/main/docs/apercu-carte-en.png" alt="Solar payback card. Preview with sample values" width="520"></p>

```yaml
type: custom:solar-payback-card
show_curve: true
show_investments: true
show_batteries: true
show_monthly: true
show_energy: true
```

Each block has its "i" button. French and English.

## Interface contract

Stable `translation_key`s: `savings_total`, `savings_today`, `savings_month`, `savings_year`, `net_cost`, `payback_progress`, `payback_date`, `payback_remaining` (each investment + Installation); `energy_cost_actual`, `energy_cost_lifetime` (solar); `storage_cost` and `cycle_wear` (attribute `usable_capacity`; `cycle_wear`, since 1.0.5, is the only value meant for a decision), `delivered_energy_cost`, `round_trip_efficiency`, `equivalent_cycles` (battery); `self_consumption_rate`, `self_sufficiency_rate`, `grid_price_now` (Installation).

Services: `solar_payback.add_expense`, `solar_payback.rebuild_history`, `solar_payback.export_report`.

## License

MIT