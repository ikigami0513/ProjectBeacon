"""Encyclopedia reference tables and entities (SPEC.md §6.1).

``CanonStatus`` is defined here once and reused by ``timeline``, ``cartography`` and ``conlang``
(D-002). No category, tag or relation type is created by migration or fixture (CLAUDE.md rule 5):
the examples listed in the spec are entered manually after deployment.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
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


def _clean_aliases(aliases, name: str) -> list[str]:
    """Return ``aliases`` stripped of surrounding spaces, or raise a French ``ValidationError``.

    Empty aliases, case-insensitive duplicates and an alias equal to ``name`` are refused.
    """
    if not isinstance(aliases, list):
        raise ValidationError(
            'Les alias doivent être une liste de textes (ex. ["Surnom"]).', code="invalid_type"
        )
    cleaned: list[str] = []
    seen: set[str] = set()
    name_key = (name or "").strip().casefold()
    for position, alias in enumerate(aliases, start=1):
        if not isinstance(alias, str):
            raise ValidationError(f"L'alias n° {position} doit être un texte.", code="invalid_item")
        alias = alias.strip()
        if not alias:
            raise ValidationError(f"L'alias n° {position} est vide.", code="empty")
        key = alias.casefold()
        if name_key and key == name_key:
            raise ValidationError(
                f"L'alias « {alias} » est identique au nom de la fiche.", code="same_as_name"
            )
        if key in seen:
            raise ValidationError(f"L'alias « {alias} » est en double.", code="duplicate")
        seen.add(key)
        cleaned.append(alias)
    return cleaned


def _validate_custom_attributes(attributes) -> None:
    """Raise a French ``ValidationError`` unless ``attributes`` is ``[{"key": str, "value": str}]``.

    The key must not be blank; the value may be empty (a template pre-fills empty values).
    """
    expected = 'Format attendu : [{"key": "Population", "value": "…"}].'
    if not isinstance(attributes, list):
        raise ValidationError(
            f"Les attributs personnalisés doivent être une liste. {expected}", code="invalid_type"
        )
    for position, attribute in enumerate(attributes, start=1):
        if not isinstance(attribute, dict) or set(attribute) != {"key", "value"}:
            raise ValidationError(
                f"L'attribut n° {position} doit avoir exactement une clé « key » et une clé "
                f"« value ». {expected}",
                code="invalid_item",
            )
        key, value = attribute["key"], attribute["value"]
        if not isinstance(key, str) or not key.strip():
            raise ValidationError(
                f"Le nom (« key ») de l'attribut n° {position} doit être un texte non vide.",
                code="invalid_key",
            )
        if not isinstance(value, str):
            raise ValidationError(
                f"La valeur (« value ») de l'attribut n° {position} doit être un texte.",
                code="invalid_value",
            )


class Entity(models.Model):
    """Universal lore entry (character, place, faction…).

    ``author_notes`` are private: reader-facing code must go through ``lore.services.visibility``.
    ``documents.Document`` is referenced by string and never written from here (CLAUDE.md rule 2).
    """

    name = models.CharField("nom", max_length=200, db_index=True)
    slug = models.SlugField(
        "identifiant",
        max_length=210,
        unique=True,
        blank=True,
        help_text="Laisser vide pour le générer à partir du nom.",
    )
    aliases = models.JSONField(
        "alias",
        default=list,
        blank=True,
        help_text=(
            'Liste de noms alternatifs, titres ou surnoms (ex. ["Surnom", "Titre"]), '
            "utilisés par la recherche et les liens [[…]]."
        ),
    )
    category = models.ForeignKey(
        EntityCategory,
        on_delete=models.PROTECT,
        related_name="entities",
        verbose_name="catégorie",
    )
    tags = models.ManyToManyField(
        EntityTag, blank=True, related_name="entities", verbose_name="étiquettes"
    )
    canon_status = models.CharField(
        "statut canonique",
        max_length=15,
        choices=CanonStatus.choices,
        default=CanonStatus.DRAFT,
    )
    summary = models.TextField(
        "résumé",
        blank=True,
        help_text="Résumé court affiché dans les cartes, la recherche et les infobulles.",
    )
    body_markdown = models.TextField("contenu (Markdown)", blank=True)
    author_notes = models.TextField(
        "notes d'auteur",
        blank=True,
        help_text="Notes privées, jamais montrées en mode Lecteur.",
    )
    custom_attributes = models.JSONField(
        "attributs personnalisés",
        default=list,
        blank=True,
        help_text=(
            'Paires clé/valeur ordonnées de l\'infoboîte : [{"key": "Population", "value": "…"}].'
        ),
    )
    cover_document = models.ForeignKey(
        "documents.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cover_for_entities",
        verbose_name="document de couverture",
    )
    documents = models.ManyToManyField(
        "documents.Document",
        blank=True,
        related_name="entities",
        verbose_name="documents rattachés",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_entities",
        verbose_name="créée par",
    )
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    updated_at = models.DateTimeField("modifiée le", auto_now=True)

    class Meta:
        ordering = ["name", "pk"]
        verbose_name = "fiche"
        verbose_name_plural = "fiches"

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.name, fallback="fiche")
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        # A JSON field cleared in a form arrives as ``None``, which the NOT NULL column refuses.
        if self.aliases is None:
            self.aliases = []
        if self.custom_attributes is None:
            self.custom_attributes = []
        errors = {}
        try:
            self.aliases = _clean_aliases(self.aliases, self.name)
        except ValidationError as error:
            errors["aliases"] = error.error_list
        try:
            _validate_custom_attributes(self.custom_attributes)
        except ValidationError as error:
            errors["custom_attributes"] = error.error_list
        if errors:
            raise ValidationError(errors)


DUPLICATE_RELATION_MESSAGE = "Cette relation existe déjà entre ces deux fiches."


class EntityRelation(models.Model):
    """Typed edge of the entity graph, read as ``relation_type.name`` from the source.

    Reader-facing code must load the linked entities through ``lore.services.relations``, never
    through ``select_related("source")`` / ``select_related("target")``.
    """

    source = models.ForeignKey(
        Entity,
        on_delete=models.CASCADE,
        related_name="outgoing_relations",
        verbose_name="fiche source",
    )
    relation_type = models.ForeignKey(
        RelationType, on_delete=models.PROTECT, verbose_name="type de relation"
    )
    target = models.ForeignKey(
        Entity,
        on_delete=models.CASCADE,
        related_name="incoming_relations",
        verbose_name="fiche cible",
    )
    note = models.CharField(
        "note",
        max_length=255,
        blank=True,
        help_text="Nuance contextuelle (ex. « Depuis la chute du Premier Empire »).",
    )

    class Meta:
        ordering = ["pk"]
        verbose_name = "relation"
        verbose_name_plural = "relations"
        constraints = [
            models.UniqueConstraint(
                fields=["source", "relation_type", "target"],
                name="lore_entityrelation_unique_source_type_target",
                violation_error_message=DUPLICATE_RELATION_MESSAGE,
            )
        ]

    def __str__(self) -> str:
        # Loads both entities: for the author-only admin, never for reader-facing code.
        return f"{self.source} — {self.relation_type} — {self.target}"

    def clean(self):
        super().clean()
        # Both ids are ``None`` while the fields are still empty: that is not a self-relation.
        if self.source_id is not None and self.source_id == self.target_id:
            # The code goes on the inner error: Django ignores it on a dict of messages.
            raise ValidationError(
                {
                    "target": ValidationError(
                        "Une fiche ne peut pas être reliée à elle-même.", code="self_relation"
                    )
                }
            )


class WorkMedium(models.TextChoices):
    VIDEO_GAME = "VIDEO_GAME", "Jeu vidéo"
    NOVEL = "NOVEL", "Roman"
    SHORT_STORY = "SHORT_STORY", "Nouvelle"
    COMIC = "COMIC", "BD / Manga"
    TABLETOP = "TABLETOP", "Jeu de rôle / Plateau"
    OTHER = "OTHER", "Autre"


class WorkStatus(models.TextChoices):
    CONCEPT = "CONCEPT", "Concept"
    IN_PROGRESS = "IN_PROGRESS", "En cours"
    COMPLETED = "COMPLETED", "Terminée"
    ARCHIVED = "ARCHIVED", "Archivée"


class Work(models.Model):
    """A creative work (game, novel…) set in the universe.

    A work has no canon status: readers see every work, only the entities attached to it are
    filtered. ``cover_document.notes`` is private (D-014): reader-facing code must load
    appearances through ``lore.services.works``.
    """

    title = models.CharField("titre", max_length=150, unique=True)
    slug = models.SlugField(
        "identifiant",
        max_length=160,
        unique=True,
        blank=True,
        help_text="Laisser vide pour le générer à partir du titre.",
    )
    medium = models.CharField(
        "support", max_length=30, choices=WorkMedium.choices, default=WorkMedium.VIDEO_GAME
    )
    status = models.CharField(
        "état", max_length=20, choices=WorkStatus.choices, default=WorkStatus.IN_PROGRESS
    )
    summary = models.TextField("résumé", blank=True)
    cover_document = models.ForeignKey(
        "documents.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cover_for_works",
        verbose_name="document de couverture",
    )
    created_at = models.DateTimeField("créée le", auto_now_add=True)

    class Meta:
        ordering = ["title"]
        verbose_name = "œuvre"
        verbose_name_plural = "œuvres"

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.title, fallback="oeuvre")
        super().save(*args, **kwargs)


DUPLICATE_APPEARANCE_MESSAGE = "Cette fiche apparaît déjà dans cette œuvre."


class WorkAppearance(models.Model):
    """Presence of an entity in a work, with its role and work-specific notes.

    ``work_notes_markdown`` is shown to readers (D-016); only the entity's visibility matters.
    Reader-facing code must go through ``lore.services.works``.
    """

    work = models.ForeignKey(
        Work, on_delete=models.CASCADE, related_name="appearances", verbose_name="œuvre"
    )
    entity = models.ForeignKey(
        Entity, on_delete=models.CASCADE, related_name="work_appearances", verbose_name="fiche"
    )
    role_label = models.CharField(
        "rôle",
        max_length=100,
        blank=True,
        help_text="Ex. « Lieu principal », « Antagoniste », « Mentionné uniquement ».",
    )
    work_notes_markdown = models.TextField(
        "notes d'apparition (Markdown)",
        blank=True,
        help_text=(
            "État ou rôle de la fiche dans cette œuvre, sans modifier sa fiche canon. "
            "Visible des lecteurs : les remarques privées vont dans les notes d'auteur "
            "de la fiche."
        ),
    )

    class Meta:
        ordering = ["pk"]
        verbose_name = "apparition"
        verbose_name_plural = "apparitions"
        constraints = [
            models.UniqueConstraint(
                fields=["work", "entity"],
                name="lore_workappearance_unique_work_entity",
                violation_error_message=DUPLICATE_APPEARANCE_MESSAGE,
            )
        ]

    def __str__(self) -> str:
        # Loads the work and the entity: for the author-only admin, never for reader-facing code.
        return f"{self.entity} — {self.work}"
