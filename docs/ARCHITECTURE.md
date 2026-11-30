# Architecture

Implemented as described, except where marked as not built.

## Shape: one Django monolith

All code lives in one repo and deploys as one unit. Outside services (LLM API, Google sign-in, a geocoding API) are called from this code over HTTPS. Nothing is split into separate services.

```
shopmates/
  manage.py
  shopmates_project/        settings/{base,dev,prod}.py, urls.py, wsgi.py
  accounts/                 shops, staff membership, Google sign-in, approval
  deals/                    deals, versions, messages, vouchers, redemptions, APIs
  ai/
    client.py               the ONLY file that talks to the LLM provider
    prompts.py              prompt templates
    services.py             draft_deal(), explain_balance(), answer_playbook()
    radar.py, matching.py   the match score, and the pros and cons on a shop page (arithmetic and rules; no model call)
    embeddings.py           stored description numbers, so Radar can compare shops by meaning
    hours.py, osm.py        opening-hours parser, OpenStreetMap replies checked and kept 7 days
  templates/                base.html, partials
  static/                   css, js
  docs/
```

## Data model (implemented)

```mermaid
erDiagram
  USER ||--o{ SHOP_MEMBERSHIP : has
  SHOP ||--o{ SHOP_MEMBERSHIP : has
  SHOP ||--o{ DEAL : "proposes"
  SHOP ||--o{ DEAL : "receives"
  DEAL ||--|{ DEAL_VERSION : has
  DEAL ||--o{ DEAL_MESSAGE : has
  DEAL ||--o{ DEAL_EVENT : "audit trail"
  DEAL ||--o{ VOUCHER : issues
  VOUCHER ||--o| REDEMPTION : "redeemed as"
  USER ||--o{ REDEMPTION : confirms
```

| Model | Key fields | Notes |
|---|---|---|
| `User` | extends `AbstractUser` | Custom user model from day one |
| `Shop` | name, category, address, city, hours (entered as ticked days with one opening and closing time, saved as text), time_zone (for the hours), description, typical_order_value, margin_pct, optional latitude/longitude, embedding (the description as numbers) with a key that retires it when the text or model changes, status | pending, approved, suspended. Dev auto-approves; prod needs an admin. Margin empty means 50% and is marked "assumed" |
| `OsmQueryCache` | key, payload, fetched_at | Each user's nearby places from OpenStreetMap for Radar, 7 days |
| `AIRequestLog` | user, feature, source, status, latency_ms, created_at | Counts Radar's daily limit; no prompts or shop data. Read only in admin |
| `ShopMembership` | user, shop, role (owner/staff) | MVP: one shop per user |
| `Deal` | proposer, recipient, status, turn, response_deadline, proposer_token, recipient_token | Two UUID tokens, one per shop's QR code |
| `DealVersion` | deal, number, offer_text, discount_percent, redemption_cap, start_date, end_date, terms, created_by_shop | Newest number is current; one set of terms applies both ways |
| `DealMessage` | deal, author, shop, body | Plain text |
| `DealEvent` | deal, actor (null = system), action, note | Audit trail of every transition |
| `Voucher` | deal, referring_shop, honoring_shop, code, expires_at | Created when a customer opens a shop's QR link |
| `Redemption` | voucher (one-to-one), confirmed_by, confirmed_at | The one-to-one is what makes double redemption impossible |

Database constraints: the two shops of a deal differ; version end date is on or after the start; version numbers are unique per deal; one membership per user per shop; unique voucher code; one redemption per voucher.

Where the rules live: `deals/services.py` holds every state change, voucher issue and redemption. Views only translate HTTP into those calls. `deals/forms.py::DealTermsForm` is the single definition of valid terms, used for typed input and for validating AI output.

## Key flows

**Negotiate:** proposer builds a `DealVersion` -> sends -> recipient accepts, counters (creates the next `DealVersion`), or declines. State changes go through one function (`deals/services.py`) that checks the allowed transition and the acting user's role, then writes an audit entry.

**Redeem:** customer GET on the QR URL creates a `Voucher` -> staff of the partner shop POST the code -> the service validates all rules (PRODUCT.md) inside a transaction and creates the `Redemption`. The unique constraint makes double confirmation impossible even under concurrent requests.

## APIs

| Endpoint | Access | Returns |
|---|---|---|
| `GET /api/stats/` | Site admin | Anonymized aggregates, for example average redemption rate by shop category. Hide any group with fewer than 5 shops (P5). No shop names or addresses. |
| `GET /api/deals/` | Login, own shops only | The caller's deals |
| `GET /api/deals/<id>/redemptions/` | Login, party to the deal | Redemptions with timestamps, no customer data |
| `POST /deals/fairness/<shop id>/` | Login, owner | Fairness estimate for the proposal form |
| `GET /healthz/` | Public | `{"status": "ok"}` or 503 |

Protected APIs return 401 JSON (not an HTML redirect) when logged out.

## Exports

CSV and JSON of a deal's redemptions and summary, for the parties to that deal. Filenames carry a timestamp. JSON includes `generated_at` and `record_count`.

## Security and privacy

- Authorization is checked on every view and API, not just by hiding links. Test that shop A can't read shop B's deals by changing an ID.
- No customer personal data is collected or stored. A redemption is a code, time, shop and staff user.
- CSRF protection on all POST forms. Staff redeem uses POST.
- Secrets only in `.env` / host environment. Production sets `DEBUG=False`, secure cookies, and a required `ALLOWED_HOSTS`.
- Rate limits: per-user on AI calls, per-IP on voucher issuing.
- Uploaded files: none planned. If logos are added later, validate type and size.
- Shop signup is admin-approved so fake shops can't join (open decision #1).

## External services

| Service | Use | Risk |
|---|---|---|
| Google OAuth | Sign-in | Needs both localhost and production redirect URIs |
| Gemini API | Drafting, deal explanation, playbook answers, and description embeddings for the match score | Free-tier rate limit (we saw HTTP 429); host reachability unverified |
| OpenStreetMap (Overpass, tiles) | Radar lists nearby places and shows the map; the shop form's drop-a-pin map | Both are requested by the user's browser, so the host's outbound allowlist does not apply. The search holds only rounded coordinates; the service also sees the browser's address. It can be slow or busy; Radar then shows ShopMates shops only |
| Photon (address search) | Suggests addresses while an owner types on the shop form, and fills latitude and longitude | Built. Typed text is sent; host reachability unverified. If it fails, the shop can be saved without a location |
| Nominatim (exact position) | One lookup when the picked suggestion knows only the street. At most one request a second, saved for a day | Built. The picked address is sent; host reachability unverified. If it fails, the street position is kept |

## Testing approach

- Unit tests for the transition rules and redemption rules (these are the heart of the app)
- A test that confirming a voucher twice counts once
- A test that cross-shop access is denied
- AI services tested with a fake client; validation tested with bad model output
- Route test that every page and API returns the expected status when logged in and out
