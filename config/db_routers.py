class StockFlowRouter:
    """Route each business app to its owning database.

    Unmapped Django/core apps fall back to Django's normal default-database
    behavior. Cross-database relations between persisted objects are rejected,
    while relations involving an unsaved object are left to Django's normal
    save-time routing and constraint checks.
    """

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
        db1 = obj1._state.db
        db2 = obj2._state.db

        # Django checks relations when assigning an already-loaded object to
        # a new, unsaved model instance. In that case one alias is None; do
        # not reject the assignment before Django has a chance to route save().
        if db1 is None or db2 is None:
            return None

        return db1 == db2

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
