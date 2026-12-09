# Decisions, open questions and risks

Keep this current. When a decision changes, edit it here with the date.

## Decided

| # | Decision | Why |
|---|---|---|
| 1 | Idea: ShopMates, a deal desk for neighboring shops | Reachable pilot users, no sensitive data, runs on free hosting, real two-sided workflow |
| 2 | One Django monolith with a hosted model | A free host can't run a local model or several services |
| 3 | Apps: `accounts`, `deals`, `ai`. Only `ai/client.py` talks to the model | Clear boundaries, one place to swap provider |
| 4 | The model drafts text and explains numbers; it never calculates | Results stay trustworthy and testable |
| 5 | A human approves anything before it goes to another shop | Bad AI output never reaches a real business |
| 6 | The owner's main screen is an inbox of actions, not a dashboard | The value is people acting on each other's requests |
| 7 | No payments, no customer accounts, no automatic matching | Scope and risk |
| 8 | Secrets live in `.env`, never in git | Security |
| 9 | Never commit to `main`; feature branches and reviewed PRs | Team convention |
| 10 | Only owners approve, counter or decline. Staff see their shop's pending deals but can't act | Staff only need to confirm redemptions |
| 11 | One time zone, America/Chicago, for deal dates, expiry and exports. Each shop also records the time zone of its opening hours (added 2026-11-29) | Our pilot area; dates and exports match what the page shows |

## Implemented choices

| # | Choice | Note |
|---|---|---|
| I1 | One set of terms applies both ways; each shop has its own redemption cap | Simplest fair model |
| I2 | A shop's QR gives customers a voucher for the partner. A redemption at shop B counts as "A sent a customer" | Each deal has two secret UUID tokens |
| I3 | A counter-offer is a new version and flips whose turn it is | Statuses: draft, proposed, countered, accepted, active, completed, declined, expired, withdrawn |
| I4 | Time-based transitions run when a deal is read or redeemed, plus a management command | No background scheduler |
| I5 | One shop per user; staff are added by an owner using an existing username or email | Multi-location is later |
| I6 | New shops are auto-approved in development, admin-approved in production | `SHOPS_AUTO_APPROVE` |
| I7 | A pair of shops can have one live deal at a time | Avoids ambiguous QR codes and double counting |
| I8 | Two fairness views. The deal summary compares estimated discount cost (redemptions x discount x typical spend) and calls a deal lopsided at 4 or more redemptions and a gap of 40% or more. The proposal calculator estimates profit per shop (redemptions x (margin x ticket - discount)) and calls it lopsided at 25% apart | Thresholds are our guesses. Margin defaults to 50% and is marked "assumed" |
| I9 | The draft fallback is a rule-based draft with a cap scaled by the spend gap | Shown with the reason AI was not used |
| I10 | Owners pick their address from search suggestions, which sets latitude and longitude (changed 2026-11-29). Radar uses OpenStreetMap for nearby places | Photon suggests while typing (Nominatim forbids that); Nominatim then gives the exact house for a street-only pick. In a test of 10 Champaign-Urbana addresses on 2026-11-29, three street-only Photon positions were 51, 575 and 958 m from the house Nominatim found. A shop can be saved without a location only while the search is failing |
| I11 | The stats API (admin only since 2026-11-30) hides any category with fewer than 5 shops | Avoids identifying a shop |
| I12 | Every screen uses the designv2 layout. The old `.legacy` styles are gone (`static/css/base.css` is an empty comment and can be deleted) | Files and results: `docs/STAGE3-REPORT.md`, `docs/STAGE4-REPORT.md` |
| I13 | The landing page keeps its own wording and has no public-numbers row. Login keeps "Remember Me". There is no Terms and Privacy link (removed 2026-11-29) | To confirm. The Terms and Privacy pages are open question 4 |
| I14 | The offline state is a banner only, with no service worker | Pages do not work offline |
| I15 | The password reset text gives no link lifetime | The design says one hour; allauth's default is longer |
| I16 | A new or draft proposal is one screen, and an opened Discover tile links straight to it (changed 2026-11-29) | The design draws four steps, which was too much paging before sending |
| I17 | Deal Radar allows 200 views per user per day, then is blocked until midnight Central. Every view and filter click counts (set to 30 on 2026-11-29, raised on 2026-11-30: 30 ran out during a demo, and a Radar view makes no AI call) | The build spec's limit. `AIRequestLog` keeps who, which path answered and how long it took, nothing else. `RADAR_LIMIT_PER_DAY` changes the number |
| I18 | Restaurant and flower shops have their own Radar partner values instead of sharing 'other' (changed 2026-11-29) | Hand-set estimates like the rest of the table (`ai/radar.py`), not measured |
| I19 | Radar's nearby search runs in the owner's browser after the page is shown; the server checks the reply, keeps it 7 days and shows it only to that user (changed 2026-11-29) | The free service took 28 to 48 s or failed in tests, and one slow request would tie up a small host's only worker. The service now also sees the browser's address, as it already does for map tiles |
| I20 | When the address search fails or knows only the street, the owner can drop a pin on a map. A new shop's category follows a picked business unless the owner chose one (changed 2026-11-29) | From the build spec's shop setup steps |
| I21 | Radar compares shop descriptions by meaning using embeddings stored on each shop, with word matching as the fallback (changed 2026-11-29) | Shared words miss similar customers. Cosines from 0.50 to 0.80 are stretched to 0 to 1, set from 17 descriptions; the other weights are unchanged. Category and description text go to the provider |
| I22 | One match score (the Radar formula) on Discover, Radar and the shop page. Both lists are highest first and show no pros or cons; the shop page lists them from fixed rules (changed 2026-11-29) | Two formulas gave different numbers for the same pair. An AI "Why this match?" explanation was tried and dropped: it restated the rules and its offer idea duplicated "Draft with AI". A far shop with a good category fit can rank above a nearer one, because walking counts nothing past 12 minutes |
| I23 | My shop shows only controls that work. Profile lists what affects matches and estimates and what is missing; staff are managed in the Team tab; a Deals tab shows the owner's own deals and customers (changed 2026-11-29) | Unbuilt controls (pitch and tags, AI usage, reminders, terms, data download, account deletion) looked broken |
| I24 | The Account tab shows the app-wide anonymous totals in place, and a chart of the owner's own customers and estimated profit by partner with the figures for a chosen shop (changed 2026-11-29) | No extra screen. Per-shop figures cover only the owner's own deals; other shops' numbers stay private. The public stats page is unchanged |
| I25 | The deal coach's comparison (who sent and paid more, whether it looks fair) is written by the app; the model adds one renewal suggestion, refused if it uses numbers or reports results (changed 2026-11-29) | A live answer named the wrong shop and passed the number check |
| I26 | Terms and Conditions are linked from the My shop Account tab and need a signed-in user. No consent step at sign-up. A demo video on the landing page replaced the worked example at `/demo/` (changed 2026-12-08) | Team choice. Open question 4 still covers data export and deletion |
| I27 | App-wide totals are for the site admin only: `/stats/` needs an admin account and the Account tab shows only the owner's own figures (changed 2026-11-30, replaces the totals part of I24) | They tell one owner nothing about their own shop. `/api/stats/` is admin only too, so the app has no public API for now |
| I28 | Demo shops are made up and their addresses are a street name with no house number, marked "(example)" (changed 2026-11-30) | A made-up shop must not sit at a real business or home. Real places appear only through Radar, from OpenStreetMap |
| I29 | The playbook has six Champaign and Urbana passages: districts, streets and the 2026-27 university calendar. Each names its source and they are not used to draft deals (added 2026-11-30) | Local answers with something an owner can check |
| I30 | A signed-in person without a shop sees a welcome screen (set up a shop, staff note, worked example), not the landing page (added 2026-11-30) | They have already signed up, so the pitch is not useful |
| I31 | With `GEOAPIFY_API_KEY` set, the server gets address suggestions and Radar's nearby places from Geoapify (4 s timeout for places, 5 s for addresses), keeps the places 7 days like the Overpass ones, and shows "Powered by Geoapify" beside the OpenStreetMap credit. A failure falls back to Photon and to the browser's Overpass search; with no key nothing changes (added 2026-12-08) | Overpass took 28 to 48 s (I19). The key stays on the server, and a failed request is logged as its type and status only, because the error text carries the key. Geoapify's Places docs say results may be stored; its terms are silent. Only a rounded position is sent. Free plan: 3,000 credits a day, 5 requests a second |

## Open

1. Pilot area: which street or neighborhood.
2. Whether notifications are email or in-app only.
3. Whether an idea outside the instructor's list was acceptable. ShopMates is not on it; we have not heard otherwise.
4. Terms of use and privacy pages: wording, and whether we offer export and delete of account data.

## Competitors (quick search, not deep research)

- Minng!: QR cross-promotion between nearby businesses, with commission tokens
- Ohana, Friendly Brands Co-Promotion: cross-promotion between Shopify stores
- Block's Neighborhoods: links Cash App users to Square sellers
- Walkbuy: local deals app (Australia)

Our angle is a negotiated agreement between two walk-in shops, with caps, expiry and a fairness check. We haven't validated that with shop owners.

## Risks

- **Cold start:** a deal needs two shops, so pilot shops must join in pairs.
- **Cheating:** redemptions are staff-confirmed, capped and one-time.
- **Model errors:** validation, human review and a fallback.
- **Hosting limits:** free-tier CPU, disk and outbound allowlist.
- **Name:** no exact "ShopMates" product found, but "Shopmatey" is close. Domain and trademark not checked.

## Not verified yet

- A deployed site, including PythonAnywhere's allowlist and resource limits
- Google sign-in on the host (works locally)
- Phone camera scanning of the QR codes
- Radar's browser search against the real OpenStreetMap service. Server-side test requests on 2026-11-29: three got no reply within 8 s, two answered after 28 and 32 s, one failed as too busy after 48 s
- Safari and Firefox, and the app on a real phone
- The 360px width by eye (only checked by script and small screenshots), the ready voucher page and the 403 pages in a browser
- The offline banner with a real lost connection (only tested by firing the browser's offline event)
- Any shop owner's willingness to pilot
- HSTS is short on purpose; `check --deploy` still warns about subdomains and preload
