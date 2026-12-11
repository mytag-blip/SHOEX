"""Web SSR Routers (Storefront, Auth, Admin Portal) for SHOEX."""
from app.routers.web import admin, auth, store

__all__ = ["admin", "auth", "store"]
