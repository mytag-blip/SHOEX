"""FastAPI Routers package for SHOEX (split into REST API and Web SSR layers)."""
from app.routers.api import orders as api_orders, products as api_products
from app.routers.web import admin as web_admin, auth as web_auth, store as web_store

__all__ = [
    "api_orders",
    "api_products",
    "web_admin",
    "web_auth",
    "web_store",
]
