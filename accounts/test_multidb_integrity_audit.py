from django.test import SimpleTestCase

from accounts.management.commands.audit_multidb_integrity import Command


def resolve_model_path(model, path):
    current = model
    for part in path.split("__"):
        field = current._meta.get_field(part)
        current = field.related_model if field.is_relation else current
    return field


class MultiDatabaseIntegrityAuditDefinitionTests(SimpleTestCase):
    def test_every_reference_source_field_exists(self):
        for source, source_alias, field, target, target_alias, company_path in Command.REFERENCES:
            with self.subTest(source=source.__name__, field=field):
                source._meta.get_field(field)

    def test_every_reference_target_has_a_company_path(self):
        for source, source_alias, field, target, target_alias, company_path in Command.REFERENCES:
            with self.subTest(target=target.__name__):
                target_path = Command.TARGET_COMPANY_PATHS.get(target, "company_id")
                resolve_model_path(target, target_path)

    def test_every_source_tenant_path_is_valid(self):
        for source, source_alias, field, target, target_alias, company_path in Command.REFERENCES:
            if company_path:
                with self.subTest(source=source.__name__, path=company_path):
                    resolve_model_path(source, company_path)

    def test_reference_definitions_are_unique(self):
        self.assertEqual(len(Command.REFERENCES), len(set(Command.REFERENCES)))

    def test_company_scoped_models_expose_company_id(self):
        for model, alias in Command.COMPANY_SCOPED_MODELS:
            with self.subTest(model=model.__name__, alias=alias):
                model._meta.get_field("company_id")
