class StockFlowRouter:

    route_app_labels = {
        'catalog': 'catalog',
        'inventory': 'inventory',
        'crm': 'crm',
        'sales': 'sales',
        'purchases': 'purchases',
    }

    def db_for_read(self, model, **hints):
        return self.route_app_labels.get(model._meta.app_label)

    def db_for_write(self, model, **hints):
        return self.route_app_labels.get(model._meta.app_label)

    def allow_relation(self, obj1, obj2, **hints):
        return obj1._state.db == obj2._state.db

    def allow_migrate(self, db, app_label, model_name=None, **hints):

        if app_label in self.route_app_labels:
            return db == self.route_app_labels[app_label]

        # Audit events belong to the core database only.
        if app_label == 'auditlog':
            return db == 'default'

        if db in self.route_app_labels.values():
            return False

        return None