import pytest
from django.contrib import admin
from django.urls import reverse
from unfold.admin import ModelAdmin

from accounts.tests.factories import UserFactory
from lore.models import EntityCategory, EntityTag, RelationType
from lore.tests.factories import EntityCategoryFactory, EntityTagFactory, RelationTypeFactory

pytestmark = pytest.mark.django_db

ADMIN_PAGES = [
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


@pytest.mark.parametrize("model", [EntityCategory, EntityTag, RelationType])
def test_models_use_unfold_admin(model):
    assert isinstance(admin.site._registry[model], ModelAdmin)


@pytest.mark.parametrize("url_name", ADMIN_PAGES)
def test_admin_pages_render_for_staff_author(staff_author_client, url_name):
    EntityCategoryFactory()
    EntityTagFactory()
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
