"""Vault filter and search selectors (ticket 024)."""

import pytest

from documents.models import Document
from documents.services.vault import clean_tag_slugs, list_tags, search_documents
from documents.tests.factories import DocumentFactory, DocumentTagFactory

pytestmark = pytest.mark.django_db


def _titles(queryset) -> list[str]:
    return [document.title for document in queryset]


# --- clean_tag_slugs ---------------------------------------------------------------------------


def test_clean_tag_slugs_drops_empty_and_repeated_values():
    assert clean_tag_slugs(["b", "", "  ", "a", "b", " a "]) == ["b", "a"]


def test_clean_tag_slugs_of_nothing_is_empty():
    assert clean_tag_slugs([]) == []


# --- No filter ---------------------------------------------------------------------------------


def test_no_filter_returns_every_document_in_model_order():
    documents = DocumentFactory.create_batch(3)

    result = list(search_documents())

    assert result == list(Document.objects.all())
    assert set(result) == set(documents)


# --- Tag filter --------------------------------------------------------------------------------


def test_two_tags_are_combined_with_and_without_duplicates():
    carte, croquis, autre = (DocumentTagFactory(name=n) for n in ("Carte", "Croquis", "Autre"))
    both = DocumentFactory(title="Les deux", tags=[carte, croquis, autre])
    DocumentFactory(title="Carte seule", tags=[carte])
    DocumentFactory(title="Croquis seul", tags=[croquis])
    DocumentFactory(title="Sans étiquette")

    result = search_documents(tag_slugs=[carte.slug, croquis.slug])

    assert list(result) == [both]


def test_single_tag_filter():
    carte = DocumentTagFactory(name="Carte")
    tagged = DocumentFactory(title="Carte", tags=[carte])
    DocumentFactory(title="Autre")

    assert list(search_documents(tag_slugs=[carte.slug])) == [tagged]


def test_repeated_and_empty_tag_values_are_ignored():
    carte = DocumentTagFactory(name="Carte")
    tagged = DocumentFactory(tags=[carte])
    DocumentFactory()

    assert list(search_documents(tag_slugs=["", carte.slug, carte.slug, " "])) == [tagged]


def test_only_empty_tag_values_mean_no_filter():
    DocumentFactory.create_batch(2)

    assert search_documents(tag_slugs=["", ""]).count() == 2


def test_unknown_tag_gives_no_result():
    carte = DocumentTagFactory(name="Carte")
    DocumentFactory(tags=[carte])

    assert list(search_documents(tag_slugs=["inconnue"])) == []
    assert list(search_documents(tag_slugs=[carte.slug, "inconnue"])) == []


def test_many_tags_do_not_hit_the_sqlite_join_limit():
    tags = [DocumentTagFactory(name=f"Étiquette {n}") for n in range(70)]
    slugs = [tag.slug for tag in tags]
    every_tag = DocumentFactory(tags=tags)
    DocumentFactory(tags=tags[:-1])

    assert list(search_documents(tag_slugs=slugs)) == [every_tag]
    assert list(search_documents(tag_slugs=[f"inconnue-{n}" for n in range(70)])) == []


# --- Search ------------------------------------------------------------------------------------


def test_search_by_title():
    DocumentFactory(title="Carte du royaume fictif")
    DocumentFactory(title="Autre chose")

    assert _titles(search_documents(query="royaume")) == ["Carte du royaume fictif"]


def test_search_by_notes():
    DocumentFactory(title="A", notes="Ligne une\nmention de la forteresse")
    DocumentFactory(title="B", notes="rien")

    assert _titles(search_documents(query="forteresse")) == ["A"]


def test_search_by_tag_name_without_duplicates():
    first = DocumentTagFactory(name="Carte ancienne")
    second = DocumentTagFactory(name="Carte moderne")
    document = DocumentFactory(title="Atlas", tags=[first, second])
    DocumentFactory(title="Autre", tags=[DocumentTagFactory(name="Portrait")])

    result = list(search_documents(query="carte"))

    assert result == [document]


def test_search_matching_title_notes_and_tags_returns_document_once():
    tag = DocumentTagFactory(name="Dragon")
    document = DocumentFactory(title="Dragon", notes="Un dragon", tags=[tag])

    assert list(search_documents(query="dragon")) == [document]


def test_search_is_case_insensitive_beyond_ascii():
    DocumentFactory(title="Épée de légende")
    DocumentFactory(title="Bouclier")

    assert _titles(search_documents(query="épée")) == ["Épée de légende"]
    assert _titles(search_documents(query="ÉPÉE")) == ["Épée de légende"]


def test_search_in_notes_is_case_insensitive_beyond_ascii():
    DocumentFactory(title="A", notes="Une ÉPÉE ancienne")
    DocumentFactory(title="B", notes="Un bouclier")

    assert _titles(search_documents(query="épée")) == ["A"]


def test_search_keeps_accents_significant():
    DocumentFactory(title="Épée")

    assert list(search_documents(query="epee")) == []


def test_search_is_stripped_and_empty_search_is_ignored():
    DocumentFactory(title="Royaume")
    DocumentFactory(title="Autre")

    assert _titles(search_documents(query="  royaume  ")) == ["Royaume"]
    assert search_documents(query="   ").count() == 2


@pytest.mark.parametrize("special", ["(", "[", ".*", "%", "_", "\\", "a+b", "^$", "?"])
def test_special_characters_are_searched_literally(special):
    DocumentFactory(title="Sans rapport")
    DocumentFactory(title="Autre titre", notes="Rien")

    assert list(search_documents(query=special)) == []


@pytest.mark.parametrize("special", ["(", "[", ".*", "%", "a+b"])
def test_special_characters_match_their_literal_text(special):
    DocumentFactory(title=f"Titre {special} fictif")
    DocumentFactory(title="Titre fictif")

    assert _titles(search_documents(query=special)) == [f"Titre {special} fictif"]


def test_search_is_a_literal_phrase():
    DocumentFactory(title="La tour noire")
    DocumentFactory(title="La noire tour")

    assert _titles(search_documents(query="tour noire")) == ["La tour noire"]


def test_search_and_tags_are_combined_with_and():
    carte = DocumentTagFactory(name="Carte")
    match = DocumentFactory(title="Royaume", tags=[carte])
    DocumentFactory(title="Royaume")
    DocumentFactory(title="Autre", tags=[carte])

    assert list(search_documents(tag_slugs=[carte.slug], query="royaume")) == [match]


def test_search_with_tag_filter_and_tag_name_match_has_no_duplicates():
    carte = DocumentTagFactory(name="Carte")
    croquis = DocumentTagFactory(name="Carte croquis")
    document = DocumentFactory(tags=[carte, croquis])

    assert list(search_documents(tag_slugs=[carte.slug], query="carte")) == [document]


# --- Queries -----------------------------------------------------------------------------------


def _tagged_documents(count: int) -> None:
    tags = [DocumentTagFactory(name=f"Étiquette {n}") for n in range(3)]
    for _ in range(count):
        DocumentFactory(tags=tags)


@pytest.mark.parametrize("count", [2, 10])
def test_tags_are_prefetched(django_assert_num_queries, count):
    _tagged_documents(count)

    with django_assert_num_queries(2):
        documents = list(search_documents(query="fictif"))
        for document in documents:
            list(document.tags.all())

    assert len(documents) == count


def test_list_tags_is_ordered_by_name():
    DocumentTagFactory(name="Zèbre")
    DocumentTagFactory(name="Atlas")

    assert [tag.name for tag in list_tags()] == ["Atlas", "Zèbre"]
