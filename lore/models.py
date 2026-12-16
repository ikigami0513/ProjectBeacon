"""Encyclopedia reference tables (SPEC.md §6.1).

``CanonStatus`` is defined here once and reused by ``timeline``, ``cartography`` and ``conlang``
(D-002). No category, tag or relation type is created by migration or fixture (CLAUDE.md rule 5):
the examples listed in the spec are entered manually after deployment.
"""

from django.core.validators import RegexValidator
from django.db import models
from django.utils.text import slugify

DEFAULT_COLOR = "#64748b"

# ``slugify()`` silently drops these letters, which have no Unicode decomposition.
_LIGATURES = str.maketrans({"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE"})

hex_color_validator = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}\Z",
    message="Saisir une couleur hexadécimale au format #RRGGBB (ex. #64748b).",
    code="invalid_color",
)


def _unique_slug(instance: models.Model, source: str, fallback: str) -> str:
    """Slugify ``source`` and append ``-2``, ``-3``… until no other row uses the slug.

    Adapted from ``documents.models._unique_slug`` (``lore`` must not import a private helper of
    another app), with ``œ`` and ``æ`` spelled out: "Cœur" gives ``coeur``, not ``cur``.
    """
    max_length = instance._meta.get_field("slug").max_length
    base = slugify(source.translate(_LIGATURES))[:max_length].strip("-") or fallback
    others = type(instance)._default_manager.exclude(pk=instance.pk)
    candidate, counter = base, 1
    while others.filter(slug=candidate).exists():
        counter += 1
        suffix = f"-{counter}"
        candidate = f"{base[: max_length - len(suffix)].rstrip('-')}{suffix}"
    return candidate


class CanonStatus(models.TextChoices):
    """Canonical status of a piece of lore; reader mode only ever sees ``CANON``."""

    CANON = "CANON", "Canon établi"
    DRAFT = "DRAFT", "Brouillon"
    HYPOTHESIS = "HYPOTHESIS", "Hypothèse / Piste"
    RETCON = "RETCON", "Retcon / Obsolète"


class EntityCategory(models.Model):
    """Configurable entity category (e.g. character, place), with its badge colour and icon."""

    name = models.CharField("nom", max_length=80, unique=True)
    slug = models.SlugField(
        "identifiant",
        max_length=90,
        unique=True,
        blank=True,
        help_text="Laisser vide pour le générer à partir du nom.",
    )
    icon = models.CharField(
        "icône",
        max_length=50,
        blank=True,
        help_text="Nom d'icône utilisé par défaut dans l'interface et sur les cartes.",
    )
    color = models.CharField(
        "couleur",
        max_length=7,
        default=DEFAULT_COLOR,
        validators=[hex_color_validator],
        help_text="Code hexadécimal #RRGGBB des badges et marqueurs.",
    )
    sort_order = models.PositiveIntegerField("ordre d'affichage", default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "catégorie"
        verbose_name_plural = "catégories"

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.name, fallback="categorie")
        super().save(*args, **kwargs)


class EntityTag(models.Model):
    """Free cross-cutting label for entities (e.g. politics, secret)."""

    name = models.CharField("nom", max_length=80, unique=True)
    slug = models.SlugField(
        "identifiant",
        max_length=90,
        unique=True,
        blank=True,
        help_text="Laisser vide pour le générer à partir du nom.",
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "étiquette"
        verbose_name_plural = "étiquettes"

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.name, fallback="etiquette")
        super().save(*args, **kwargs)


class RelationType(models.Model):
    """Typed relation label, read as ``name`` from the source and ``inverse_name`` from the target.

    ``inverse_name`` is not unique: a symmetric relation may carry the same label both ways.
    """

    name = models.CharField(
        "libellé direct",
        max_length=100,
        unique=True,
        help_text="Affiché sur la fiche source (ex. « Membre de »).",
    )
    inverse_name = models.CharField(
        "libellé inverse",
        max_length=100,
        help_text="Affiché sur la fiche cible. Peut être identique au libellé direct.",
    )
    is_hierarchical = models.BooleanField(
        "hiérarchique",
        default=False,
        help_text="Permet de remonter un fil d'Ariane géographique ou organisationnel.",
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "type de relation"
        verbose_name_plural = "types de relations"

    def __str__(self) -> str:
        return self.name
