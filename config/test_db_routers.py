from types import SimpleNamespace

from django.test import SimpleTestCase

from config.db_routers import StockFlowRouter


def model_for(app_label):
    return SimpleNamespace(_meta=SimpleNamespace(app_label=app_label))


def instance_from(database):
    return SimpleNamespace(_state=SimpleNamespace(db=database))


class StockFlowRouterTests(SimpleTestCase):
    def setUp(self):
        self.router = StockFlowRouter()

    def test_business_apps_route_to_their_own_databases(self):
        for app_label, database in self.router.route_app_labels.items():
            with self.subTest(app_label=app_label):
                self.assertEqual(self.router.db_for_read(model_for(app_label)), database)
                self.assertEqual(self.router.db_for_write(model_for(app_label)), database)

    def test_unmapped_apps_use_django_default_fallback(self):
        self.assertIsNone(self.router.db_for_read(model_for("accounts")))
        self.assertIsNone(self.router.db_for_write(model_for("auth")))

    def test_same_database_relations_are_allowed(self):
        self.assertIs(
            self.router.allow_relation(instance_from("default"), instance_from("default")),
            True,
        )

    def test_cross_database_relations_are_rejected(self):
        self.assertIs(
            self.router.allow_relation(instance_from("default"), instance_from("catalog")),
            False,
        )

    def test_relation_with_unsaved_instance_is_deferred_to_django(self):
        persisted_company = instance_from("default")
        unsaved_user = instance_from(None)

        self.assertIsNone(self.router.allow_relation(persisted_company, unsaved_user))
        self.assertIsNone(self.router.allow_relation(unsaved_user, persisted_company))

    def test_two_unsaved_instances_defer_relation_decision(self):
        self.assertIsNone(
            self.router.allow_relation(instance_from(None), instance_from(None))
        )

    def test_business_migrations_are_restricted_to_their_database(self):
        for app_label, database in self.router.route_app_labels.items():
            with self.subTest(app_label=app_label):
                self.assertIs(self.router.allow_migrate(database, app_label), True)
                for other_database in self.router.route_app_labels.values():
                    if other_database != database:
                        self.assertIs(
                            self.router.allow_migrate(other_database, app_label),
                            False,
                        )

    def test_auditlog_migrations_only_run_on_default(self):
        self.assertIs(self.router.allow_migrate("default", "auditlog"), True)
        for database in self.router.route_app_labels.values():
            with self.subTest(database=database):
                self.assertIs(self.router.allow_migrate(database, "auditlog"), False)

    def test_unmapped_app_migrations_are_blocked_on_business_databases(self):
        for database in self.router.route_app_labels.values():
            with self.subTest(database=database):
                self.assertIs(self.router.allow_migrate(database, "auth"), False)

    def test_unmapped_app_migrations_defer_on_default_database(self):
        self.assertIsNone(self.router.allow_migrate("default", "auth"))
