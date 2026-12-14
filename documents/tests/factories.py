"""Factories for fictional test documents. Never used outside automated tests."""

import factory

from accounts.tests.factories import UserFactory
from documents.models import Document, DocumentTag


class DocumentTagFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DocumentTag
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Étiquette {n}")


class DocumentFactory(factory.django.DjangoModelFactory):
    """Fictional document with a tiny in-memory text file.

    Use ``DocumentFactory(file__filename="x.png", file__data=b"...")`` to change the file and
    ``DocumentFactory(tags=[tag])`` to attach tags.
    """

    class Meta:
        model = Document
        skip_postgeneration_save = True

    title = factory.Sequence(lambda n: f"Document fictif {n}")
    file = factory.django.FileField(filename="fictif.txt", data=b"Contenu fictif.\n")
    uploaded_by = factory.SubFactory(UserFactory)

    @factory.post_generation
    def tags(self, create, extracted, **kwargs):
        if create and extracted:
            self.tags.set(extracted)
