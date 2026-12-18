Data as of 2026-12-18 08:15 ET. Next regular open: 9:30 AM ET, Fri Dec 18.

# SPX Dealer Gamma by Strike and Expiration

Source: SquawkFlow
URL: https://squawkflow.com/gex-heatmap
Symbol: SPX
As of: 2026-12-18
Unit: US dollars of dealer gamma per 1% move in the index
Contracts analysed: 22,321
Retrieved: 2026-12-18 09:08 ET

Calculated Dec 18, 8:15 AM ET from Dec 17 settled open interest with SPX at 7,196.60 (last price of the Dec 17 session): SquawkFlow computes total SPX dealer gamma at -$18.9B per 1% move (est.). The grid is fixed for the session. The table below breaks that total down by strike and by expiration date, across 25 strikes nearest the SPX price and 6 of 53 expirations in the chain. Positive means dealers are long gamma at that strike and expiry, so hedging leans against price moves; negative means they are short gamma and hedging leans with them.

SPX 7,196.60, last price of the Dec 17 session. Grid calculated Dec 18, 8:15 AM ET (est.) at SPX 7,196.60 (last price of the Dec 17 session).

| Strike | All expiries | 2026-12-18 (0d) | 2026-12-21 (3d) | 2026-12-22 (4d) | 2026-12-23 (5d) | 2026-12-24 (6d) | 2026-12-28 (10d) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 7,255 | +154M | +99M | -21M | +22M | +6M | +11M | +5M |
| 7,250 | -867M | +704M | +78M | +57M | +70M | +90M | -9M |
| 7,245 | -157M | +81M | +35M | +17M | +15M | +10M | +2M |
| 7,240 | +122M | +43M | +42M | +20M | +12M | -8M | +4M |
| 7,235 | +620M | +344M | +70M | +34M | +5M | +27M | +4M |
| 7,230 | +967M | +757M | +58M | +3M | +41M | +26M | +16M |
| 7,225 | +730M | +400M | +66M | +170M | +54M | +40M | -15M |
| 7,220 | +506M | +426M | +43M | -22M | +21M | +3M | +6M |
| 7,215 | +951M | +816M | +116M | +21M | +33M | -1M | +3M |
| 7,210 | +307M | +213M | +33M | -16M | +22M | +31M | -298K |
| 7,205 | +658M | +598M | +17M | -7M | +22M | +40M | +295K |
| 7,200 | -464M | +9M | +357M | +42M | +98M | +156M | -17M |
| 7,195 **(SPX Dec 17, PRICED HERE)** | +815M | +571M | +46M | +12M | +16M | +38M | +6M |
| 7,190 | -152M | -130M | +46M | +10M | -9M | +14M | +18M |
| 7,185 | -145M | -316M | +175M | +33M | +6M | +2M | -103K |
| 7,180 | -27M | -32M | +42M | +9M | +20M | +5M | -19M |
| 7,175 | -1.37B | -1.10B | +18M | -3M | +47M | -31M | -23M |
| 7,170 | +314M | +33M | +269M | +36M | +9M | +20M | -33M |
| 7,165 | +742M | +391M | +28M | +17M | +126M | +13M | +2M |
| 7,160 | -297M | -274M | +66M | +12M | +20M | +2M | -32M |
| 7,155 | +61M | +49M | +5M | -3M | +45M | +16M | +3M |
| 7,150 | -2.17B | -698M | +69M | +2M | -34M | -63M | +43M |
| 7,145 | +8M | -16M | +51M | -3M | +12M | +2M | +3M |
| 7,140 | -35M | +124M | +20M | +15M | +3M | -100M | +2M |
| 7,135 | +121M | +115M | +46M | -7M | +3M | -5M | +94K |

| **Net** | **-18.94B** | **+4.46B** | **+2.84B** | **+1.09B** | **+685M** | **+222M** | **-271M** |

## Grid read

1. Open interest in this grid is the December 17 settlement. Price and implied volatility are the ones held when the grid was calculated, Dec 18, 8:15 AM ET.
2. Dealers are net short about $18.9B of gamma per 1% move, so their hedging trades in the same direction as price; this state has historically meant faster, trend-prone sessions. That figure spans all 53 expiries in the chain; the 10 expiries and 25 strikes shown in the grid sum to $5.3B.
3. About 33% of the near-term gamma on this grid expires today, so whatever pinning or momentum it creates resets at the close.
4. The heaviest same-day positive gamma near the price the grid was calculated at sits at 7,215; dealers hedging there lean against moves away from that strike, which tends to make price sticky around it into the close.
5. On the 25 strikes near the price the grid was calculated at, below 7,190 the strike totals turn negative, meaning a move through that level would meet hedging that chases the move instead of absorbing it.
6. Time decay alone shifts the aggregate dealer hedge by about $18.6B of index delta per day, and rebalancing that drift implies steady mechanical buying, heaviest into the close.

## Flow greeks (model-based)

- **Net charm:** -18.59B of dollar delta decay per day.
- **Net vanna:** +29.46B of dollar delta per +1 implied vol point.

Charm and vanna are computed per contract from Black-Scholes using each
contract's own implied volatility, summed with the same dealer sign
convention as gamma. Volume activity is unsigned because the public tape
carries no initiator; it shows where same-day trading concentrates, not
which way it leans.

## Why expiration matters here

A conventional gamma exposure chart sums every expiration into one number,
producing a single call wall and put wall. That hides where in time the
positioning sits: a strike carrying 500M of gamma expiring tomorrow behaves
nothing like the same 500M spread across three months, and the aggregate
cannot distinguish them. Near-dated columns dominate in absolute size
because gamma rises steeply as expiration approaches for strikes near the
money, that is real, not a display artefact.

## Method and limits

Per contract: gamma x open interest x 100 (contract multiplier) x spot^2 x
0.01, giving dollars of delta per 1% move. Calls positive, puts negative.
The gamma in this grid is calculated (est.), not read from a chain: Black-Scholes gamma from open interest settled on 2026-12-17, at the price, implied volatility and clock held when it was calculated, Dec 18, 8:15 AM ET, once for the session. Where an expiration has no volatility reading, the nearest expiration that has one is used; that covers 59% of this grid's gamma.

**This grid is SquawkFlow's own calculation from the December 17 settled open interest, built Dec 18, 8:15 AM ET with its own price and volatility, and fixed for the session. The SPX levels on /gex come from a separate calculation on the same settlement, so the totals and the walls here can differ from the /gex levels.**

**Dealer positioning is an assumption, not an observable.** Open interest
shows that a contract exists, never which side a dealer holds. Every gamma
figure published anywhere (ours and every competitor's) inherits that
assumption.

**The 0DTE column reflects overnight positions only.** Open interest is
settlement data, updated once daily, so contracts opened intraday, a
large share of modern 0DTE volume, are not in it yet. Read the 0DTE
column as gamma expiring today from positions held overnight, not as
today's intraday 0DTE flow.

## Reuse

These numbers are free for personal, non-commercial use, with attribution (a
visible link to squawkflow.com). The open data at https://squawkflow.com/data
(CC BY-NC 4.0 for data published from 2026-12-11; earlier files stay CC BY 4.0)
is a more stable source than parsing rendered pages. Commercial use needs
a written agreement: contact@squawkflow.com.

## Citation

Source: SquawkFlow, https://squawkflow.com/gex-heatmap
Retrieved: 2026-12-18 09:08 ET
Attribution: cite the page URL rather than a copied number. Levels are
recomputed every session, so a number without its date is wrong within a day.

SquawkFlow publishes market-structure data and education. Nothing here is
investment advice, a price target or a recommendation, and we have no order
execution.
