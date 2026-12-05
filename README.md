# SkyFlipper collector

Runs the auction engine of SkyFlipper (a Hypixel SkyBlock flipping mod) around the clock on free
GitHub Actions runners. No game is involved. It reads only Hypixel's public, keyless API.

Each day gets a folder under `data/` with four files:

| File | What is in it |
|---|---|
| `alerts.jsonl` | Every auction flip the mod alerted. |
| `unsold.jsonl` | Alerted flips nobody bought within their usual time between sales. Includes the item's upgrades, the listing it was compared against, the volume used, and what copies sold for afterwards. |
| `missed.jsonl` | BINs bought within 2 minutes of listing, clearly under value, that the mod did **not** alert, with the reason: `REJECTED: <rule>`, `BETWEEN SNAPSHOTS` (listed and bought before the next API snapshot), `UNKNOWN` (this collector skipped a snapshot) or `NOT JUDGED`. Rows from 3 Dec 2026 labelled `PRE-API` mix the `BETWEEN SNAPSHOTS` and `UNKNOWN` kinds, so don't read them as proof of faster-than-API buying. |
| `summary.jsonl` | Counts every 10 minutes. |

[`flippers/`](flippers/README.md) lists the accounts that buy these items most, how quickly, and
what they resell them for.

These files are what the mod's valuation rules get tuned from.

The [`supply`](../../tree/supply) branch holds one file, `supply.txt`, replaced after every 50-minute
chunk: the competition over the last 3 days. For each item and 5% price bucket it lists how many copies
were listed there (seen within 15 minutes of going up), and how many of them sold within 12 and 24
hours. A listing only counts once its 12 or 24 hours have passed. The mod downloads it so a fresh install knows at once how quickly copies sell at each price. The
first line is when it was written, then `KEY bucket listed12 sold12 listed24 sold24`, where bucket `b`
covers prices from 1.05^b to 1.05^(b+1).

The jar in `collector/` is built from the mod's source with `tools/gradle.sh collectorJar`.
Run it anywhere with Java 25:

    java -jar collector/skyflipper-collector.jar <minutes> <stateDir> <outDir>

Data comes from the [Hypixel API](https://api.hypixel.net) and [Coflnet](https://sky.coflnet.com),
for items the collector has no sales history for yet.
