from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Project user. ``role`` decides between author and reader access."""

    class Role(models.TextChoices):
        AUTHOR = "AUTHOR", "Auteur"
        READER = "READER", "Lecteur"

    role = models.CharField(
        "rôle",
        max_length=15,
        choices=Role,
        default=Role.AUTHOR,
    )

    class Meta(AbstractUser.Meta):
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"

    def __str__(self) -> str:
        return self.first_name or self.username
