import pytest
from django.contrib import admin
from django.urls import reverse
from unfold.admin import ModelAdmin

from accounts.tests.factories import UserFactory
from documents.tests.factories import DocumentFactory
from lore.models import CanonStatus, Entity, EntityCategory, EntityTag, RelationType
from lore.tests.factories import (
    EntityCategoryFactory,
    EntityFactory,
    EntityTagFactory,
    RelationTypeFactory,
)

pytestmark = pytest.mark.django_db

ADMIN_PAGES = [
    "admin:lore_entity_changelist",
    "admin:lore_entity_add",
    "admin:lore_entitycategory_changelist",
    "admin:lore_entitycategory_add",
    "admin:lore_entitytag_changelist",
    "admin:lore_entitytag_add",
    "admin:lore_relationtype_changelist",
    "admin:lore_relationtype_add",
]


@pytest.fixture
def staff_author_client(client):
    client.force_login(UserFactory(username="staff-author", is_staff=True, is_superuser=True))
    return client


@pytest.mark.parametrize("model", [Entity, EntityCategory, EntityTag, RelationType])
def test_models_use_unfold_admin(model):
    assert isinstance(admin.site._registry[model], ModelAdmin)


@pytest.mark.parametrize("url_name", ADMIN_PAGES)
def test_admin_pages_render_for_staff_author(staff_author_client, url_name):
    EntityFactory(tags=[EntityTagFactory()], documents=[DocumentFactory()])
    RelationTypeFactory()

    assert staff_author_client.get(reverse(url_name)).status_code == 200


@pytest.mark.parametrize("url_name", ADMIN_PAGES)
def test_staff_reader_is_redirected_to_admin_login(client, url_name):
    client.force_login(UserFactory(reader=True, is_staff=True))

    response = client.get(reverse(url_name))

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("admin:login"))


def test_admin_app_section_is_french(staff_author_client):
    html = staff_author_client.get(reverse("admin:index")).content.decode()

    assert "Encyclopédie" in html
    assert "Types de relations" in html
    assert "Fiches" in html


def test_create_category_generates_slug(staff_author_client):
    response = staff_author_client.post(
        reverse("admin:lore_entitycategory_add"),
        {"name": "Peuple fictif", "slug": "", "icon": "", "color": "#A1B2C3", "sort_order": 2},
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    category = EntityCategory.objects.get()
    assert (category.slug, category.color, category.sort_order) == ("peuple-fictif", "#A1B2C3", 2)


def test_create_category_with_invalid_color_shows_french_error(staff_author_client):
    response = staff_author_client.post(
        reverse("admin:lore_entitycategory_add"),
        {"name": "Peuple fictif", "slug": "", "icon": "", "color": "rouge", "sort_order": 0},
    )

    assert response.status_code == 200
    errors = response.context["adminform"].form.errors["color"]
    assert any("couleur hexadécimale" in error for error in errors)
    assert not EntityCategory.objects.exists()


def test_create_tag_generates_slug(staff_author_client):
    response = staff_author_client.post(
        reverse("admin:lore_entitytag_add"), {"name": "Secret fictif", "slug": ""}
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    assert EntityTag.objects.get().slug == "secret-fictif"


def test_create_relation_type(staff_author_client):
    response = staff_author_client.post(
        reverse("admin:lore_relationtype_add"),
        {"name": "Allié fictif de", "inverse_name": "Allié fictif de"},
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    relation_type = RelationType.objects.get()
    assert relation_type.inverse_name == "Allié fictif de"
    assert relation_type.is_hierarchical is False


def test_sort_order_is_editable_from_the_category_list(staff_author_client):
    first = EntityCategoryFactory(name="Alpha", sort_order=0)
    second = EntityCategoryFactory(name="Bêta", sort_order=1)

    response = staff_author_client.post(
        reverse("admin:lore_entitycategory_changelist"),
        {
            "form-TOTAL_FORMS": 2,
            "form-INITIAL_FORMS": 2,
            "form-0-id": first.pk,
            "form-0-sort_order": 5,
            # Not an editable column: must be ignored.
            "form-0-name": "Nom injecté",
            "form-1-id": second.pk,
            "form-1-sort_order": 1,
            "_save": "Enregistrer",
        },
    )

    assert response.status_code == 302
    assert list(EntityCategory.objects.values_list("name", "sort_order")) == [
        ("Bêta", 1),
        ("Alpha", 5),
    ]


@pytest.mark.parametrize(
    ("factory", "url_name"),
    [
        (EntityCategoryFactory, "admin:lore_entitycategory_changelist"),
        (EntityTagFactory, "admin:lore_entitytag_changelist"),
        (RelationTypeFactory, "admin:lore_relationtype_changelist"),
    ],
)
def test_admin_search_matches_name(staff_author_client, factory, url_name):
    # Accented on purpose: the slug ("foret-fictive") must not be what matches.
    expected = factory(name="Forêt fictive")
    factory(name="Gamma fictif")

    response = staff_author_client.get(reverse(url_name), {"q": "Forêt"})

    assert list(response.context["cl"].queryset) == [expected]


def test_relation_types_can_be_filtered_by_hierarchical(staff_author_client):
    expected = RelationTypeFactory(is_hierarchical=True)
    RelationTypeFactory(is_hierarchical=False)

    response = staff_author_client.get(
        reverse("admin:lore_relationtype_changelist"), {"is_hierarchical__exact": "1"}
    )

    changelist = response.context["cl"]
    assert changelist.has_filters
    assert list(changelist.queryset) == [expected]


# --------------------------------------------------------------------------------------------
# Entity
# --------------------------------------------------------------------------------------------


def entity_form_data(category, **overrides):
    data = {
        "name": "Fiche fictive",
        "slug": "",
        "aliases": "",
        "category": category.pk,
        "canon_status": CanonStatus.DRAFT,
        "summary": "",
        "body_markdown": "",
        "custom_attributes": "",
        "cover_document": "",
        "author_notes": "Notes fictives.",
    }
    data.update(overrides)
    return data


def test_create_entity_sets_created_by_and_stores_empty_json(staff_author_client):
    category = EntityCategoryFactory()

    response = staff_author_client.post(
        reverse("admin:lore_entity_add"), entity_form_data(category)
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    entity = Entity.objects.get()
    assert entity.created_by.username == "staff-author"
    assert entity.slug == "fiche-fictive"
    assert (entity.aliases, entity.custom_attributes) == ([], [])
    assert entity.author_notes == "Notes fictives."


def test_create_entity_with_json_null_stores_empty_lists(staff_author_client):
    category = EntityCategoryFactory()

    response = staff_author_client.post(
        reverse("admin:lore_entity_add"),
        entity_form_data(category, aliases="null", custom_attributes="null"),
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    entity = Entity.objects.get()
    assert (entity.aliases, entity.custom_attributes) == ([], [])


def test_create_entity_with_relations_and_clean_aliases(staff_author_client):
    category, tag, document = EntityCategoryFactory(), EntityTagFactory(), DocumentFactory()

    response = staff_author_client.post(
        reverse("admin:lore_entity_add"),
        entity_form_data(
            category,
            aliases='["  Surnom fictif  "]',
            custom_attributes='[{"key": "Population", "value": "Inconnue"}]',
            canon_status=CanonStatus.CANON,
            tags=[tag.pk],
            documents=[document.pk],
            cover_document=document.pk,
        ),
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    entity = Entity.objects.get()
    assert entity.aliases == ["Surnom fictif"]
    assert entity.custom_attributes == [{"key": "Population", "value": "Inconnue"}]
    assert (list(entity.tags.all()), list(entity.documents.all())) == ([tag], [document])
    assert entity.cover_document == document


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("aliases", '{"alias": "Surnom"}', "doivent être une liste"),
        ("aliases", '["Surnom", "surnom "]', "en double"),
        ("aliases", '["fiche FICTIVE"]', "identique au nom"),
        ("custom_attributes", '{"key": "A", "value": "B"}', "doivent être une liste"),
        ("custom_attributes", '[{"key": "A"}]', "exactement"),
    ],
)
def test_invalid_json_shows_french_error(staff_author_client, field, value, message):
    category = EntityCategoryFactory()

    response = staff_author_client.post(
        reverse("admin:lore_entity_add"), entity_form_data(category, **{field: value})
    )

    assert response.status_code == 200
    errors = response.context["adminform"].form.errors[field]
    assert any(message in error for error in errors), errors
    assert not Entity.objects.exists()


def test_change_by_another_author_keeps_created_by(staff_author_client):
    creator = UserFactory(username="creator")
    entity = EntityFactory(created_by=creator, aliases=["Surnom"])

    response = staff_author_client.post(
        reverse("admin:lore_entity_change", args=[entity.pk]),
        entity_form_data(
            entity.category,
            name="Nom modifié",
            slug=entity.slug,
            aliases="",
            created_by=UserFactory(username="intruder").pk,
        ),
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    entity.refresh_from_db()
    assert entity.name == "Nom modifié"
    assert entity.created_by == creator
    assert entity.aliases == []


def test_entity_admin_configuration():
    model_admin = admin.site._registry[Entity]

    assert model_admin.filter_horizontal == ("tags", "documents")
    assert model_admin.list_filter == ("category", "canon_status", "tags")
    assert "created_by" in model_admin.readonly_fields


def test_entities_can_be_filtered_by_status_category_and_tag(staff_author_client):
    tag = EntityTagFactory()
    expected = EntityFactory(canon_status=CanonStatus.CANON, tags=[tag])
    EntityFactory(canon_status=CanonStatus.CANON, category=expected.category)
    EntityFactory(canon_status=CanonStatus.DRAFT, tags=[tag])

    response = staff_author_client.get(
        reverse("admin:lore_entity_changelist"),
        {
            "canon_status__exact": CanonStatus.CANON,
            "category__id__exact": expected.category.pk,
            "tags__id__exact": tag.pk,
        },
    )

    changelist = response.context["cl"]
    assert changelist.has_filters
    assert list(changelist.queryset) == [expected]


def test_admin_shows_every_status_to_authors(staff_author_client):
    entities = [EntityFactory(canon_status=status) for status in CanonStatus.values]

    response = staff_author_client.get(reverse("admin:lore_entity_changelist"))

    assert set(response.context["cl"].queryset) == set(entities)
