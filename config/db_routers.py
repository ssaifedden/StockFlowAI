class StockFlowRouter:
    """Route each business app to its owning database."""

    route_app_labels = {
        "catalog": "catalog",
        "inventory": "inventory",
        "crm": "crm",
        "sales": "sales",
        "purchases": "purchases",
    }

    def db_for_read(self, model, **hints):
        return self.route_app_labels.get(model._meta.app_label)

    def db_for_write(self, model, **hints):
        return self.route_app_labels.get(model._meta.app_label)

    def allow_relation(self, obj1, obj2, **hints):
        def database_for(obj):
            database = obj._state.db
            if database is not None:
                return database

            # Unsaved instances have no _state.db yet. Resolve their intended
            # destination from the same app routing policy used by db_for_write.
            return self.route_app_labels.get(obj._meta.app_label, "default")

        return database_for(obj1) == database_for(obj2)

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        routed_database = self.route_app_labels.get(app_label)
        if routed_database is not None:
            return db == routed_database

        # Audit events belong to the core database only.
        if app_label == "auditlog":
            return db == "default"

        # Business databases must not receive core Django tables or tables
        # belonging to apps without an explicit route.
        if db in self.route_app_labels.values():
            return False

        # Let Django decide for the default database and any future
        # non-business aliases.
        return None
