"""Reference inventories for the difficult test cases (tests/fixtures/difficult).

Written from reading each fixture's source, before the tool was run on them. Keys:
  modules, endpoints (METHOD, path), auth_yes, auth_no, roles, entities, fields (form, name),
  frontend_routes (paths), route_components (names), forbidden_paths, forbidden_secrets, secrets,
  limitation_contains (text that must appear in the limitations).
Paths are the served paths, with the prefix the source applies. Parameters may use any syntax.
"""

DIFFICULT = {
    "docs_only": {
        "modules": set(),
        "endpoints": set(), "auth_yes": set(), "auth_no": set(), "roles": set(),
        "entities": set(), "fields": set(), "frontend_routes": set(), "route_components": set(),
        "forbidden_paths": set(), "secrets": set(), "forbidden_secrets": set(),
        "limitation_contains": "No backend",
    },
    "encoding_and_syntax": {
        # BOM and CRLF in app.py must not hide its routes; broken.py must be reported, not crash the run
        "modules": {"note"},
        "endpoints": {("GET", "/api/notes"), ("POST", "/api/notes")},
        "auth_yes": set(), "auth_no": set(), "roles": set(),
        "entities": {"Note"}, "fields": set(), "frontend_routes": set(), "route_components": set(),
        "forbidden_paths": set(), "secrets": set(), "forbidden_secrets": set(),
        "limitation_contains": "Python syntax error",
    },
    "blueprint_factory": {
        # prefixes come from app.register_blueprint(..., url_prefix=...) in another file
        "modules": {"item", "order"},
        "endpoints": {("GET", "/api/items/"), ("DELETE", "/api/items/<int:item_id>"), ("POST", "/api/orders/")},
        "auth_yes": {("POST", "/api/orders/")}, "auth_no": set(), "roles": set(),
        "entities": set(), "fields": set(), "frontend_routes": set(), "route_components": set(),
        "forbidden_paths": set(), "secrets": set(), "forbidden_secrets": set(),
    },
    "monorepo_dist_noise": {
        # build output and vendored code contain fake routes and calls; none of them may appear
        "modules": {"order"},
        "endpoints": {("GET", "/api/orders"), ("POST", "/api/orders")},
        "auth_yes": set(), "auth_no": set(), "roles": set(),
        "entities": set(), "fields": {("OrderForm form", "sku")},
        "frontend_routes": {"/orders", "/orders/new"}, "route_components": {"OrderList", "OrderForm"},
        "forbidden_paths": {"/ghost-route", "/api/ghost-call", "/vendor-endpoint"},
        "secrets": set(), "forbidden_secrets": set(),
    },
    "express_nested_routers": {
        # /api -> v2 -> orders is three levels of mounting; each level adds its prefix
        "modules": {"order"},
        "endpoints": {("GET", "/api/v2/orders/"), ("POST", "/api/v2/orders/:id/cancel")},
        "auth_yes": {("POST", "/api/v2/orders/:id/cancel")}, "auth_no": set(), "roles": set(),
        "entities": set(), "fields": set(), "frontend_routes": set(), "route_components": set(),
        "forbidden_paths": set(), "secrets": set(), "forbidden_secrets": set(),
    },
    "vue_lazy_routes": {
        # the component name is in the file name for lazy imports (import('./views/InvoiceList.vue'))
        "modules": {"invoice"},
        "endpoints": set(), "auth_yes": set(), "auth_no": set(), "roles": set(),
        "entities": set(), "fields": set(),
        "frontend_routes": {"/invoices", "/invoices/:id"},
        "route_components": {"InvoiceList", "InvoiceDetail"},
        "forbidden_paths": set(), "secrets": set(), "forbidden_secrets": set(),
    },
    "spring_multiline": {
        # annotations split over several lines; the resource is 'cart' (CartController), not the
        # namespace segment 'shop' that also appears in the path
        "modules": {"cart"},
        "endpoints": {("GET", "/api/shop/carts/{cartId}"), ("POST", "/api/shop/carts/{cartId}/items")},
        "auth_yes": {("POST", "/api/shop/carts/{cartId}/items")}, "auth_no": set(), "roles": {"CUSTOMER"},
        "entities": set(), "fields": set(), "frontend_routes": set(), "route_components": set(),
        "forbidden_paths": set(), "secrets": set(), "forbidden_secrets": set(),
    },
    "secrets_and_binaries": {
        # environment references and os.getenv are not secrets; a literal api_key is; binaries are skipped
        "modules": set(),
        "endpoints": set(), "auth_yes": set(), "auth_no": set(), "roles": set(),
        "entities": set(), "fields": set(), "frontend_routes": set(), "route_components": set(),
        "forbidden_paths": set(),
        # YAML secrets are named by their full path, so the team can find them (external -> api_key)
        "secrets": {"external.api_key"},
        # config.yml's password is ${DB_PASSWORD}; settings.py reads os.environ and os.getenv
        "forbidden_secrets": {"password", "database.password", "db_password", "secret_key"},
    },
}
