# Integrated DIY and cooking catalog

This release includes the actual generated catalog and offline artwork from the successful GitHub preparation workflow. No additional workflow or download is required for installation. Update the repository, wait for the normal Docker image to publish, then re-pull/redeploy in Portainer. Keep `/opt/acnh-tracker-data` intact.

## Audit

- 924 unique documented recipes (783 crafting, 141 cooking), including Happy Home Paradise recipes; 304 added, 620 existing recipes matched and updated.
- 353 newly downloaded crafted-item artwork files; all 924 recipes and all 1,240 collectible records have image mappings. The archive contains 1,276 image files (including alternate artwork), all decoded and checked for nonblank content. Existing image files are unchanged; exact visual identity of every image has not been independently reviewed.
- All recipes have positive material quantities and acquisition sources. Acquisition notes and unlock counts are included as supplied. The 304 new items have no verified crafted-item sell price; the recipe-card price is a separate field. Dimensions for new items are not invented.
- Three erroneous DIY entries (Spooky flooring, Spooky rug, Spooky wall) are Halloween reward items, not learnable recipes. They are removed from the recipe catalog and completion totals. Existing saved checkmarks remain in progress exports and any custom artwork is retained. No other record is removed. References: https://nookipedia.com/wiki/DIY and https://nookipedia.com/wiki/Halloween.
- Source: [Norviah/animal-crossing](https://github.com/Norviah/animal-crossing), derived from the community [Data Spreadsheet for Animal Crossing: New Horizons](https://docs.google.com/spreadsheets/d/13d_LAJPlxMa_DubPTuirkIV4DERBMXbrWQsmSh8ReK4/edit). The source checksum, generated counts and integration notes are in `bundle/diy-audit.json`. Source images are downloaded from the recipe data, not generated placeholders.

## Migration

Startup inserts missing records and image mappings without overwriting existing ownership or custom images. Version 2 corrections refresh matched recipe metadata once. The explicit retired-recipe list in the manifest removes only the three erroneous legacy catalog rows; saved ownership and image files remain intact. Critter corrections and device-local clock behavior from the previous update are unchanged.

The regular GitHub workflow verifies the full bundled manifest and artwork, exercises authenticated collection pages and persistent storage, and publishes the image only after checks succeed. The manual preparation workflow is retained for maintainers who intentionally want to refresh source data later; it is not required to deploy or use this release. Its artifact action now uses v7 (Node.js 24).

## Remaining limitations

The dataset includes the 924 documented recipes, not a guarantee of every possible future game update. Unknown crafted-item prices and dimensions are deliberately left empty. The newly downloaded images were validated structurally and mapped by source recipe ID, but not visually compared one by one with the game. Full Docker/Flask verification must run in GitHub Actions.
