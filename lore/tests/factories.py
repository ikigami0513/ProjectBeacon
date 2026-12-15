"""Factories for fictional encyclopedia taxonomies. Never used outside automated tests."""

import factory

from lore.models import EntityCategory, EntityTag, RelationType


class EntityCategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = EntityCategory
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Catégorie fictive {n}")


class EntityTagFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = EntityTag
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Étiquette fictive {n}")


class RelationTypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = RelationType
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Relation fictive {n}")
    inverse_name = factory.LazyAttribute(lambda relation: f"Inverse de {relation.name}")
