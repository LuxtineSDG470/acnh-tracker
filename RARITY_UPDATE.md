# Seasonal catch priorities and rarity data

The first three recommendations per creature category use the following priority groups:

1. Seasonal, available now.
2. Seasonal, later today.
3. Seasonal, hours ended today.
4. Year-round, available now.
5. Year-round, later today.
6. Year-round, hours ended today.

Within each group, fewest consecutive months remaining, then highest rarity, then name. All candidates must be uncollected and in season. This deliberately prioritizes limited seasonal opportunities over year-round ones. Hours-ended entries are reminders, not a claim that another window opens today. Schedule and time zone behavior is unchanged.

## Rarity source and interpretation

All 80 fish, 80 insects and 40 sea creatures have been matched by name to the three-star ratings in Animal Crossing World's New Horizons guide (retrieved December 5, 2026). One, two and three stars are represented as Common, Uncommon and Rare, respectively. These are **community guide estimates**, not Nintendo-defined tiers or exact spawn probabilities. Different guides may classify creatures differently; actual encounter rates vary with conditions. No ratings were inferred from price, speed or unlock threshold. The previous six-tier labels are replaced on the bundled creatures; the ranking still understands legacy labels for custom/imported records. Each patched record contains a source URL.

- Fish: https://animalcrossingworld.com/guides/new-horizons/fish-list-with-availability-sell-prices/
- Insects: https://animalcrossingworld.com/guides/new-horizons/bugs-list-with-availability-sell-prices/
- Sea creatures: https://animalcrossingworld.com/guides/new-horizons/sea-creatures-how-to-catch-them/

The catalog and a one-time version 3 rarity correction file are bundled. Startup applies only rarity and rarity_source metadata fields, preserving other metadata, collection checkmarks, names, prices, custom artwork and dashboard preferences. Custom records not matching the bundled names are not changed. No external data download is needed at runtime.
