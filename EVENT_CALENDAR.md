# Event calendar update

The previous page had only Bunny Day and a Nature Day placeholder. The replacement includes 22 island event types (including preparations and aftermath), eight seasonal crafting periods, and 44 Nook Shopping event types. Repeated contests and fireworks have a separate card for each occurrence. Cross-year seasons appear in both applicable years without duplicate cards within a year.

## Behavior

- Year, month, event group, and current/upcoming/all dates filters. The default is current and upcoming in the current local calendar year. Select next year to see the following year's schedule.
- The same device clock and optional IANA timezone override as the collection pages are used. The clock readout shows the effective zone and local date/time. Browser date changes update event badges and visibility. Server-rendered dates provide the no-JavaScript fallback.
- Current means the inclusive date window, **not** confirmation that the host NPC is presently active. Where verified, event hours are shown separately. In-game days can begin at 5 AM; badges use civil calendar dates. The tracker does not connect to the Switch, infer time travel, check island unlocks or handle individual villager birthdays/visitors.
- Island hemisphere controls seasonal materials, solstices and Bug-Off dates. Nook Shopping offers are otherwise global. Gregorian movable holidays use recurring rules. Lunar dates are verified for 2026–2031; seven lunar shopping occasions are omitted with a visible notice outside that range. Event schedules describe modern recurring game events, not historical version-specific schedules.
- Nature Day's 2020 activity no longer recurs; the current April 15–22 shopping window is included. The old URL redirects to that entry.
- Seasonal recipe pages match exact `season_event` tags from the bundled 924-recipe dataset. Existing item artwork, collection checkmarks and recipe cards are reused. Material totals reflect one craft of every listed recipe, not the user's inventory. Non-DIY event rewards and shopping goods are described but do not have their own artwork or checkmarks in this release.
- No catalog replacement, database schema change, or new network dependency. The bundled catalog and artwork are unchanged from Complete DIY Edition.

## Calendar references

- https://nookipedia.com/wiki/Event/New_Horizons — recurring island events
- https://nookipedia.com/wiki/Nook_Shopping_seasonal_event — 44 seasonal shopping occasions and recurrence notes
- https://nookipedia.com/wiki/Module:Event/Data/NH — year-specific lunar dates and recurring dates
- https://nookipedia.com/wiki/Hemisphere — hemisphere and seasonal recipe windows
- https://nookipedia.com/wiki/Bunny_Day — current one-week preparation period
- https://nookipedia.com/wiki/Festivale — Shrove Monday
- https://nookipedia.com/wiki/Nook_Friday — fourth Friday through November 30
- https://nookipedia.com/wiki/Festive_Season — December 15–January 6

## Verification

74 Python tests passed, 28 skipped due to missing Flask/Werkzeug. Jinja calendar and recipe templates rendered with standalone Jinja fixtures. JavaScript clock and offline regressions passed, including calendar date boundaries and Central Time. Bundled artwork verifier passed for all 1,240 collectible mappings and 1,276 images. Authenticated event routes and recipe pages are included in the CI smoke test. Live Flask/Docker/Portainer behavior and full visual browser testing are not verified in this environment.
