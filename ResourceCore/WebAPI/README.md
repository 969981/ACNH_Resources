# ResourceCore Catalog API V1 (reference)
Read-only local API for integration into acnh-web; Python stdlib reference only, production Express/TypeScript integration pending. Database input pinned to image-recruitment-output from CI 46213201324. Source SHA verified in --selftest.
```bash
gzip -dc ResourceCore/Database/image-recruitment-output/ACNHResourceCore.sqlite3.gz > resource.sqlite3
python ResourceCore/WebAPI/catalog_api.py resource.sqlite3 --selftest
python ResourceCore/WebAPI/catalog_api.py resource.sqlite3 --port 8765
```

GET /v1/meta — version, locales, counts
GET /v1/categories — business, native, UI, acquisition group counts
GET /v1/items?locale=CNzh&limit=50&after_id=-1 — stable ascending ID cursor, next_after_id nullable
GET /v1/items?collaboration=sanrio — exact acquisition source group (79 item definitions, not all associated collections/variants)
GET /v1/items?category=interior.finish&has_image=1
GET /v1/items?dlc_route=1&quantity_mode=nominal_id — combined filters; this example can return empty
GET /v1/items/{id} — full catalog, six nullable contexts, output recipe IDs
GET /v1/villagers?collaboration=sanrio — six residents
GET /v1/villagers/{id} — images, three graph branches, five contexts
GET /v1/recipes/{id} — output, material IDs and candidate quantities

Item query filters: q, locale, category, kind, ui, source, series, quantity_mode, has_image (0/1), dlc_route (0/1), collaboration, after_id, limit (1–100). Collaboration groups sanrio/mario/lego/zelda/splatoon/pocket_camp refer only to original acquisition-source keys. Locale names with no verified reference remain null; use resource_name as a display fallback, not a fabricated translation. img and closet_img are repository-relative asset paths, not CDN URLs; deployment must resolve from a pinned release. No guessing legacy type/count. No inventory, prices, order submission or stock status exposed. Raw flags are static, max_stack_candidate is not max_stack_verified, all current can_auto_deliver=NULL and delivery_status=review. None of these fields authorize dispatch. HTTP server bound to localhost; no authentication/production rate limiting included. Do not expose as public order service.

CI tests all 11178 distinct paginated items, every 924 recipe and 417 villager detail, 14 locales, six acquisition groups, filter/input handling, HTTP smoke and query-only DB. The proof artifact is independent of the base SQLite; no new game behavior claims.
