"""Factories for fictional test users. Never used outside automated tests."""

import factory
from django.contrib.auth import get_user_model

DEFAULT_PASSWORD = "fictional-password"


class UserFactory(factory.django.DjangoModelFactory):
    """Fictional user; author by default, use ``UserFactory(reader=True)`` for a reader."""

    class Meta:
        model = get_user_model()
        django_get_or_create = ("username",)
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda user: f"{user.username}@example.test")
    password = factory.django.Password(DEFAULT_PASSWORD)
    role = get_user_model().Role.AUTHOR

    class Params:
        reader = factory.Trait(role=get_user_model().Role.READER)
