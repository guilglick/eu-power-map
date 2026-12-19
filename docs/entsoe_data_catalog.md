# ENTSO-E Transparency Platform: data catalogue

Everything you can query from the RESTful API, with the parameters to send. Try any line in
`playground/test_api.py` via `query("name", documentType=..., ...)`.

**Sources.** Codes and parameters come from the open-source
[entsoe-py](https://github.com/EnergieID/entsoe-py) client (`mappings.py`, `entsoe.py`), which
implements the official guide, plus what this project uses and has tested live. Items marked
**(unverified)** are not implemented in entsoe-py: check them in the
[official API guide](https://transparency.entsoe.eu/content/static_content/Static%20content/web%20api/Guide.html)
before relying on them.

✅ = used by this project · 🧪 = shown in the playground

---

## 1. How a request works

```
GET https://web-api.tp.entsoe.eu/api
    ?securityToken=<token>
    &documentType=A75            ← what data (the tables below)
    &processType=A16             ← which version: realised, day-ahead, ... (if the item needs it)
    &in_Domain=10YFR-RTE------C  ← where (an EIC code; the parameter name depends on the item)
    &periodStart=202612072300    ← UTC, format YYYYMMDDHHMM
    &periodEnd=202612082300
```

| Topic | Rule |
|---|---|
| Token | Free. Register on the Transparency Platform, then email `transparency@entsoe.eu` with the subject "Restful API access". |
| Rate limit | **400 requests/minute** per token. Going over it gets the token blocked for 10 minutes. |
| Time | `periodStart`/`periodEnd` are in **UTC**. A Brussels market day starts at 23:00 UTC in winter and 22:00 UTC in summer (`day_bounds_utc` does this). |
| Max range | Most items: **1 year** per request. A73 (generation per unit): **1 day**. Items marked "month" in the tables are split by month in entsoe-py. |
| Paging | Some items return at most 100 or 200 documents. Fetch the rest with `offset=100`, `offset=200`, ... |
| Response | XML (`GL_MarketDocument`, `Publication_MarketDocument`, ...). Outage items (A77, A78, A80) return a **ZIP** of XML files. |
| No data / error | An `Acknowledgement_MarketDocument` with `<Reason><code>999</code><text>…`. The HTTP status can be 200 or 400, so read the text: "No matching data found" means empty, anything else is a real error. Code `401` means a bad token. |
| Latency | Expect **10–20 s per request**. Run requests in parallel (see `EPM_MAX_CONCURRENT_REQUESTS`). |
| XML layout | `TimeSeries` (one per unit, fuel, border, ...) → `Period` (`timeInterval`, `resolution` such as `PT15M`) → `Point` (`position`, `quantity` or `price.amount`). With curve type A03, points that repeat the previous value are omitted. |

### Domain parameters

Each item takes its area in a parameter with a specific name. Using the wrong name gives "no data".

| Parameter | Used by |
|---|---|
| `in_Domain` | generation (A68, A69, A71, A72, A73, A75); the receiving side of exchanges |
| `out_Domain` | the sending side of exchanges (A09, A11, A61, A31, A78); prices (= `in_Domain`) |
| `outBiddingZone_Domain` | load (A65, A70) |
| `biddingZone_Domain` | outages of generation and production units (A77, A80) |
| `controlArea_Domain` | balancing: imbalance prices and volumes, activated energy, reserves (A81, A83, A84, A85, A86) |
| `area_Domain` | aggregated bids (A24), procured capacity (A15), balancing state (A86 + B33) |

### EIC codes of the covered zones

| Zone | EIC | Note |
|---|---|---|
| FR | `10YFR-RTE------C` | |
| DE_LU | `10Y1001A1001A82H` | the bidding zone since Oct 2018 (before that, DE-AT-LU) |
| BE | `10YBE----------2` | |
| NL | `10YNL----------L` | |
| ES | `10YES-REE------0` | |
| IT | `10YIT-GRTN-----B` | Italy as a whole; northern border flows use IT-North `10Y1001A1001A73I` |
| CH | `10YCH-SWISSGRIDZ` | |
| AT | `10YAT-APG------L` | |
| PL | `10YPL-AREA-----S` | |

---

## 2. Load

| Data | documentType | Other parameters | Domain | Max range |
|---|---|---|---|---|
| Actual total load 🧪 | `A65` | `processType=A16` | `outBiddingZone_Domain` | month |
| Day-ahead load forecast | `A65` | `processType=A01` | `outBiddingZone_Domain` | month |
| Week-ahead load forecast | `A65` | `processType=A31` | `outBiddingZone_Domain` | month |
| Month-ahead load forecast | `A65` | `processType=A32` | `outBiddingZone_Domain` | month |
| Year-ahead load forecast | `A65` | `processType=A33` | `outBiddingZone_Domain` | month |
| Year-ahead forecast margin | `A70` | `processType=A33` | `outBiddingZone_Domain` | (unverified) |

## 3. Generation

| Data | documentType | Other parameters | Domain | Max range |
|---|---|---|---|---|
| Actual generation per production type ✅🧪 | `A75` | `processType=A16`, optional `psrType` | `in_Domain` | month |
| Actual generation per unit (≥100 MW) ✅🧪 | `A73` | `processType=A16`, optional `psrType`, `registeredResource=<unit EIC>` | `in_Domain` | **1 day** |
| Day-ahead generation forecast (total) | `A71` | `processType=A01` | `in_Domain` | month |
| Wind and solar forecast, day-ahead | `A69` | `processType=A01`, optional `psrType` (B16, B18, B19) | `in_Domain` | month |
| Wind and solar forecast, intraday | `A69` | `processType=A40` (or `A18` intraday total) | `in_Domain` | month |
| Installed capacity per production type | `A68` | `processType=A33`, optional `psrType` | `in_Domain` | year |
| Installed capacity per unit | `A71` | `processType=A33`, optional `psrType` | `in_Domain` | year |
| Water reservoirs and hydro storage (weekly) | `A72` | `processType=A16` | `in_Domain` | year, paged |
| Production and generation units (master data: names, EIC, capacity) | `A95` | `businessType=B11`, `Implementation_DateAndOrTime` | `biddingZone_Domain` | (unverified) |

## 4. Transmission and cross-border

| Data | documentType | Other parameters | Domain | Max range |
|---|---|---|---|---|
| Physical cross-border flows ✅🧪 | `A11` | none | `out_Domain` → `in_Domain` | month |
| Scheduled commercial exchanges, total | `A09` | `contract_MarketAgreement.Type=A05` | `out_Domain` → `in_Domain` | month |
| Scheduled commercial exchanges, day-ahead | `A09` | `contract_MarketAgreement.Type=A01` | `out_Domain` → `in_Domain` | month |
| Net transfer capacity (forecast) | `A61` | `contract_MarketAgreement.Type` = `A01` day / `A02` week / `A03` month / `A04` year | `out_Domain` → `in_Domain` | year |
| Offered capacity, implicit auctions | `A31` | `auction.Type=A01`, `contract_MarketAgreement.Type` | `out_Domain` → `in_Domain` | year, paged |
| Offered capacity, explicit auctions | `A25` | `businessType=B05`, `auction.Type=A02`, `contract_MarketAgreement.Type` | `out_Domain` → `in_Domain` | year, paged |
| Intraday offered capacity | `A31` | `contract_MarketAgreement.Type=A07`, `Auction.Type` (A08 continuous, A01 + sequence for IDA1–3) | `out_Domain` → `in_Domain` | year |
| Net position (day-ahead / intraday) | `A25` | `businessType=B09`, `Contract_MarketAgreement.Type=A01` (or `A07`) | `in_Domain` = `out_Domain` | month |
| Flow-based allocations | `B11` | processType `A01`/`A02` | (unverified) | (unverified) |
| DC link capacity | `A93` | (unverified) | (unverified) | (unverified) |
| Interconnector network expansion | `A90` | (unverified) | (unverified) | (unverified) |

## 5. Market prices

| Data | documentType | Other parameters | Domain | Max range |
|---|---|---|---|---|
| Day-ahead prices 🧪 | `A44` | `contract_MarketAgreement.type=A01` | `in_Domain` = `out_Domain` | year, ≤100 documents |
| Intraday auction prices (IDA1–3) | `A44` | `contract_MarketAgreement.type=A07`, `classificationSequence_AttributeInstanceComponent.position` = 1/2/3 | `in_Domain` = `out_Domain` | year |

Since 1 Oct 2025 the day-ahead market clears in **15-minute** steps, so expect `PT15M` prices.

## 6. Balancing

| Data | documentType | Other parameters | Domain | Max range |
|---|---|---|---|---|
| Imbalance prices | `A85` | optional `psrType` | `controlArea_Domain` | year (ZIP) |
| Imbalance volumes | `A86` | optional `psrType` | `controlArea_Domain` | month (ZIP) |
| Current balancing state (area control error) | `A86` | `businessType=B33` | `area_Domain` | month |
| Activated balancing energy (volumes) | `A83` | `businessType` (A95–A98 reserve type), optional `psrType` | `controlArea_Domain` | year |
| Activated balancing energy prices | `A84` | `processType` (default A16), optional `businessType`, `psrType`, `Standard_MarketProduct` | `controlArea_Domain` | year |
| Procured balancing capacity | `A15` | `processType` ∈ A51, A52, A47, optional `type_MarketAgreement.Type` | `area_Domain` | year, ≤100 docs, paged |
| Contracted reserves: prices and procured volumes | `A81` | `businessType=B95`, `processType`, `type_MarketAgreement.Type`, optional `psrType` | `controlArea_Domain` | month, ≤100 docs, paged |
| Aggregated balancing energy bids | `A24` | `processType` ∈ A51, A46, A47, A60, A61, A67, A68 | `area_Domain` | year |
| Accepted offers, cross-border balancing, financial situation | `A82`, `A88`, `A87` | (unverified) | (unverified) | (unverified) |

## 7. Outages (unavailability)

All return a **ZIP** of XML documents, at most 200 per request (page with `offset`). Optional
filters: `docStatus` (`A05` active, `A09` cancelled, `A13` withdrawn), `periodStartUpdate` +
`periodEndUpdate` (only outages changed in that window), `mRID` (one outage).

| Data | documentType | Domain |
|---|---|---|
| Generation units | `A80` | `biddingZone_Domain` |
| Production units | `A77` | `biddingZone_Domain` |
| Transmission infrastructure | `A78` | `out_Domain` → `in_Domain` |
| Offshore grid infrastructure | `A79` | `biddingZone_Domain` |
| Consumption units | `A76` | (unverified) |

Planned and forced outages are told apart by `businessType` in the answer: `A53` planned
maintenance, `A54` unplanned outage.

## 8. Congestion management

| Data | documentType | Notes |
|---|---|---|
| Redispatching | `A63` | businessType `A46` (system operator) or `A85` (internal); (unverified) parameters |
| Countertrading | `A91` | (unverified) parameters |
| Costs of congestion management | `A92` | (unverified) parameters |

---

## 9. Code lists

### psrType: production types

| Code | Type | Project fuel | | Code | Type | Project fuel |
|---|---|---|---|---|---|---|
| B01 | Biomass | Bioenergy | | B14 | Nuclear | Nuclear |
| B02 | Fossil brown coal/lignite | Coal | | B15 | Other renewable | Other |
| B03 | Fossil coal-derived gas | Coal | | B16 | Solar | Solar |
| B04 | Fossil gas | Gas | | B17 | Waste | Other |
| B05 | Fossil hard coal | Coal | | B18 | Wind offshore | Wind |
| B06 | Fossil oil | Other | | B19 | Wind onshore | Wind |
| B07 | Fossil oil shale | Coal | | B20 | Other | Other |
| B08 | Fossil peat | Coal | | B21 | AC link | (grid asset) |
| B09 | Geothermal | Other | | B22 | DC link | (grid asset) |
| B10 | Hydro pumped storage | Hydro | | B23 | Substation | (grid asset) |
| B11 | Hydro run-of-river and pondage | Hydro | | B24 | Transformer | (grid asset) |
| B12 | Hydro water reservoir | Hydro | | B25 | Energy storage | Other |
| B13 | Marine | Hydro | | A03/A04/A05 | Mixed / Generation / Load | |

### processType

| Code | Meaning | Code | Meaning |
|---|---|---|---|
| A01 | Day-ahead | A40 | Intraday process |
| A02 | Intraday incremental | A46 | Replacement reserve |
| A16 | **Realised** (actual values) | A47 | Manual frequency restoration reserve (mFRR) |
| A18 | Intraday total | A51 | Automatic frequency restoration reserve (aFRR) |
| A31 | Week-ahead | A52 | Frequency containment reserve (FCR) |
| A32 | Month-ahead | A56 | Frequency restoration reserve |
| A33 | Year-ahead | A60 / A61 | Scheduled / direct activation mFRR |
| A39 | Synchronisation process | A67 / A68 | Central / local selection aFRR |

### contract_MarketAgreement.Type

`A01` daily · `A02` weekly · `A03` monthly · `A04` yearly · `A05` total · `A06` long term ·
`A07` intraday · `A13` hourly

### businessType (most useful)

| Code | Meaning | Code | Meaning |
|---|---|---|---|
| A01 / A04 | Production / consumption | B05 | Capacity allocated (with price) |
| A14 | Aggregated energy data | B07 | Auction revenue |
| A25 | General capacity information | B08 | Total nominated capacity |
| A29 | Already allocated capacity | B09 | Net position |
| A46 / A85 | System operator / internal redispatching | B10 | Congestion income |
| A53 / A54 | Planned maintenance / unplanned outage | B11 | Production unit |
| A93 / A94 | Wind / solar generation | B33 | Area control error |
| A95–A98 | FCR / aFRR / mFRR / RR | B95 | Procured capacity |
| B03 / B04 | Counter trade / congestion costs | C22–C24 | Shared / share of / actual reserve capacity |

### docStatus

`A01` intermediate · `A02` final · `A05` active · `A09` cancelled · `A13` withdrawn · `X01` estimated

---

## 10. Ideas for this project

| Idea | Data | Value for the map/dashboard |
|---|---|---|
| Day-ahead price per zone | `A44` | colour zones by price; price vs net export |
| Actual load | `A65` A16 | generation − load = what each zone needs to import |
| Installed capacity per type | `A68` | capacity factor per fuel (wind 25 % vs nuclear 80 %) |
| Generation outages | `A80` | explain why a big plant shows 0 MWh |
| Unit master data | `A95` | official capacities and names, fewer gaps than JRC |
| Wind/solar forecast vs actual | `A69` vs `A75` | forecast error per day |
