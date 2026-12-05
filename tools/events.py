"""How SkyBlock prices move with each mayor and event, and what is spiking or falling this week.

usage: python3 tools/events.py <sales.json> <out.json> [bazaar items] [auction items]

For every item, compares its price just before, during and after each past term of each mayor, and
keeps the moves that repeated in at least 85% of that mayor's last 8 terms. Each past term is also
predicted from the terms before it, and a mayor's rises or drops are only published if at least 65% of
those predictions got the direction right: Diana repeats well, Finnegan does not.

The election's runner-up brings one perk. Of those, only PERKS moved prices the same way every time (7 of 7
terms each): items drop while it lasts (80-85% of cases) and recover after it (80-90%).

"season" holds items that rise at the same point of every SkyBlock year (124 real hours), like event items
before their event: when to buy, when to sell, and the usual gain.

Daily prices and past mayors come from sky.coflnet.com, live bazaar volume from the Hypixel API. Does
nothing if <out.json> is less than 20 hours old. Takes about half an hour. Run it with 700
bazaar items now and then to look for new yearly ones.

Backtest, Sept 2025 - Nov 2026, with that rule applied using only what was known at the time: rises
+11.0% median, 80% rose (575 cases, 146 items); drops -12.5% median, 81% fell (1092 cases, 252 items).
Before fees. Moves came out at about 0.65 of the predicted size, so predictions are scaled by that.
"""
import collections, datetime as D, json, math, os, re, statistics as st, sys, time, urllib.parse, urllib.request

sales_file, out_file = sys.argv[1:3]
N_BZ, N_AH = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (300, 400)
DAY = D.timedelta(1)
NOW = D.datetime.now(D.timezone.utc)
TODAY = NOW.date()
MIN_MOVE, MIN_SHARE, MIN_TERMS, SCALE = 0.10, 0.85, 5, 0.65
CHANGE = D.datetime(2026, 12, 6, 3, 15)  # any change of mayor, UTC
YEAR_H, STEPS = 124, 12
PERKS, PERK_SCALE = ('Mining Fiesta', 'Marauder'), 0.8
MIN_RIGHT, MIN_CASES, MIN_AH_SALES = 0.65, 10, 40  # share right, cases behind it, auction sales a day

known = []  # yearly items found before, some of them outside the most traded
if os.path.exists(out_file):
    with open(out_file, encoding='utf8') as f: old = json.load(f)
    if NOW - D.datetime.fromisoformat(old['updated']) < D.timedelta(hours=20): sys.exit('still fresh')
    known = [(row[0], bool(row[5])) for row in old.get('season', [])]


def get(url):
    for wait in (5, 20, 0):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'price-history'})
            return json.load(urllib.request.urlopen(req, timeout=40))
        except urllib.error.HTTPError as e:
            if e.code != 429 or not wait: return None
            time.sleep(wait)
        except Exception:
            return None


def cofl(path):
    time.sleep(0.75)  # stays under 100 a minute
    return get('https://sky.coflnet.com/api/' + path)


def terms():
    when = lambda s: D.datetime.strptime(s[:19], '%m/%d/%Y %H:%M:%S').date()
    found = {}
    for m in cofl('mayor?from=2024-01-01T00:00:00Z&to=%sT00:00:00Z' % (TODAY + 7 * DAY)) or []:
        if m.get('winner'):
            w = m['winner']
            found[when(m['start'])] = (when(m['end']), [w['name']] + [p['name'] for p in w.get('perks') or [] if p['name'] in PERKS])
    return sorted((s, e, names) for s, (e, names) in found.items())


def history(tag, bazaar):
    """Price per day since 2024: the middle of the bazaar spread, or the average auction sale."""
    days = collections.defaultdict(list)
    volume = []
    q = urllib.parse.quote(tag)
    if bazaar:
        for x in cofl('bazaar/%s/history?start=2024-01-01&end=%s' % (q, TODAY + DAY)) or []:
            if (x.get('buy') or 0) > 0 and (x.get('sell') or 0) > 0: days[x['timestamp'][:10]].append((x['buy'] + x['sell']) / 2)
    else:
        for x in cofl('item/price/%s/history/full' % q) or []:
            # People move coins between accounts by selling junk for a fortune, which wrecks the day's average.
            if x['avg'] > 0 and x['volume'] >= 5 and x['time'] >= '2024' and x['max'] <= 0.1 * x['avg'] * x['volume']:
                days[x['time'][:10]].append(x['avg'])
                volume.append(x['volume'])
        if not volume or st.median(volume[-90:]) < MIN_AH_SALES: return {}
    return {D.date.fromisoformat(t): st.median(v) for t, v in days.items()}


def level(d, a, b):
    """Median log price from day a to day b, None if too many days are missing."""
    v = [math.log(d[a + i * DAY]) for i in range((b - a).days + 1) if a + i * DAY in d]
    return st.median(v) if len(v) >= max(1, (b - a).days * 0.6) else None


def typical(moves, perk=False):
    """The usual move if it is big and repeats, else None. A perk's is judged on every past term."""
    if not perk: moves = moves[-8:]
    if len(moves) < (8 if perk else MIN_TERMS): return None
    mid = st.median(moves)
    agree = sum((x > 0) == (mid > 0) for x in moves)
    return (mid, agree, len(moves)) if abs(mid) >= (0.05 if perk else MIN_MOVE) and agree / len(moves) >= MIN_SHARE else None


def move(a, b):
    return None if a is None or b is None else b - a


def season(d):
    """The best (buy, hours, gain, times it rose, times) that repeated over the last 50 SkyBlock years, or None."""
    logs = {t.toordinal(): math.log(v) for t, v in d.items()}

    def at(step):  # a twelfth of a year, counted from CHANGE, between the two nearest daily averages
        t = CHANGE + D.timedelta(hours=YEAR_H * step / STEPS)
        x = t.toordinal() + (t.hour + t.minute / 60) / 24 - 0.5
        i = math.floor(x)
        return logs[i] + (logs[i + 1] - logs[i]) * (x - i) if i in logs and i + 1 in logs else None

    year = math.floor((NOW.replace(tzinfo=None) - CHANGE) / D.timedelta(hours=YEAR_H))
    best = None
    for buy in range(STEPS):
        for hold in range(2, STEPS - 2):
            gains = [move(at(y * STEPS + buy), at(y * STEPS + buy + hold)) for y in range(year - 51, year - 1)]
            gains = sorted(g for g in gains if g is not None)
            if len(gains) >= 25 and (best is None or gains[len(gains) // 4] > best[0]):
                best = (gains[len(gains) // 4], buy, hold, st.median(gains), sum(g > 0 for g in gains), len(gains))
    if not best or best[3] < 0.06 or best[4] / best[5] < 0.8: return None
    return best[1:]


TERMS = terms()
bz = get('https://api.hypixel.net/v2/skyblock/bazaar')['products']
weekly = lambda p: min(p['quick_status']['buyMovingWeek'], p['quick_status']['sellMovingWeek']) * p['quick_status']['sellPrice']
with open(sales_file, encoding='utf8') as f: sales = json.load(f)['sales']
traded = collections.Counter()
for key, rows in sales.items():
    # Pets go by type: PET_GRIFFIN_T_LEGENDARY_L100 is priced as PET_GRIFFIN. That price mixes rarities and
    # levels, so a pet only gets a forecast when the moves still agree, as Griffin's do (-40% after each
    # of Diana's last 23 terms).
    tag = key.split('_T_')[0] if key.startswith('PET_') else re.split('[^A-Z0-9_]', key)[0]
    if tag and tag not in bz and len(rows) >= 5: traded[tag] += sum(r[1] for r in rows)
items = [(t, True) for t in sorted(bz, key=lambda k: -weekly(bz[k]))[:N_BZ]] + [(t, False) for t, _ in traded.most_common(N_AH)]
items += [k for k in known if k not in items]

mayors = collections.defaultdict(lambda: {'before': [], 'after': []})
trend = {}
seasons = []
right = collections.defaultdict(list)  # (mayor, when, rise?) -> was each past prediction right?
for tag, bazaar in items:
    d = history(tag, bazaar)
    if len(d) < 150 or max(d) < TODAY - 4 * DAY: continue
    price = round(d[max(d)], 1)
    last = max(d)
    week = move(level(d, last - 10 * DAY, last - 5 * DAY), level(d, last - 2 * DAY, last))
    if week is not None and abs(week) >= 0.14: trend[tag] = [round(math.exp(week) - 1, 3), price]
    if found := season(d):
        buy, hold, gain, rose, times = found
        seasons.append([tag, round(math.exp(gain) - 1, 3), rose, times, price, int(bazaar),
                        round(buy * YEAR_H / STEPS, 1), round(hold * YEAR_H / STEPS, 1)])
    seen = collections.defaultdict(lambda: ([], []))
    for s, e, names in TERMS:
        m = move(level(d, s - 2 * DAY, s - DAY), level(d, s + 2 * DAY, e - DAY)) if e <= TODAY else None
        if m is not None:
            for name in names: seen[name][0].append(m)
        m = move(level(d, e - 2 * DAY, e - DAY), level(d, e + 2 * DAY, e + 5 * DAY)) if e + 5 * DAY <= TODAY else None
        if m is not None:
            for name in names: seen[name][1].append(m)
    for name, pair in seen.items():
        if name in PERKS:
            for when, moves in zip(('before', 'after'), pair):
                now = typical(moves, True)
                if now and (now[0] > 0) == (when == 'after'):
                    mayors[name][when].append([tag, round(math.exp(now[0] * PERK_SCALE) - 1, 3), now[1], now[2], price, int(bazaar)])
            continue
        for when, moves in zip(('before', 'after'), pair):
            for k in range(len(moves)):
                old = typical(moves[:k])
                if old: right[name, when, old[0] > 0].append((moves[k] > 0) == (old[0] > 0))
            now = typical(moves)
            if now: mayors[name][when].append([tag, round(math.exp(now[0] * SCALE) - 1, 3), now[1], now[2], price, int(bazaar)])
for name, m in mayors.items():
    if name in PERKS: continue
    for when in m:
        proven = {up for up in (True, False) if len(r := right[name, when, up]) >= MIN_CASES and sum(r) / len(r) >= MIN_RIGHT}
        m[when] = [row for row in m[when] if (row[1] > 0) in proven]
for m in mayors.values():
    for rows in m.values(): rows.sort(key=lambda r: -r[1])
seasons.sort(key=lambda r: -r[1])

os.makedirs(os.path.dirname(out_file) or '.', exist_ok=True)
with open(out_file, 'w', encoding='utf8', newline='\n') as f:
    json.dump({'updated': NOW.isoformat(timespec='seconds'), 'mayors': mayors, 'season': seasons, 'trend': trend}, f, separators=(',', ':'))
print(len(items), 'items,', len(trend), 'moving,', len(seasons), 'seasonal,', {k: (len(v['before']), len(v['after'])) for k, v in mayors.items()})
