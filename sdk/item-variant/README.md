# ItemVariantCore 1.2.0-rc.1
Read-only candidate release for ACNH 3.0.3. Not a production SKU catalog or live-game validator.

## Package
- item_variant.sqlite3 — unchanged V1.1.4 candidate database
- manifest.json — version, source commit, build run, counts, SHA256 for every included file
- sdk/ — OpenAPI 3.1, Python local reference server, TypeScript and .NET 8 HTTP clients, tests
- evidence/ — upstream schema manifest and V1.1.3 measured SQLite performance report

Run from extracted package root:

    python sdk/python/package_rc.py --verify --out .
    python sdk/python/server.py --src . --port 8765

The server binds 127.0.0.1 and validates the SQLite SHA256. It is not a hardened production server. Copy SDK source to the application or use the documented HTTP endpoints. No generated NuGet/npm packages yet.

    GET /v1/variants/items/79?locale=CNzh
    GET /v1/variants/items?ids=79,370,371&locale=CNzh
    GET /v1/variants/items/79/combinations?mode=ordinary&limit=50&offset=0
    GET /v1/variants/common-categories?locale=CNzh

Use item_id + mode-specific selector coordinates, never display text as a primary key. Unknown display text remains null; do not expose raw control instructions. Resources are relative Git repository paths and blob IDs, not public image URLs; validate path and hash before serving. Common pattern model path is not a thumbnail. Photo wall state is rendering context, not a separate SKU. Custom design is player-specific and does not represent portable content.

The reference API returns sku_enabled=false and runtime_verified=false. Do not derive authorization or live write commands from candidate parameter words. Known gap: ItemID 14735 ordinary body0/1 lacks exact icon path; native model evidence verified but pixel rendering incomplete. 128 raw localization entries remain unresolved. Dynamic color fallback and actual hardware behavior remain unverified.
