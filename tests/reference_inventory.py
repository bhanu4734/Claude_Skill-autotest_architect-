"""Hand-written reference inventories for the validation fixtures.

REFERENCE covers the first four fixtures. The tool was developed against those while they were being
written, so their results are a development measure, not a held-out one.

HELD_OUT covers four applications written after the engine stabilised, with their references written
before the tool was run on them. Those results are the honest accuracy measure. Where the tool
cannot see something by design (for example a global route prefix set in main.ts), the reference
records the value the source actually declares, and the miss is reported, not hidden.
"""

REFERENCE = {
    "crud_flask": {
        "modules": {"department", "employee", "leave"},
        "endpoints": {  # (METHOD, path)
            ("GET", "/api/employees/"),
            ("POST", "/api/employees/"),
            ("PUT", "/api/employees/<int:employee_id>"),
            ("DELETE", "/api/employees/<int:employee_id>"),
        },
        "auth_yes": {("POST", "/api/employees/"), ("PUT", "/api/employees/<int:employee_id>"),
                     ("DELETE", "/api/employees/<int:employee_id>")},
        "entities": {"departments", "employees", "leave_requests"},
        "fields": {("employee-form", "full_name"), ("employee-form", "email"), ("employee-form", "salary"),
                   ("employee-form", "nickname"), ("EmployeeCreate", "full_name"), ("EmployeeCreate", "email"),
                   ("EmployeeCreate", "salary"), ("EmployeeCreate", "department_id"), ("EmployeeCreate", "nickname")},
        "workflow_states": {"PENDING", "APPROVED", "REJECTED"},
        "rules": {"Salary cannot be negative", "Employee not found"},
        "secrets": {"auth.secret_key"},  # the full YAML path of the key
    },
    "fullstack_express_react": {
        "modules": {"invoice", "customer"},
        "endpoints": {
            ("GET", "/api/invoices/"), ("GET", "/api/invoices/:id"), ("POST", "/api/invoices/"),
            ("POST", "/api/invoices/:id/approve"), ("DELETE", "/api/invoices/:id"),
            ("GET", "/api/customers/"), ("POST", "/api/customers/"),
        },
        "auth_yes": {("GET", "/api/invoices/"), ("GET", "/api/invoices/:id"), ("POST", "/api/invoices/"),
                     ("POST", "/api/invoices/:id/approve")},
        "entities": {"invoices", "customers"},
        "fields": {("InvoiceForm form", "number"), ("InvoiceForm form", "total"), ("InvoiceForm form", "notes")},
        "workflow_states": {"DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "PAID"},
        "rules": {"Invoice total must be greater than zero", "Invoice id is required"},
        "secrets": set(),
    },
    "spring_angular": {
        "modules": {"order"},
        "endpoints": {
            ("GET", "/api/v1/orders"), ("GET", "/api/v1/orders/{id}"), ("POST", "/api/v1/orders"),
            ("POST", "/api/v1/orders/{id}/approve"),
        },
        "auth_yes": {("POST", "/api/v1/orders"), ("POST", "/api/v1/orders/{id}/approve")},
        "entities": {"orders"},
        "fields": {("OrderRequest", "reference"), ("OrderRequest", "quantity"), ("OrderRequest", "contactEmail"),
                   ("OrderRequest", "notes")},
        "workflow_states": {"PENDING", "APPROVED", "REJECTED", "SHIPPED"},
        "rules": {"Quantity exceeds the maximum allowed per order"},
        "secrets": {"password"},
    },
    "erp_django": {
        "modules": {"hr", "finance", "sale"},
        "endpoints": {
            ("ANY", "/hr/departments"), ("ANY", "/api/hr/employees/"),
            ("ANY", "/api/finance/invoices/"), ("ANY", "/api/finance/invoices/<int:pk>/approve/"),
        },
        "auth_yes": {("ANY", "/api/finance/invoices/<int:pk>/approve/"), ("ANY", "/hr/departments")},
        "entities": {"department", "employee", "invoice", "customer"},
        "fields": set(),
        "workflow_states": set(),
        "rules": {"Employee full name is required", "Invoice amount must be positive"},
        "secrets": set(),
    },
}

HELD_OUT = {
    "nest_vue_mongo": {
        "modules": {"patient"},
        # served paths: main.ts calls app.setGlobalPrefix('api'), so every route is under /api
        "endpoints": {("GET", "/api/patients"), ("GET", "/api/patients/:id"), ("POST", "/api/patients"),
                      ("DELETE", "/api/patients/:id")},
        "auth_yes": {("POST", "/api/patients"), ("DELETE", "/api/patients/:id")},
        "roles": {"admin"},
        "entities": {"Patient"},
        "fields": {("CreatePatientDto", "name"), ("CreatePatientDto", "email"), ("CreatePatientDto", "age"),
                   ("PatientForm form", "name"), ("PatientForm form", "email"), ("PatientForm form", "age")},
        "rules": {"Patient not found"},
        "workflow_states": set(),
        "secrets": set(),
        "frontend_routes": {"/patients", "/patients/new"},
        # baseline run (before the fix) missed the global prefix: endpoints were reported as /patients.
        "known_misses": set(),
    },
    "aspnet_sqlserver": {
        "modules": {"order", "product"},
        "endpoints": {("GET", "/api/orders"), ("GET", "/api/orders/{id}"), ("POST", "/api/orders"),
                      ("POST", "/api/orders/{id}/cancel"), ("GET", "/api/products"), ("PUT", "/api/products/{id}")},
        "auth_yes": {("POST", "/api/orders"), ("POST", "/api/orders/{id}/cancel"), ("PUT", "/api/products/{id}")},
        "auth_no": {("GET", "/api/products")},  # declared [AllowAnonymous]
        "roles": {"Clerk", "Admin"},
        "entities": {"Order", "Product"},
        "fields": {("CreateOrderRequest", "OrderNumber"), ("CreateOrderRequest", "CustomerName"),
                   ("order-form", "customerName"), ("order-form", "priority")},
        "rules": {"Order total must be positive"},
        "workflow_states": {"Draft", "Submitted", "Shipped", "Cancelled"},
        "secrets": {"password"},
        "frontend_routes": set(),
        "known_misses": set(),
    },
    "ruby_react_unsupported": {
        "modules": {"user"},
        "endpoints": set(),                    # Ruby is not analysed: no endpoints are expected from this tool
        "auth_yes": set(),
        "roles": set(),
        "entities": set(),
        "fields": set(),
        "rules": set(),
        "workflow_states": set(),
        "secrets": set(),
        "frontend_routes": {"/users"},
        "limitation_contains": "Ruby",
        "known_misses": {"Ruby backend endpoints (unanalysed language)"},
    },
    "erp_flask_large": {
        "modules": {"sales", "inventory", "hr"},
        "endpoints": {
            ("GET", "/api/sales/customers"), ("POST", "/api/sales/customers"),
            ("GET", "/api/sales/orders"), ("POST", "/api/sales/orders"),
            ("POST", "/api/sales/orders/<int:order_id>/confirm"), ("POST", "/api/sales/orders/<int:order_id>/cancel"),
            ("GET", "/api/inventory/products"), ("POST", "/api/inventory/products"),
            ("POST", "/api/inventory/movements"),
            ("GET", "/api/hr/employees"), ("POST", "/api/hr/leave-requests"),
            ("PUT", "/api/hr/leave-requests/<int:req_id>"),
        },
        "auth_yes": {("POST", "/api/sales/orders"), ("POST", "/api/sales/orders/<int:order_id>/confirm"),
                     ("POST", "/api/hr/leave-requests")},
        "roles": set(),
        "entities": {"customers", "orders", "products", "stock_movements", "employees", "leave_requests"},
        "fields": {("CustomerCreate", "name"), ("CustomerCreate", "email")},
        "rules": {"Order must contain at least one line", "Stock cannot go negative"},
        "workflow_states": {"DRAFT", "CONFIRMED", "CANCELLED"},
        "secrets": set(),
        "frontend_routes": set(),
        "known_misses": set(),
    },
}
