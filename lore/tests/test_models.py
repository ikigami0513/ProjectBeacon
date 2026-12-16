import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import ProtectedError

from accounts.tests.factories import UserFactory
from documents.models import Document
from documents.tests.factories import DocumentFactory
from lore.models import (
    CanonStatus,
    Entity,
    EntityCategory,
    EntityRelation,
    EntityTag,
    RelationType,
    Work,
    WorkAppearance,
    WorkMedium,
    WorkStatus,
)
from lore.tests.factories import (
    EntityCategoryFactory,
    EntityFactory,
    EntityRelationFactory,
    EntityTagFactory,
    RelationTypeFactory,
    WorkAppearanceFactory,
    WorkFactory,
)

pytestmark = pytest.mark.django_db


def build_entity(**kwargs) -> Entity:
    """Unsaved entity whose foreign keys exist, so ``full_clean()`` only reports what is tested."""
    kwargs.setdefault("category", EntityCategoryFactory())
    kwargs.setdefault("created_by", UserFactory())
    return EntityFactory.build(**kwargs)


SLUGGED_MODELS = [(EntityCategory, "categorie"), (EntityTag, "etiquette")]
ALL_MODELS = [EntityCategory, EntityTag, RelationType]


# --------------------------------------------------------------------------------------------
# CanonStatus
# --------------------------------------------------------------------------------------------


def test_canon_status_values_and_labels_in_order():
    assert CanonStatus.choices == [
        ("CANON", "Canon établi"),
        ("DRAFT", "Brouillon"),
        ("HYPOTHESIS", "Hypothèse / Piste"),
        ("RETCON", "Retcon / Obsolète"),
    ]


# --------------------------------------------------------------------------------------------
# Field definitions, str and French labels
# --------------------------------------------------------------------------------------------


def test_category_field_definitions():
    meta = EntityCategory._meta
    name, slug = meta.get_field("name"), meta.get_field("slug")
    icon, color = meta.get_field("icon"), meta.get_field("color")

    assert (name.max_length, name.unique) == (80, True)
    assert (slug.max_length, slug.unique, slug.blank) == (90, True, True)
    assert (icon.max_length, icon.blank) == (50, True)
    assert (color.max_length, color.default) == (7, "#64748b")
    assert meta.get_field("sort_order").default == 0


def test_tag_field_definitions():
    name, slug = EntityTag._meta.get_field("name"), EntityTag._meta.get_field("slug")

    assert (name.max_length, name.unique) == (80, True)
    assert (slug.max_length, slug.unique, slug.blank) == (90, True, True)


def test_relation_type_field_definitions():
    meta = RelationType._meta
    name, inverse_name = meta.get_field("name"), meta.get_field("inverse_name")

    assert (name.max_length, name.unique) == (100, True)
    assert (inverse_name.max_length, inverse_name.unique, inverse_name.blank) == (100, False, False)
    assert not any(field.name == "slug" for field in meta.get_fields())


@pytest.mark.parametrize("model", ALL_MODELS)
def test_str_is_name(model):
    assert str(model(name="Nom fictif")) == "Nom fictif"


@pytest.mark.parametrize(
    ("model", "singular", "plural"),
    [
        (EntityCategory, "catégorie", "catégories"),
        (EntityTag, "étiquette", "étiquettes"),
        (RelationType, "type de relation", "types de relations"),
    ],
)
def test_verbose_names_are_french(model, singular, plural):
    assert (model._meta.verbose_name, model._meta.verbose_name_plural) == (singular, plural)


@pytest.mark.parametrize(
    ("model", "labels"),
    [
        (
            EntityCategory,
            {
                "name": "nom",
                "slug": "identifiant",
                "icon": "icône",
                "color": "couleur",
                "sort_order": "ordre d'affichage",
            },
        ),
        (EntityTag, {"name": "nom", "slug": "identifiant"}),
        (
            RelationType,
            {
                "name": "libellé direct",
                "inverse_name": "libellé inverse",
                "is_hierarchical": "hiérarchique",
            },
        ),
    ],
)
def test_field_labels_are_french(model, labels):
    assert {name: model._meta.get_field(name).verbose_name for name in labels} == labels


# --------------------------------------------------------------------------------------------
# Slugs (EntityCategory and EntityTag)
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("model", "_fallback"), SLUGGED_MODELS)
def test_slug_generated_from_name(model, _fallback):
    assert model.objects.create(name="Forêt d'Émeraude").slug == "foret-demeraude"


@pytest.mark.parametrize(("model", "_fallback"), SLUGGED_MODELS)
@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Cœur fictif", "coeur-fictif"),
        ("ŒUVRE FICTIVE", "oeuvre-fictive"),
        ("Præfet fictif", "praefet-fictif"),
        ("Æther fictif", "aether-fictif"),
    ],
)
def test_slug_spells_out_ligatures(model, _fallback, name, expected):
    assert model.objects.create(name=name).slug == expected


@pytest.mark.parametrize(("model", "_fallback"), SLUGGED_MODELS)
def test_provided_slug_is_kept(model, _fallback):
    assert model.objects.create(name="Nom fictif", slug="mon-slug").slug == "mon-slug"


@pytest.mark.parametrize(("model", "_fallback"), SLUGGED_MODELS)
def test_slug_collisions_get_numbered_suffixes(model, _fallback):
    model.objects.create(name="Référence")
    second = model.objects.create(name="Reference")
    third = model.objects.create(name="REFERENCE")

    assert (second.slug, third.slug) == ("reference-2", "reference-3")


@pytest.mark.parametrize(("model", "fallback"), SLUGGED_MODELS)
def test_slug_falls_back_for_non_latin_name(model, fallback):
    first = model.objects.create(name="東京")
    second = model.objects.create(name="Ωμέγα")

    assert (first.slug, second.slug) == (fallback, f"{fallback}-2")


@pytest.mark.parametrize(("model", "_fallback"), SLUGGED_MODELS)
def test_slug_is_kept_on_rename(model, _fallback):
    instance = model.objects.create(name="Ancien nom")
    instance.name = "Nouveau nom"
    instance.save()

    instance.refresh_from_db()
    assert instance.slug == "ancien-nom"


@pytest.mark.parametrize(("model", "_fallback"), SLUGGED_MODELS)
def test_cleared_slug_is_regenerated_without_suffix(model, _fallback):
    """The instance must not collide with its own row."""
    instance = model.objects.create(name="Nom fictif")
    instance.slug = ""
    instance.save()

    instance.refresh_from_db()
    assert instance.slug == "nom-fictif"


@pytest.mark.parametrize(("model", "_fallback"), SLUGGED_MODELS)
def test_long_name_slug_fits_max_length(model, _fallback):
    """80 characters may expand past 90 once slugified (``œ`` gives two letters)."""
    first = model.objects.create(name="œ" * 80)
    second = model.objects.create(name="Œ" * 80)

    assert first.slug == "oe" * 45
    assert second.slug == "oe" * 44 + "-2"


# --------------------------------------------------------------------------------------------
# EntityCategory sort order
# --------------------------------------------------------------------------------------------


def test_negative_sort_order_is_refused():
    with pytest.raises(ValidationError) as excinfo:
        EntityCategoryFactory.build(sort_order=-1).full_clean()

    assert "sort_order" in excinfo.value.message_dict


# --------------------------------------------------------------------------------------------
# EntityCategory colour
# --------------------------------------------------------------------------------------------


def test_category_color_defaults_to_slate():
    assert EntityCategory.objects.create(name="Catégorie fictive").color == "#64748b"


@pytest.mark.parametrize("color", ["rouge", "#12345", "#gggggg", "64748b", "#1234567"])
def test_invalid_color_is_refused_in_french(color):
    category = EntityCategoryFactory.build(color=color)

    with pytest.raises(ValidationError) as excinfo:
        category.full_clean()

    errors = excinfo.value.message_dict["color"]
    assert any("couleur hexadécimale" in error for error in errors)


@pytest.mark.parametrize("color", ["#64748b", "#A1B2C3", "#aBcDeF"])
def test_valid_color_is_accepted(color):
    EntityCategoryFactory.build(color=color).full_clean()


# --------------------------------------------------------------------------------------------
# Uniqueness
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("factory", [EntityCategoryFactory, EntityTagFactory, RelationTypeFactory])
def test_duplicate_name_is_refused_by_full_clean(factory):
    factory(name="Doublon fictif")

    with pytest.raises(ValidationError) as excinfo:
        factory.build(name="Doublon fictif").full_clean()

    assert "name" in excinfo.value.message_dict


@pytest.mark.parametrize(
    ("model", "first", "second"),
    [
        (EntityCategory, {"slug": "premier"}, {"slug": "second"}),
        (EntityTag, {"slug": "premier"}, {"slug": "second"}),
        (RelationType, {"inverse_name": "Inverse"}, {"inverse_name": "Inverse"}),
    ],
)
def test_duplicate_name_is_refused_by_database(model, first, second):
    model.objects.create(name="Doublon fictif", **first)

    with pytest.raises(IntegrityError), transaction.atomic():
        model.objects.create(name="Doublon fictif", **second)


# --------------------------------------------------------------------------------------------
# RelationType
# --------------------------------------------------------------------------------------------


def test_relation_type_empty_inverse_name_is_refused():
    with pytest.raises(ValidationError) as excinfo:
        RelationType(name="Membre fictif de", inverse_name="").full_clean()

    assert "inverse_name" in excinfo.value.message_dict


def test_relation_type_inverse_name_may_equal_name():
    RelationType(name="Allié fictif de", inverse_name="Allié fictif de").full_clean()


def test_relation_type_inverse_name_is_not_unique():
    RelationTypeFactory(name="Premier lien", inverse_name="Lien commun")
    other = RelationType(name="Second lien", inverse_name="Lien commun")

    other.full_clean()
    other.save()


def test_relation_type_is_not_hierarchical_by_default():
    assert RelationType.objects.create(name="Lien", inverse_name="Lien").is_hierarchical is False


# --------------------------------------------------------------------------------------------
# Default ordering
# --------------------------------------------------------------------------------------------


def test_categories_ordered_by_sort_order_then_name():
    EntityCategoryFactory(name="Bêta", sort_order=1)
    EntityCategoryFactory(name="Alpha", sort_order=1)
    EntityCategoryFactory(name="Zêta", sort_order=0)

    assert [c.name for c in EntityCategory.objects.all()] == ["Zêta", "Alpha", "Bêta"]


def test_tags_ordered_by_name():
    for name in ("Gamma", "Alpha", "Bêta"):
        EntityTagFactory(name=name)

    assert [t.name for t in EntityTag.objects.all()] == ["Alpha", "Bêta", "Gamma"]


def test_relation_types_ordered_by_name():
    for name in ("Gamma", "Alpha", "Bêta"):
        RelationTypeFactory(name=name)

    assert [r.name for r in RelationType.objects.all()] == ["Alpha", "Bêta", "Gamma"]


# --------------------------------------------------------------------------------------------
# Entity: fields, labels, deletion rules
# --------------------------------------------------------------------------------------------


def test_entity_field_definitions():
    meta = Entity._meta
    name, slug = meta.get_field("name"), meta.get_field("slug")
    canon_status = meta.get_field("canon_status")

    assert (name.max_length, name.db_index) == (200, True)
    assert (slug.max_length, slug.unique, slug.blank) == (210, True, True)
    assert (canon_status.max_length, canon_status.default) == (15, CanonStatus.DRAFT)
    assert canon_status.choices == CanonStatus.choices
    for field_name in ("aliases", "custom_attributes"):
        field = meta.get_field(field_name)
        assert (field.default, field.blank, field.null) == (list, True, False)
    for field_name in ("summary", "body_markdown", "author_notes"):
        assert meta.get_field(field_name).blank is True


@pytest.mark.parametrize(
    ("field_name", "model", "on_delete", "related_name", "null"),
    [
        ("category", EntityCategory, models.PROTECT, "entities", False),
        ("cover_document", Document, models.SET_NULL, "cover_for_entities", True),
        ("created_by", get_user_model(), models.PROTECT, "created_entities", False),
    ],
)
def test_entity_foreign_keys(field_name, model, on_delete, related_name, null):
    field = Entity._meta.get_field(field_name)

    assert field.related_model is model
    assert field.remote_field.on_delete is on_delete
    assert field.remote_field.related_name == related_name
    assert (field.null, field.blank) == (null, null)


@pytest.mark.parametrize(("field_name", "model"), [("tags", EntityTag), ("documents", Document)])
def test_entity_many_to_many(field_name, model):
    field = Entity._meta.get_field(field_name)

    assert field.related_model is model
    assert field.remote_field.related_name == "entities"
    assert field.blank is True


def test_entity_verbose_names_and_labels_are_french():
    meta = Entity._meta

    assert (meta.verbose_name, meta.verbose_name_plural) == ("fiche", "fiches")
    fields = [*meta.fields, *meta.many_to_many]
    assert {field.name: field.verbose_name for field in fields} == {
        "id": "ID",
        "name": "nom",
        "slug": "identifiant",
        "aliases": "alias",
        "category": "catégorie",
        "tags": "étiquettes",
        "canon_status": "statut canonique",
        "summary": "résumé",
        "body_markdown": "contenu (Markdown)",
        "author_notes": "notes d'auteur",
        "custom_attributes": "attributs personnalisés",
        "cover_document": "document de couverture",
        "documents": "documents rattachés",
        "created_by": "créée par",
        "created_at": "créée le",
        "updated_at": "modifiée le",
    }


def test_entity_defaults_and_str():
    entity = EntityFactory(name="Fiche fictive")

    entity.refresh_from_db()
    assert str(entity) == "Fiche fictive"
    assert entity.canon_status == CanonStatus.DRAFT
    assert (entity.aliases, entity.custom_attributes) == ([], [])
    assert entity.created_at is not None
    assert entity.updated_at is not None


def test_deleting_used_category_is_protected():
    entity = EntityFactory()

    with pytest.raises(ProtectedError):
        entity.category.delete()


def test_deleting_creator_is_protected():
    entity = EntityFactory()

    with pytest.raises(ProtectedError):
        entity.created_by.delete()


def test_deleting_cover_document_sets_it_to_none():
    document = DocumentFactory()
    entity = EntityFactory(cover_document=document)

    document.delete()

    entity.refresh_from_db()
    assert entity.cover_document is None


def test_entity_documents_and_tags_reverse_relations():
    document, tag = DocumentFactory(), EntityTagFactory()
    entity = EntityFactory(documents=[document], tags=[tag])

    assert list(document.entities.all()) == [entity]
    assert list(tag.entities.all()) == [entity]


def test_entities_ordered_by_name_then_pk():
    first_beta = EntityFactory(name="Bêta")
    alpha = EntityFactory(name="Alpha")
    second_beta = EntityFactory(name="Bêta")

    assert list(Entity.objects.all()) == [alpha, first_beta, second_beta]


# --------------------------------------------------------------------------------------------
# Entity: slug
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "expected"),
    [("Cœur fictif", "coeur-fictif"), ("Forêt d'Émeraude", "foret-demeraude")],
)
def test_entity_slug_generated_from_name(name, expected):
    assert EntityFactory(name=name).slug == expected


def test_entity_slug_is_unique_and_falls_back():
    first, second = EntityFactory(name="Doublon"), EntityFactory(name="DOUBLON")
    non_latin, other = EntityFactory(name="東京"), EntityFactory(name="Ωμέγα")

    assert (first.slug, second.slug) == ("doublon", "doublon-2")
    assert (non_latin.slug, other.slug) == ("fiche", "fiche-2")


def test_entity_provided_slug_is_kept():
    assert EntityFactory(name="Nom fictif", slug="mon-slug").slug == "mon-slug"


def test_entity_long_name_slug_fits_max_length():
    entity = EntityFactory(name="œ" * 200)

    assert entity.slug == "oe" * 105


# --------------------------------------------------------------------------------------------
# Entity: aliases
# --------------------------------------------------------------------------------------------


def test_valid_aliases_are_stripped():
    entity = build_entity(name="Nom fictif", aliases=["  Surnom ", "Titre\t", "Autre surnom"])

    entity.full_clean()

    assert entity.aliases == ["Surnom", "Titre", "Autre surnom"]


@pytest.mark.parametrize(
    ("aliases", "message"),
    [
        ("Surnom", "doivent être une liste"),
        ({"alias": "Surnom"}, "doivent être une liste"),
        (["Surnom", 3], "n° 2 doit être un texte"),
        (["Surnom", None], "n° 2 doit être un texte"),
        (["Surnom", "   "], "n° 2 est vide"),
        ([""], "n° 1 est vide"),
        (["Surnom", "SURNOM"], "en double"),
        (["Surnom", " surnom "], "en double"),
        (["nom FICTIF"], "identique au nom"),
        ([" Nom fictif "], "identique au nom"),
    ],
)
def test_invalid_aliases_are_refused_in_french(aliases, message):
    entity = build_entity(name="Nom fictif", aliases=aliases)

    with pytest.raises(ValidationError) as excinfo:
        entity.full_clean()

    errors = excinfo.value.message_dict["aliases"]
    assert any(message in error for error in errors), errors


# --------------------------------------------------------------------------------------------
# Entity: custom attributes
# --------------------------------------------------------------------------------------------


def test_valid_custom_attributes_are_accepted():
    attributes = [{"key": "Population", "value": "Inconnue"}, {"key": "Climat", "value": ""}]
    entity = build_entity(custom_attributes=attributes)

    entity.full_clean()

    assert entity.custom_attributes == attributes


@pytest.mark.parametrize(
    ("attributes", "message"),
    [
        ({"key": "Population", "value": "Inconnue"}, "doivent être une liste"),
        ("Population", "doivent être une liste"),
        (["Population"], "n° 1 doit avoir exactement"),
        ([{"key": "Population"}], "n° 1 doit avoir exactement"),
        ([{"value": "Inconnue"}], "n° 1 doit avoir exactement"),
        ([{"key": "A", "value": "B", "extra": "C"}], "n° 1 doit avoir exactement"),
        ([{"key": "A", "value": "B"}, {"key": 3, "value": "B"}], "attribut n° 2 doit être"),
        ([{"key": "  ", "value": "B"}], "texte non vide"),
        ([{"key": "Population", "value": 12}], "La valeur (« value »)"),
        ([{"key": "Population", "value": None}], "La valeur (« value »)"),
    ],
)
def test_invalid_custom_attributes_are_refused_in_french(attributes, message):
    entity = build_entity(custom_attributes=attributes)

    with pytest.raises(ValidationError) as excinfo:
        entity.full_clean()

    errors = excinfo.value.message_dict["custom_attributes"]
    assert any(message in error for error in errors), errors


def test_aliases_and_custom_attributes_errors_are_reported_together():
    entity = build_entity(aliases="x", custom_attributes="y")

    with pytest.raises(ValidationError) as excinfo:
        entity.full_clean()

    assert {"aliases", "custom_attributes"} <= set(excinfo.value.message_dict)


def test_cleared_json_fields_become_empty_lists():
    entity = build_entity(aliases=None, custom_attributes=None)

    entity.full_clean()

    assert (entity.aliases, entity.custom_attributes) == ([], [])


# --------------------------------------------------------------------------------------------
# EntityRelation
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field_name", "model", "on_delete", "related_name"),
    [
        ("source", Entity, models.CASCADE, "outgoing_relations"),
        ("target", Entity, models.CASCADE, "incoming_relations"),
        ("relation_type", RelationType, models.PROTECT, None),
    ],
)
def test_relation_foreign_keys(field_name, model, on_delete, related_name):
    field = EntityRelation._meta.get_field(field_name)

    assert field.related_model is model
    assert field.remote_field.on_delete is on_delete
    assert field.remote_field.related_name == related_name
    assert (field.null, field.blank) == (False, False)


def test_relation_note_field_and_french_labels():
    meta = EntityRelation._meta
    note = meta.get_field("note")

    assert isinstance(note, models.CharField)
    assert (note.max_length, note.blank, note.null) == (255, True, False)
    assert (meta.verbose_name, meta.verbose_name_plural) == ("relation", "relations")
    assert {name: meta.get_field(name).verbose_name for name in ("source", "target")} == {
        "source": "fiche source",
        "target": "fiche cible",
    }
    assert meta.get_field("relation_type").verbose_name == "type de relation"


def test_relation_unique_constraint_is_named():
    (constraint,) = EntityRelation._meta.constraints

    assert isinstance(constraint, models.UniqueConstraint)
    assert constraint.fields == ("source", "relation_type", "target")
    assert constraint.name == "lore_entityrelation_unique_source_type_target"


def test_relation_str_names_both_entities_and_type():
    relation = EntityRelationFactory(
        source__name="Alpha", target__name="Bêta", relation_type__name="Situé fictif dans"
    )

    assert str(relation) == "Alpha — Situé fictif dans — Bêta"


def test_valid_relation_passes_full_clean():
    EntityRelation(
        source=EntityFactory(), target=EntityFactory(), relation_type=RelationTypeFactory()
    ).full_clean()


def test_self_relation_is_refused_in_french():
    entity = EntityFactory()
    relation = EntityRelation(source=entity, target=entity, relation_type=RelationTypeFactory())

    with pytest.raises(ValidationError) as excinfo:
        relation.full_clean()

    (error,) = excinfo.value.error_dict["target"]
    assert error.messages == ["Une fiche ne peut pas être reliée à elle-même."]
    assert error.code == "self_relation"


def test_empty_source_and_target_are_not_a_self_relation():
    relation = EntityRelation(relation_type=RelationTypeFactory())

    with pytest.raises(ValidationError) as excinfo:
        relation.full_clean()

    messages = excinfo.value.message_dict
    assert {"source", "target"} <= set(messages)
    assert not any("elle-même" in error for errors in messages.values() for error in errors)


def test_empty_source_and_target_pass_clean():
    EntityRelation(relation_type=RelationTypeFactory()).clean()


def test_duplicate_relation_is_refused_by_full_clean():
    existing = EntityRelationFactory()
    duplicate = EntityRelation(
        source=existing.source, relation_type=existing.relation_type, target=existing.target
    )

    with pytest.raises(ValidationError) as excinfo:
        duplicate.full_clean()

    assert "Cette relation existe déjà entre ces deux fiches." in excinfo.value.messages


def test_duplicate_relation_is_refused_by_database():
    existing = EntityRelationFactory()

    with pytest.raises(IntegrityError), transaction.atomic():
        EntityRelation.objects.create(
            source=existing.source, relation_type=existing.relation_type, target=existing.target
        )


def test_same_pair_with_another_type_or_direction_is_allowed():
    existing = EntityRelationFactory()

    EntityRelationFactory(
        source=existing.source, target=existing.target, relation_type=RelationTypeFactory()
    )
    EntityRelationFactory(
        source=existing.target, target=existing.source, relation_type=existing.relation_type
    )

    assert EntityRelation.objects.count() == 3


def test_deleting_an_entity_deletes_its_relations_both_ways():
    entity = EntityFactory()
    EntityRelationFactory(source=entity)
    EntityRelationFactory(target=entity)
    kept = EntityRelationFactory()

    entity.delete()

    assert list(EntityRelation.objects.all()) == [kept]


def test_deleting_used_relation_type_is_protected():
    relation = EntityRelationFactory()

    with pytest.raises(ProtectedError):
        relation.relation_type.delete()


def test_entity_relation_reverse_accessors():
    relation = EntityRelationFactory()

    assert list(relation.source.outgoing_relations.all()) == [relation]
    assert list(relation.target.incoming_relations.all()) == [relation]
    assert not relation.source.incoming_relations.exists()


# --------------------------------------------------------------------------------------------
# Work
# --------------------------------------------------------------------------------------------


def test_work_medium_and_status_choices_in_order():
    assert WorkMedium.choices == [
        ("VIDEO_GAME", "Jeu vidéo"),
        ("NOVEL", "Roman"),
        ("SHORT_STORY", "Nouvelle"),
        ("COMIC", "BD / Manga"),
        ("TABLETOP", "Jeu de rôle / Plateau"),
        ("OTHER", "Autre"),
    ]
    assert WorkStatus.choices == [
        ("CONCEPT", "Concept"),
        ("IN_PROGRESS", "En cours"),
        ("COMPLETED", "Terminée"),
        ("ARCHIVED", "Archivée"),
    ]


def test_work_field_definitions():
    meta = Work._meta
    title, slug = meta.get_field("title"), meta.get_field("slug")
    medium, status = meta.get_field("medium"), meta.get_field("status")
    cover = meta.get_field("cover_document")

    assert (title.max_length, title.unique) == (150, True)
    assert isinstance(slug, models.SlugField)
    assert (slug.max_length, slug.unique) == (160, True)
    assert (medium.max_length, medium.choices, medium.default) == (
        30,
        WorkMedium.choices,
        WorkMedium.VIDEO_GAME,
    )
    assert (status.max_length, status.choices, status.default) == (
        20,
        WorkStatus.choices,
        WorkStatus.IN_PROGRESS,
    )
    assert isinstance(meta.get_field("summary"), models.TextField)
    assert meta.get_field("summary").blank
    assert cover.related_model is Document
    assert cover.remote_field.on_delete is models.SET_NULL
    assert (cover.null, cover.blank) == (True, True)
    assert meta.get_field("created_at").auto_now_add
    assert not any(field.name == "canon_status" for field in meta.get_fields())


def test_work_verbose_names_and_labels_are_french():
    meta = Work._meta

    assert (meta.verbose_name, meta.verbose_name_plural) == ("œuvre", "œuvres")
    labels = {
        name: meta.get_field(name).verbose_name
        for name in ("title", "slug", "medium", "status", "summary", "cover_document")
    }
    assert labels == {
        "title": "titre",
        "slug": "identifiant",
        "medium": "support",
        "status": "état",
        "summary": "résumé",
        "cover_document": "document de couverture",
    }


def test_work_defaults_str_and_ordering():
    second = WorkFactory(title="Bêta fictive")
    first = WorkFactory(title="Alpha fictive")

    assert (first.medium, first.status) == (WorkMedium.VIDEO_GAME, WorkStatus.IN_PROGRESS)
    assert str(first) == "Alpha fictive"
    assert list(Work.objects.all()) == [first, second]


@pytest.mark.parametrize(
    ("title", "expected"),
    [("Chroniques d'Émeraude", "chroniques-demeraude"), ("Cœur fictif", "coeur-fictif")],
)
def test_work_slug_generated_from_title(title, expected):
    assert Work.objects.create(title=title).slug == expected


def test_work_slug_is_unique_falls_back_and_is_kept():
    first = Work.objects.create(title="東京")
    second = Work.objects.create(title="Ωμέγα")
    third = Work.objects.create(title="Titre fictif", slug="mon-slug")

    assert (first.slug, second.slug, third.slug) == ("oeuvre", "oeuvre-2", "mon-slug")
    third.title = "Autre titre"
    third.save()
    third.refresh_from_db()
    assert third.slug == "mon-slug"


def test_work_long_title_slug_fits_max_length():
    first = Work.objects.create(title="œ" * 150)
    second = Work.objects.create(title="Œ" * 150)

    assert first.slug == "oe" * 80
    assert second.slug == "oe" * 79 + "-2"


def test_duplicate_work_title_is_refused():
    WorkFactory(title="Titre fictif")

    with pytest.raises(ValidationError) as excinfo:
        Work(title="Titre fictif", slug="autre").full_clean()
    assert "title" in excinfo.value.message_dict
    with pytest.raises(IntegrityError), transaction.atomic():
        Work.objects.create(title="Titre fictif", slug="autre")


def test_deleting_work_cover_document_sets_it_to_none():
    work = WorkFactory(cover_document=DocumentFactory())

    work.cover_document.delete()

    work.refresh_from_db()
    assert work.cover_document is None


# --------------------------------------------------------------------------------------------
# WorkAppearance
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field_name", "model", "related_name", "label"),
    [("work", Work, "appearances", "œuvre"), ("entity", Entity, "work_appearances", "fiche")],
)
def test_appearance_foreign_keys(field_name, model, related_name, label):
    field = WorkAppearance._meta.get_field(field_name)

    assert field.related_model is model
    assert field.remote_field.on_delete is models.CASCADE
    assert field.remote_field.related_name == related_name
    assert (field.null, field.blank) == (False, False)
    assert field.verbose_name == label


def test_appearance_text_fields_and_french_labels():
    meta = WorkAppearance._meta
    role, notes = meta.get_field("role_label"), meta.get_field("work_notes_markdown")

    assert isinstance(role, models.CharField)
    assert (role.max_length, role.blank) == (100, True)
    assert isinstance(notes, models.TextField)
    assert notes.blank
    assert "Visible des lecteurs" in notes.help_text
    assert (meta.verbose_name, meta.verbose_name_plural) == ("apparition", "apparitions")
    assert (role.verbose_name, notes.verbose_name) == ("rôle", "notes d'apparition (Markdown)")


def test_appearance_unique_constraint_is_named():
    (constraint,) = WorkAppearance._meta.constraints

    assert isinstance(constraint, models.UniqueConstraint)
    assert constraint.fields == ("work", "entity")
    assert constraint.name == "lore_workappearance_unique_work_entity"


def test_appearance_str_names_entity_and_work():
    appearance = WorkAppearanceFactory(entity__name="Alpha", work__title="Œuvre Bêta")

    assert str(appearance) == "Alpha — Œuvre Bêta"


def test_duplicate_appearance_is_refused_by_full_clean():
    existing = WorkAppearanceFactory()

    WorkAppearance(work=existing.work, entity=EntityFactory()).full_clean()
    with pytest.raises(ValidationError) as excinfo:
        WorkAppearance(work=existing.work, entity=existing.entity).full_clean()

    assert excinfo.value.messages == ["Cette fiche apparaît déjà dans cette œuvre."]


def test_duplicate_appearance_is_refused_by_database():
    existing = WorkAppearanceFactory()

    with pytest.raises(IntegrityError), transaction.atomic():
        WorkAppearance.objects.create(work=existing.work, entity=existing.entity)


@pytest.mark.parametrize("deleted", ["work", "entity"])
def test_deleting_work_or_entity_deletes_its_appearances(deleted):
    appearance = WorkAppearanceFactory()
    kept = WorkAppearanceFactory()

    getattr(appearance, deleted).delete()

    assert list(WorkAppearance.objects.all()) == [kept]
    assert Work.objects.count() == (1 if deleted == "work" else 2)


def test_appearance_reverse_accessors():
    appearance = WorkAppearanceFactory()

    assert list(appearance.work.appearances.all()) == [appearance]
    assert list(appearance.entity.work_appearances.all()) == [appearance]
