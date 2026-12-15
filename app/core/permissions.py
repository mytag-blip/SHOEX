"""
Staff roles for the /admin portal.

- admin            : everything
- staff_warehouse  : products, variants, colour images, categories, demand forecast, inventory export
- staff_support    : orders, COD risk, e-mail logs, reviews, customers, order/customer/review exports

Rules are path based and checked on the server for every /admin request (require_admin_session);
the sidebar only hides links the role cannot open. "/admin" (the dashboard) is matched exactly, every
other entry also covers its sub-paths (/admin/orders -> /admin/orders/12/update).
"""
from __future__ import annotations

ADMIN = "admin"
STAFF_WAREHOUSE = "staff_warehouse"
STAFF_SUPPORT = "staff_support"
CUSTOMER = "customer"

STAFF_ROLES = frozenset({ADMIN, STAFF_WAREHOUSE, STAFF_SUPPORT})
ALL_ROLES = (CUSTOMER, ADMIN, STAFF_WAREHOUSE, STAFF_SUPPORT)

ROLE_LABELS = {
    ADMIN: "Quản trị viên",
    STAFF_WAREHOUSE: "Nhân viên kho",
    STAFF_SUPPORT: "Nhân viên CSKH",
    CUSTOMER: "Khách hàng",
}

_COMMON = ("/admin", "/admin/reports", "/admin/roadmap")
ROLE_PATHS: dict[str, tuple[str, ...]] = {
    STAFF_WAREHOUSE: _COMMON + (
        "/admin/products", "/admin/categories", "/admin/inventory-forecast", "/admin/export/inventory",
    ),
    STAFF_SUPPORT: _COMMON + (
        "/admin/orders", "/admin/order-logs", "/admin/cod-risk", "/admin/reviews", "/admin/customers",
        "/admin/export/orders", "/admin/export/customers", "/admin/export/reviews",
    ),
}


def is_staff(role: str | None) -> bool:
    return (role or "") in STAFF_ROLES


def can_access(role: str | None, path: str) -> bool:
    if role == ADMIN:
        return True
    allowed = ROLE_PATHS.get(role or "")
    if not allowed:
        return False
    path = path.rstrip("/") or "/"
    for prefix in allowed:
        if prefix == "/admin":
            if path == "/admin":
                return True
        elif path == prefix or path.startswith(prefix + "/"):
            return True
    return False
