# Roadmap to December 8

## Task table

| Task | Current status | Responsible Member | Expected completion |
|---|---|---|---|
| Django core features | Complete: negotiation, QR redemption, staff page, summary, exports, sign-in, roles and restyle. Only polish remains, such as terms and privacy pages | Suruthe Jayachandran and Sahithi Madabhushi (equal) | Done, polish by Dec 3 |
| Database and APIs | 10 models, 4 migrations, admin-only stats API, two private APIs, CSV and JSON export done. Address search done. A per-user daily limit on Radar still to do | Suruthe Jayachandran and Sahithi Madabhushi (equal) | Nov 30 |
| AI integration | Match score, Radar, fairness calculator, draft, coach and playbook done. Negotiation copilot and terms checker not started. Real OpenStreetMap request not yet made | Suruthe Jayachandran and Sahithi Madabhushi (equal) | Dec 3 |
| Evaluation and testing | 702 tests, load test, `evaluate_ai` report, 8 recorded tests, 4 failures and limits analysed, 3 improvements measured. Radar timings not recorded | Suruthe Jayachandran and Sahithi Madabhushi (equal) | Dec 5 |
| Deployment | Deployed on Render at https://shopmates.onrender.com | Suruthe Jayachandran and Sahithi Madabhushi (equal) | Nov 24 |
| Documentation | README, AI doc, scope, evaluation, production notes written. Update after deployment and add screenshots | Suruthe Jayachandran and Sahithi Madabhushi (equal) | Dec 7 |

## Done so far

- Shop accounts, Google sign-in (tested locally), owner and staff roles, admin approval
- Discover, Radar, propose wizard, counter-offers, deal pages with history and chat
- QR vouchers, staff redemption with database-enforced single use, QR card downloads
- Deal summary, charts, renewal suggestion, exports, APIs
- Rate limits, health check, backup command, security headers, Chicago time zone everywhere
- GitHub Actions workflow that runs `check` and `test`
