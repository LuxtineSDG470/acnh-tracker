# Catalog and device clock update

## Scope and sources
All 939 bundled entries were structurally inspected. Catch requirements for all 80 fish, 80 bugs, and 40 sea creatures were checked against Nookipedia's New Horizons lists. These are lifetime total catches in the corresponding category, not unique donated species. Added missing fish/bug requirements, bug weather and location details, coelacanth rain requirement, seasonal hours for char and cherry salmon, ribbon eel months, two fish shadow sizes and two fish sell prices. All 200 critter schedules were checked for valid windows and north/south month rotation; individual calendar months and every descriptive field were not independently source-verified. Filled five empty DIY material lists and missing golden-tool acquisition details. The 73 fossil and 43 art entries were counted; this is not an exhaustive factual verification of each item.

Sources:
- https://nookipedia.com/wiki/Fish/New_Horizons
- https://nookipedia.com/wiki/Bug/New_Horizons
- https://nookipedia.com/wiki/Sea_creature/New_Horizons
- https://nookipedia.com/wiki/DIY_recipes
- https://animalcrossingworld.com/guides/new-horizons/fish-list-with-availability-sell-prices/
- https://www.pockettactics.com/animal-crossing-new-horizons/fish

Remaining gaps: 623 bundled DIY recipes, versus the documented 783 DIY and 141 cooking recipes; 157 bundled DIY entries still lack source details and 52 lack artwork mappings. These have not been filled with guesses. Catalog completion and individual factual checks remain separate work.

## Clock behavior
Blank profile time zone = follow browser/OS zone automatically. Existing manual overrides remain; clear and save to switch to automatic. Browser uses its own clock, zone and DST rules, updates badges and clock readout every second, and sends a zone cookie and short-lived current-month cookie for server-rendered calendar filters. The automatic month follows the device; explicit month filters remain selected. The server uses the detected zone for checklist dates and fallback rendering; if JavaScript or cookies are unavailable, server time is the fallback. Availability means the island hemisphere's current month and time window match, including overnight and seasonal hours. It does not read actual Switch time, weather, lifetime catch totals or other game state. A manual zone override changes the zone applied to the device instant, not the Switch clock.

## Existing data
A versioned, one-time catalog correction applies targeted fields to existing records during seed/install. Price corrections apply only when the prior bundled price still matches. Ownership, account information and artwork are preserved. Back up before updating; older restored backups receive corrections at the next startup. Earlier filter drawer and reliability fixes are included.

## Verification
88 Python tests discovered, 61 passed and 27 skipped because Flask is not installed in the test environment. JavaScript clock and offline checks and the bundled artwork validator pass. Chromium filter drawer tests and simulated CST/CDT clock tests passed (cookie storage simulated because sandbox navigation is blocked). No live Flask or Portainer deployment tested.
