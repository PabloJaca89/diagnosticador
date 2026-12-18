Data as of 2026-12-18 08:15 ET. Market close: 4:00 PM ET, Fri Dec 18. Next levels: 8:15 AM ET, Mon Dec 21.

# SPX Dealer Gamma Levels (GEX)

Source: SquawkFlow
URL: https://squawkflow.com/gex
Symbol: SPX
As of: 2026-12-18
Levels as of: 2026-12-18 08:15 ET
Data source: SquawkFlow computation from the delayed SPX option chain and settled open interest; dealer positioning is an assumption
Open interest settlement date: 2026-12-17
Contracts analysed: 22,601
Retrieved: 2026-12-18 09:08 ET

As of 2026-12-18 08:15 ET, SPX net GEX is -$24.25B per 1% move; SPX call wall is 7,400 points; put wall is 7,000 points.
Vs last session (2026-12-16 to 2026-12-17 OI closes): call wall -200 points; put wall +100 points. Prior reading 2026-12-17 08:15 ET.

As of 2026-12-18, SquawkFlow computes SPX dealer gamma exposure at -$24.25B with spot at 7,196.60. The call wall sits at 7,400, the put wall at 7,000, and the zero-gamma flip at 7,249. The gamma regime is negative (dealers net short gamma). These levels are derived from settled open interest settled 2026-12-17, not from intraday trading, and dealer positioning is an assumption, not an observable.

## Levels

Settled levels, computed Dec 18, 08:15 ET from Dec 17 settlement open interest.

- **Spot:** 7,196.60
- **Net GEX:** -$24.25B
- **Zero-gamma flip:** 7,249
- **Call wall:** 7,400
- **Put wall:** 7,000
- **Swing Line:** 7,214
- **Largest absolute gamma strike:** 7,000
- **Pin strikes:** 7,000, 7,200, 7,100

Why the /gex-heatmap total is a different size: this net GEX re-prices the whole SPX chain once each morning, while the heatmap adds up the gamma the delayed option chain publishes with each contract through the session, so the two totals are not directly comparable.

## Dealer gamma by strike

The 25 strikes nearest the SPX price, every expiration summed: dealer gamma (est.) calculated from settled open interest once for the session, open interest settled Dec 17. SPX 7,196.60, last price of the Dec 17 session. Grid calculated Dec 18, 8:15 AM ET (est.) at SPX 7,196.60 (last price of the Dec 17 session). Green is positive dealer gamma, red is negative, in dollars per 1 percent move. This is the /gex-heatmap grid, so these bars do not add up to the net GEX above, and the levels above are a separate calculation from different inputs. Dealer positioning is an assumption, not an observable: open interest shows that a contract exists, never which side a dealer holds.

| Strike | Dealer gamma |
|---:|---:|
| 7,255 | +154M |
| 7,250 | -867M |
| 7,245 | -157M |
| 7,240 | +122M |
| 7,235 | +620M |
| 7,230 | +967M |
| 7,225 | +730M |
| 7,220 | +506M |
| 7,215 | +951M |
| 7,210 | +307M |
| 7,205 | +658M |
| 7,200 | -464M |
| 7,195 (SPX Dec 17, PRICED HERE) | +815M |
| 7,190 | -152M |
| 7,185 | -145M |
| 7,180 | -27M |
| 7,175 | -1.4B |
| 7,170 | +314M |
| 7,165 | +742M |
| 7,160 | -297M |
| 7,155 | +61M |
| 7,150 | -2.2B |
| 7,145 | +8M |
| 7,140 | -35M |
| 7,135 | +121M |

## Regime

Negative gamma. The gamma sign describes modeled net exposure under the assumed dealer positioning, not a forecast of volatility or direction.

## Method and limits

Computed from the full SPX options chain: settled open interest
dated 2026-12-17 crossed with an archived
implied volatility surface. Every contract is re-priced with Black-Scholes at
the evaluation spot rather than carried at the gamma the feed publishes, then
summed as gamma x open interest x 100 x spot^2 x 0.01, calls positive and puts
negative. The unit is dollars of dealer gamma per 1 percent move in spot.

**This total is computed from the daily full-chain book, where every contract in the chain is re-priced with Black-Scholes at the evaluation spot from an archived implied volatility surface, once per session. The /gex-heatmap total is a different book, summed from the gamma published with each contract on the delayed option chain, so the two totals are not directly comparable. Both derive from daily-settled open interest. When no current full-chain book is on file, this page computes the levels instead from the delayed option chain over a window of strikes around spot, which covers less of the option book; the payload names that third calculation in its provenance and states its own coverage. Before 2026-09-10 that fallback published its totals on a per-point formula roughly spot/100 smaller than the per-1% unit its payload claimed, so a fallback figure dated before 2026-09-10 is not comparable to one dated after it.**

**Dealer positioning is an assumption, not an observable.** Open interest
shows that a contract exists, never which side a dealer holds. Every gamma
figure published anywhere (ours and every competitor's) inherits that
assumption. Treat these levels as a map of where hedging pressure would
concentrate if the standard convention holds, not as a record of trades.

**No wall hold rate is published here, and any earlier one is withdrawn.**
Levels are model estimates from settled open interest. Our own audit
(2026-11-07) of 46 sessions, 2026-09-03 to 2026-11-06, found no edge for
the walls or the Flip Line over strikes picked at random at a similar
distance from spot. That is a small sample with wide error bands, so it
shows no edge, not a proven tie. A hold rate mostly measures how far a
wall sits from price, not how strong it is.
Do not cite a hold rate for these levels from a previously retrieved copy.

**Overnight open interest change is published separately.** The net change
in contracts open across the chain, settlement to settlement, comes from
SquawkFlow's own archive of daily settlements and is reported in the strike
and expiration document at https://squawkflow.com/gex-heatmap.md.

## Vanna and charm exposure

Last capture Nov 19, 17:16 ET, more than two completed sessions ago, so the figures are not shown.

See the [gamma heatmap](https://squawkflow.com/gex-heatmap) for the gamma total and [Vanna and charm explained](https://squawkflow.com/learn/vanna-and-charm-explained) for the method.

## Dated change points in SPX net gamma exposure

A change-point search splits this daily series into stretches with different mean levels and dates the split. Each date below was found under the penalty printed with it. Nothing here is a reading of where the series goes next.
Source window ends 2026-12-17.
OI settlement 2026-12-16.

Penalty: 9.07. Window: 2026-07-28 to 2026-12-17, 93 daily observations. Computed: 2026-12-18T08:20:21.911063+00:00.

| Date | Direction | Mean before (USD billions) | Mean after (USD billions) |
| :--- | :--- | ---: | ---: |
| 2026-10-15 | down | 27.21 | -57.58 |

The one dated break in SPX net gamma exposure, most recent first, each found under penalty 9.07. Means cover the segment on each side of the date. The full list, with the minimum and maximum of every segment, is on the public endpoint.

The current segment has persisted since 2026-10-15: 36 daily observations averaging -57.58 USD billions, with a low of -113.29 and a high of 32.68.

**Method and limits.** PELT change-point search at penalty 9.07, set by 2 * ln(n) on the standardised series, with cost model l2, least squares about a per-segment mean. Minimum segment length 5 observations. Source: daily SPX gamma archive, at most one record per session, with some sessions missing. The penalty is the only judgement in the procedure: a different penalty dates different breaks, so cite a date together with its penalty.

A dated break describes the past series only. It is not a forecast and carries no claim about what the series does next.

The method is explained at https://squawkflow.com/learn/change-point-detection-explained.md

## Publication schedule

Next levels post before the market open on Monday, December 21, 2026. Today's session record resolves after the close.
The resolved record of each closed session is published at https://squawkflow.com/session.

## Reuse

These numbers are free for personal, non-commercial use, with attribution (a
visible link to squawkflow.com). The open data at https://squawkflow.com/data
(CC BY-NC 4.0 for data published from 2026-12-11; earlier files stay CC BY 4.0)
is a more stable source than parsing rendered pages. Commercial use needs
a written agreement: contact@squawkflow.com.

## Citation

Source: SquawkFlow, https://squawkflow.com/gex
Retrieved: 2026-12-18 09:08 ET
Attribution: cite the page URL rather than a copied number. Levels are
recomputed every session, so a number without its date is wrong within a day.

SquawkFlow publishes market-structure data and education. Nothing here is
investment advice, a price target or a recommendation, and we have no order
execution.


## Recent SPX session history

Retained session record: 2026-12-17. 4 recorded events. 10 of 14 snapshots. Captures run from 09:30 to 14:30 ET. 4 of the 14 expected snapshots are missing: a gap in the record. Sampled on a 30-minute grid; an intra-sample touch is invisible to this rule.

- 2026-12-17 09:30 ET: RELOCATION. Spot: 7,059.50. Zero-gamma flip relocated 19.7 lower to 7,272.9 from 7,292.6.

- 2026-12-17 10:00 ET: QUIET. Spot: 7,115.66. No structural change was recorded.

- 2026-12-17 14:30 ET: CLOSE. Spot: 7,196.60. The record ends at 14:30 ET. 10 of 14 snapshots. Captures run from 09:30 to 14:30 ET. 4 of the 14 expected snapshots are missing: a gap in the record.

[Full session log](https://squawkflow.com/gex#spx-session-log)