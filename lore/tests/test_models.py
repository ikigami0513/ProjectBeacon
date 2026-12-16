import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from lore.models import CanonStatus, EntityCategory, EntityTag, RelationType
from lore.tests.factories import EntityCategoryFactory, EntityTagFactory, RelationTypeFactory

pytestmark = pytest.mark.django_db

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
