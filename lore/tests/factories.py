"""Factories for fictional encyclopedia taxonomies. Never used outside automated tests."""

import factory

from accounts.tests.factories import UserFactory
from lore.models import (
    Entity,
    EntityCategory,
    EntityRelation,
    EntityTag,
    RelationType,
    Work,
    WorkAppearance,
)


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


class EntityFactory(factory.django.DjangoModelFactory):
    """Fictional entity, ``DRAFT`` by default.

    Use ``EntityFactory(tags=[tag])`` or ``EntityFactory(documents=[document])`` to attach
    related rows.
    """

    class Meta:
        model = Entity
        skip_postgeneration_save = True

    name = factory.Sequence(lambda n: f"Fiche fictive {n}")
    category = factory.SubFactory(EntityCategoryFactory)
    created_by = factory.SubFactory(UserFactory)

    @factory.post_generation
    def tags(self, create, extracted, **kwargs):
        if create and extracted:
            self.tags.set(extracted)

    @factory.post_generation
    def documents(self, create, extracted, **kwargs):
        if create and extracted:
            self.documents.set(extracted)


class EntityRelationFactory(factory.django.DjangoModelFactory):
    """Fictional relation between two distinct entities."""

    class Meta:
        model = EntityRelation

    source = factory.SubFactory(EntityFactory)
    relation_type = factory.SubFactory(RelationTypeFactory)
    target = factory.SubFactory(EntityFactory)


class WorkFactory(factory.django.DjangoModelFactory):
    """Fictional work, without cover document by default."""

    class Meta:
        model = Work

    title = factory.Sequence(lambda n: f"Œuvre fictive {n}")


class WorkAppearanceFactory(factory.django.DjangoModelFactory):
    """Fictional appearance of an entity in a work."""

    class Meta:
        model = WorkAppearance

    work = factory.SubFactory(WorkFactory)
    entity = factory.SubFactory(EntityFactory)
