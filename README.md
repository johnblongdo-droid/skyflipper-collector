# SkyFlipper collector

Runs the auction engine of SkyFlipper (a Hypixel SkyBlock flipping mod) around the clock on free
GitHub Actions runners. No game is involved. It reads only Hypixel's public, keyless API.

Each day gets a folder under `data/` with four files:

| File | What is in it |
|---|---|
| `alerts.jsonl` | Every auction flip the mod alerted. |
| `unsold.jsonl` | Alerted flips nobody bought within their usual time between sales. Includes the item's upgrades, the listing it was compared against, the volume used, and what copies sold for afterwards. |
| `missed.jsonl` | BINs bought within 2 minutes of listing, clearly under value, that the mod did **not** alert. Each has the reason: `PRE-API` (no API snapshot ever showed it), `REJECTED: <rule>` (the mod saw it and said no), or `NOT JUDGED`. |
| `summary.jsonl` | Counts every 10 minutes. |

These files are what the mod's valuation rules get tuned from.

The jar in `collector/` is built from the mod's source with `tools/gradle.sh collectorJar`.
Run it anywhere with Java 25:

    java -jar collector/skyflipper-collector.jar <minutes> <stateDir> <outDir>

Data comes from the [Hypixel API](https://api.hypixel.net) and [Coflnet](https://sky.coflnet.com),
for items the collector has no sales history for yet.
