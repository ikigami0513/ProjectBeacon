import pytest
from django.contrib import admin
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from unfold.admin import ModelAdmin, TabularInline

from accounts.tests.factories import UserFactory
from documents.tests.factories import DocumentFactory
from lore.admin import (
    EntityWorkAppearanceInline,
    OutgoingRelationInline,
    WorkEntityAppearanceInline,
)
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

INLINE_PREFIX = "outgoing_relations"
ENTITY_APPEARANCE_PREFIX = "work_appearances"
WORK_APPEARANCE_PREFIX = "appearances"
DUPLICATE_APPEARANCE = "Cette fiche apparaît déjà dans cette œuvre."

ADMIN_PAGES = [
    "admin:lore_entity_changelist",
    "admin:lore_entity_add",
    "admin:lore_entityrelation_changelist",
    "admin:lore_entityrelation_add",
    "admin:lore_entitycategory_changelist",
    "admin:lore_entitycategory_add",
    "admin:lore_entitytag_changelist",
    "admin:lore_entitytag_add",
    "admin:lore_relationtype_changelist",
    "admin:lore_relationtype_add",
    "admin:lore_work_changelist",
    "admin:lore_work_add",
]


@pytest.fixture
def staff_author_client(client):
    client.force_login(UserFactory(username="staff-author", is_staff=True, is_superuser=True))
    return client


@pytest.mark.parametrize(
    "model", [Entity, EntityCategory, EntityTag, RelationType, EntityRelation, Work]
)
def test_models_use_unfold_admin(model):
    assert isinstance(admin.site._registry[model], ModelAdmin)


@pytest.mark.parametrize("url_name", ADMIN_PAGES)
def test_admin_pages_render_for_staff_author(staff_author_client, url_name):
    entity = EntityFactory(tags=[EntityTagFactory()], documents=[DocumentFactory()])
    EntityRelationFactory(source=entity, note="Note fictive")
    WorkAppearanceFactory(entity=entity, work__cover_document=DocumentFactory())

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


def inline_data(*rows, initial=0, prefix=INLINE_PREFIX):
    """Management form and rows of an inline (the outgoing relations by default)."""
    data = {
        f"{prefix}-TOTAL_FORMS": len(rows),
        f"{prefix}-INITIAL_FORMS": initial,
        f"{prefix}-MIN_NUM_FORMS": 0,
        f"{prefix}-MAX_NUM_FORMS": 1000,
    }
    for index, row in enumerate(rows):
        data.update({f"{prefix}-{index}-{key}": value for key, value in row.items()})
    return data


def relation_row(relation_type, target, note=""):
    return {"relation_type": relation_type.pk, "target": target.pk, "note": note}


def entity_form_data(category, *relation_rows, **overrides):
    data = {
        **inline_data(*relation_rows),
        **inline_data(prefix=ENTITY_APPEARANCE_PREFIX),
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


# --------------------------------------------------------------------------------------------
# EntityRelation: inline on the entity form
# --------------------------------------------------------------------------------------------


def inline_errors(response, prefix=INLINE_PREFIX):
    """Every error of the inline formset with ``prefix`` (forms and non-form), flattened."""
    (formset,) = [
        wrapper.formset
        for wrapper in response.context["inline_admin_formsets"]
        if wrapper.formset.prefix == prefix
    ]
    errors = list(formset.non_form_errors())
    for form_errors in formset.errors:
        for messages in form_errors.values():
            errors.extend(messages)
    return errors


def test_entity_admin_has_relation_then_appearance_inlines():
    model_admin = admin.site._registry[Entity]

    assert model_admin.inlines == (OutgoingRelationInline, EntityWorkAppearanceInline)
    assert issubclass(OutgoingRelationInline, TabularInline)
    assert OutgoingRelationInline.model is EntityRelation
    assert OutgoingRelationInline.fk_name == "source"
    assert OutgoingRelationInline.extra == 0
    assert OutgoingRelationInline.autocomplete_fields == ("target",)


def test_entity_change_form_renders_the_inline(staff_author_client):
    relation = EntityRelationFactory(note="Note fictive de relation")

    response = staff_author_client.get(
        reverse("admin:lore_entity_change", args=[relation.source.pk])
    )

    assert response.status_code == 200
    html = response.content.decode()
    assert "Relations sortantes" in html or "relations sortantes" in html
    assert "Note fictive de relation" in html


def test_inline_rows_do_not_reload_their_relations(staff_author_client):
    def captured_queries(count):
        entity = EntityFactory()
        for _ in range(count):
            EntityRelationFactory(source=entity)
        with CaptureQueriesContext(connection) as queries:
            staff_author_client.get(reverse("admin:lore_entity_change", args=[entity.pk]))
        return len(queries)

    # Two per row remain, both from the form widgets: the type choices and the selected target.
    assert captured_queries(6) - captured_queries(1) == 2 * 5


def test_create_entity_with_outgoing_relations(staff_author_client):
    category, relation_type = EntityCategoryFactory(), RelationTypeFactory()
    first, second = EntityFactory(), EntityFactory()

    response = staff_author_client.post(
        reverse("admin:lore_entity_add"),
        entity_form_data(
            category,
            relation_row(relation_type, first, note="Note fictive"),
            relation_row(relation_type, second),
        ),
    )

    assert response.status_code == 302, inline_errors(response)
    entity = Entity.objects.get(name="Fiche fictive")
    assert set(entity.outgoing_relations.values_list("relation_type", "target", "note")) == {
        (relation_type.pk, first.pk, "Note fictive"),
        (relation_type.pk, second.pk, ""),
    }


def test_duplicate_rows_are_refused_when_creating_an_entity(staff_author_client):
    category, relation_type, target = (
        EntityCategoryFactory(),
        RelationTypeFactory(),
        EntityFactory(),
    )
    row = relation_row(relation_type, target)

    response = staff_author_client.post(
        reverse("admin:lore_entity_add"), entity_form_data(category, row, row)
    )

    assert response.status_code == 200
    errors = inline_errors(response)
    assert "Cette relation existe déjà entre ces deux fiches." in errors
    assert not any("relation_type" in error for error in errors)
    assert not Entity.objects.filter(name="Fiche fictive").exists()
    assert not EntityRelation.objects.exists()


def change_entity(client, entity, *rows, initial=0, appearance_rows=(), appearance_initial=0):
    data = entity_form_data(entity.category, name=entity.name, slug=entity.slug)
    data.update(inline_data(*rows, initial=initial))
    data.update(
        inline_data(*appearance_rows, initial=appearance_initial, prefix=ENTITY_APPEARANCE_PREFIX)
    )
    return client.post(reverse("admin:lore_entity_change", args=[entity.pk]), data)


def test_self_relation_is_refused_in_the_inline(staff_author_client):
    entity = EntityFactory()

    response = change_entity(
        staff_author_client, entity, relation_row(RelationTypeFactory(), entity)
    )

    assert response.status_code == 200
    assert "Une fiche ne peut pas être reliée à elle-même." in inline_errors(response)
    assert not EntityRelation.objects.exists()


def test_duplicate_of_a_stored_relation_is_refused_in_the_inline(staff_author_client):
    existing = EntityRelationFactory()
    stored_row = {"id": existing.pk, **relation_row(existing.relation_type, existing.target)}

    response = change_entity(
        staff_author_client,
        existing.source,
        stored_row,
        relation_row(existing.relation_type, existing.target),
        initial=1,
    )

    assert response.status_code == 200
    assert inline_errors(response)
    assert EntityRelation.objects.count() == 1


def test_new_duplicate_row_is_refused_in_the_inline(staff_author_client):
    existing = EntityRelationFactory()

    response = change_entity(
        staff_author_client, existing.source, relation_row(existing.relation_type, existing.target)
    )

    assert response.status_code == 200
    assert "Cette relation existe déjà entre ces deux fiches." in inline_errors(response)
    assert EntityRelation.objects.count() == 1


# --------------------------------------------------------------------------------------------
# EntityRelation: dedicated admin
# --------------------------------------------------------------------------------------------


def test_entity_relation_admin_configuration():
    model_admin = admin.site._registry[EntityRelation]

    assert model_admin.autocomplete_fields == ("source", "target")
    assert model_admin.search_fields == ("source__name", "target__name")
    assert model_admin.list_filter == ("relation_type",)


@pytest.mark.parametrize("side", ["source", "target"])
def test_relations_can_be_searched_by_either_entity_name(staff_author_client, side):
    expected = EntityRelationFactory(**{f"{side}__name": "Forêt fictive"})
    EntityRelationFactory()

    response = staff_author_client.get(
        reverse("admin:lore_entityrelation_changelist"), {"q": "Forêt"}
    )

    assert list(response.context["cl"].queryset) == [expected]


def test_relations_can_be_filtered_by_type(staff_author_client):
    expected = EntityRelationFactory()
    EntityRelationFactory()

    response = staff_author_client.get(
        reverse("admin:lore_entityrelation_changelist"),
        {"relation_type__id__exact": expected.relation_type.pk},
    )

    changelist = response.context["cl"]
    assert changelist.has_filters
    assert list(changelist.queryset) == [expected]


def test_relation_list_shows_every_status_to_authors(staff_author_client):
    relations = [
        EntityRelationFactory(
            source__canon_status=status, target__canon_status=status, source__name=f"S {status}"
        )
        for status in CanonStatus.values
    ]

    response = staff_author_client.get(reverse("admin:lore_entityrelation_changelist"))

    assert set(response.context["cl"].queryset) == set(relations)
    assert "S DRAFT" in response.content.decode()


def test_create_relation_from_the_dedicated_admin(staff_author_client):
    source, target, relation_type = EntityFactory(), EntityFactory(), RelationTypeFactory()

    response = staff_author_client.post(
        reverse("admin:lore_entityrelation_add"),
        {"source": source.pk, "relation_type": relation_type.pk, "target": target.pk, "note": ""},
    )

    assert response.status_code == 302, response.context["adminform"].form.errors
    assert EntityRelation.objects.get().target == target


@pytest.mark.parametrize("case", ["self", "duplicate"])
def test_dedicated_admin_refuses_invalid_relations(staff_author_client, case):
    existing = EntityRelationFactory()
    target = existing.source if case == "self" else existing.target

    response = staff_author_client.post(
        reverse("admin:lore_entityrelation_add"),
        {
            "source": existing.source.pk,
            "relation_type": existing.relation_type.pk,
            "target": target.pk,
            "note": "",
        },
    )

    assert response.status_code == 200
    assert response.context["adminform"].form.errors
    assert EntityRelation.objects.count() == 1


# --------------------------------------------------------------------------------------------
# Work and WorkAppearance
# --------------------------------------------------------------------------------------------


def appearance_row(other, role_label="", notes=""):
    """Row of an appearance inline; ``other`` is the work or the entity, depending on the side."""
    field = "work" if isinstance(other, Work) else "entity"
    return {field: other.pk, "role_label": role_label, "work_notes_markdown": notes}


def work_form_data(*rows, initial=0, **overrides):
    data = {
        **inline_data(*rows, initial=initial, prefix=WORK_APPEARANCE_PREFIX),
        "title": "Œuvre fictive",
        "slug": "",
        "medium": WorkMedium.NOVEL,
        "status": WorkStatus.CONCEPT,
        "summary": "",
        "cover_document": "",
    }
    data.update(overrides)
    return data


def test_work_admin_configuration():
    model_admin = admin.site._registry[Work]

    assert "title" in model_admin.search_fields
    assert model_admin.inlines == (WorkEntityAppearanceInline,)
    assert WorkAppearance not in admin.site._registry


@pytest.mark.parametrize(
    ("inline", "autocomplete"),
    [(WorkEntityAppearanceInline, ("entity",)), (EntityWorkAppearanceInline, ("work",))],
)
def test_appearance_inlines_configuration(inline, autocomplete):
    assert issubclass(inline, TabularInline)
    assert inline.model is WorkAppearance
    assert inline.extra == 0
    assert inline.autocomplete_fields == autocomplete


def test_work_search_matches_title(staff_author_client):
    expected = WorkFactory(title="Forêt fictive")
    WorkFactory(title="Gamma fictif")

    response = staff_author_client.get(reverse("admin:lore_work_changelist"), {"q": "Forêt"})

    assert list(response.context["cl"].queryset) == [expected]


def test_work_autocomplete_answers_for_the_entity_inline(staff_author_client):
    work = WorkFactory(title="Forêt fictive")

    response = staff_author_client.get(
        reverse("admin:autocomplete"),
        {
            "term": "Forêt",
            "app_label": "lore",
            "model_name": "workappearance",
            "field_name": "work",
        },
    )

    assert response.status_code == 200
    assert [result["id"] for result in response.json()["results"]] == [str(work.pk)]


def test_create_work_with_appearances(staff_author_client):
    first, second = EntityFactory(), EntityFactory()
    cover = DocumentFactory()

    response = staff_author_client.post(
        reverse("admin:lore_work_add"),
        work_form_data(
            appearance_row(first, role_label="Antagoniste", notes="État **fictif**"),
            appearance_row(second),
            cover_document=cover.pk,
        ),
    )

    assert response.status_code == 302, inline_errors(response, WORK_APPEARANCE_PREFIX)
    work = Work.objects.get()
    assert (work.slug, work.medium, work.status) == (
        "oeuvre-fictive",
        WorkMedium.NOVEL,
        WorkStatus.CONCEPT,
    )
    assert work.cover_document == cover
    assert set(work.appearances.values_list("entity", "role_label", "work_notes_markdown")) == {
        (first.pk, "Antagoniste", "État **fictif**"),
        (second.pk, "", ""),
    }


def test_work_change_form_renders_the_inline(staff_author_client):
    appearance = WorkAppearanceFactory(entity__name="Fiche visible", role_label="Rôle fictif")

    response = staff_author_client.get(reverse("admin:lore_work_change", args=[appearance.work.pk]))

    assert response.status_code == 200
    html = response.content.decode()
    assert "Apparitions" in html or "apparitions" in html
    assert "Rôle fictif" in html
    assert "Fiche visible" in html


def test_entity_change_form_renders_both_inlines(staff_author_client):
    entity = EntityFactory()
    EntityRelationFactory(source=entity, note="Note fictive de relation")
    WorkAppearanceFactory(entity=entity, work__title="Œuvre visible", role_label="Rôle fictif")

    response = staff_author_client.get(reverse("admin:lore_entity_change", args=[entity.pk]))

    assert response.status_code == 200
    html = response.content.decode()
    assert "Note fictive de relation" in html
    assert "Rôle fictif" in html
    assert "Œuvre visible" in html
    assert html.index("Note fictive de relation") < html.index("Rôle fictif")


def test_entity_inline_creates_appearances(staff_author_client):
    entity, work = EntityFactory(), WorkFactory()

    response = change_entity(
        staff_author_client, entity, appearance_rows=[appearance_row(work, role_label="Mentor")]
    )

    assert response.status_code == 302, inline_errors(response, ENTITY_APPEARANCE_PREFIX)
    assert list(entity.work_appearances.values_list("work", "role_label")) == [(work.pk, "Mentor")]


@pytest.mark.parametrize("stored", [False, True])
def test_duplicate_appearance_is_refused_in_the_work_inline(staff_author_client, stored):
    entity = EntityFactory()
    if stored:
        existing = WorkAppearanceFactory(entity=entity)
        work = existing.work
        rows = [{"id": existing.pk, **appearance_row(entity)}, appearance_row(entity)]
        initial = 1
        url = reverse("admin:lore_work_change", args=[work.pk])
        data = work_form_data(*rows, initial=initial, title=work.title, slug=work.slug)
    else:
        url = reverse("admin:lore_work_add")
        data = work_form_data(appearance_row(entity), appearance_row(entity))

    response = staff_author_client.post(url, data)

    assert response.status_code == 200
    errors = inline_errors(response, WORK_APPEARANCE_PREFIX)
    assert DUPLICATE_APPEARANCE in errors
    assert not any("entity" in error or "work" in error for error in errors)
    assert WorkAppearance.objects.count() == (1 if stored else 0)
    assert Work.objects.count() == (1 if stored else 0)


@pytest.mark.parametrize("case", ["two_new_rows", "stored"])
def test_duplicate_appearance_is_refused_in_the_entity_inline(staff_author_client, case):
    existing = WorkAppearanceFactory()
    entity, work = existing.entity, existing.work
    if case == "stored":
        response = change_entity(
            staff_author_client,
            entity,
            appearance_rows=[{"id": existing.pk, **appearance_row(work)}, appearance_row(work)],
            appearance_initial=1,
        )
    else:
        response = change_entity(
            staff_author_client,
            entity,
            appearance_rows=[appearance_row(work), appearance_row(work)],
        )

    assert response.status_code == 200
    errors = inline_errors(response, ENTITY_APPEARANCE_PREFIX)
    assert DUPLICATE_APPEARANCE in errors
    assert not any("entity" in error or "work" in error for error in errors)
    assert WorkAppearance.objects.count() == 1


def test_new_appearance_duplicating_the_database_is_refused(staff_author_client):
    """A single new row against a stored appearance: checked by the model constraint."""
    existing = WorkAppearanceFactory()

    response = change_entity(
        staff_author_client, existing.entity, appearance_rows=[appearance_row(existing.work)]
    )

    assert response.status_code == 200
    assert DUPLICATE_APPEARANCE in inline_errors(response, ENTITY_APPEARANCE_PREFIX)
    assert WorkAppearance.objects.count() == 1


def test_work_inline_rows_do_not_reload_their_relations(staff_author_client):
    def captured_queries(count):
        work = WorkFactory()
        for _ in range(count):
            WorkAppearanceFactory(work=work)
        with CaptureQueriesContext(connection) as queries:
            staff_author_client.get(reverse("admin:lore_work_change", args=[work.pk]))
        return len(queries)

    # One per row remains, from the form widget: the selected entity of the autocomplete.
    assert captured_queries(6) - captured_queries(1) == 1 * 5


def test_entity_appearance_rows_do_not_reload_their_relations(staff_author_client):
    def captured_queries(count):
        entity = EntityFactory()
        for _ in range(count):
            WorkAppearanceFactory(entity=entity)
        with CaptureQueriesContext(connection) as queries:
            staff_author_client.get(reverse("admin:lore_entity_change", args=[entity.pk]))
        return len(queries)

    # One per row remains, from the form widget: the selected work of the autocomplete.
    assert captured_queries(6) - captured_queries(1) == 1 * 5
