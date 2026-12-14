"""Document vault models (SPEC.md §5.1).

Classification is done through free ``DocumentTag`` labels, never through a ``document_type``
field (CLAUDE.md rule 3). Files are never public (D-012): nothing here serves them.
"""

import contextlib
import mimetypes
import uuid
from pathlib import PurePath

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

ALLOWED_EXTENSIONS = ("pdf", "jpg", "jpeg", "png", "webp", "svg", "md", "txt")
IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "webp", "svg"})


def document_upload_path(instance: "Document", filename: str) -> str:
    """Return ``documents/<YYYY>/<MM>/<8 hex chars><lowercase extension>``.

    The original file name is dropped: it may contain personal data or unsafe characters.
    The date is the local date (``TIME_ZONE``) at upload time.
    """
    extension = PurePath(filename).suffix.lower()
    today = timezone.localdate()
    return f"documents/{today:%Y}/{today:%m}/{uuid.uuid4().hex[:8]}{extension}"


def _unique_slug(instance: models.Model, source: str, fallback: str) -> str:
    """Slugify ``source`` and append ``-2``, ``-3``… until no other row uses the slug."""
    max_length = instance._meta.get_field("slug").max_length
    base = slugify(source)[:max_length].strip("-") or fallback
    others = type(instance)._default_manager.exclude(pk=instance.pk)
    candidate, counter = base, 1
    while others.filter(slug=candidate).exists():
        counter += 1
        suffix = f"-{counter}"
        candidate = f"{base[: max_length - len(suffix)].rstrip('-')}{suffix}"
    return candidate


class DocumentTag(models.Model):
    """Free label used to classify documents (e.g. source map, concept art)."""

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
        verbose_name = "étiquette de document"
        verbose_name_plural = "étiquettes de document"

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.name, fallback="etiquette")
        super().save(*args, **kwargs)


class Document(models.Model):
    """A file stored in the vault, with its automatically computed size and MIME type."""

    title = models.CharField("titre", max_length=200)
    slug = models.SlugField(
        "identifiant",
        max_length=210,
        unique=True,
        blank=True,
        help_text=(
            "Sert à intégrer le document dans le Markdown avec ![[doc:identifiant]]. "
            "Laisser vide pour le générer à partir du titre."
        ),
    )
    file = models.FileField(
        "fichier",
        upload_to=document_upload_path,
        validators=[FileExtensionValidator(allowed_extensions=list(ALLOWED_EXTENSIONS))],
        help_text="Formats acceptés : " + ", ".join(ALLOWED_EXTENSIONS) + ".",
    )
    tags = models.ManyToManyField(
        DocumentTag,
        blank=True,
        related_name="documents",
        verbose_name="étiquettes",
    )
    notes = models.TextField("notes", blank=True)
    file_size_bytes = models.PositiveBigIntegerField(
        "taille (octets)",
        default=0,
        editable=False,
        help_text="Calculée automatiquement à l'enregistrement.",
    )
    mime_type = models.CharField(
        "type MIME",
        max_length=100,
        blank=True,
        editable=False,
        help_text="Détecté automatiquement à l'enregistrement.",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_documents",
        verbose_name="déposé par",
    )
    uploaded_at = models.DateTimeField("déposé le", auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at", "-pk"]
        verbose_name = "document"
        verbose_name_plural = "documents"

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.title, fallback="document")
        self._refresh_file_metadata()
        super().save(*args, **kwargs)

    def _refresh_file_metadata(self) -> None:
        """Fill ``file_size_bytes`` and ``mime_type`` from the current file, if any.

        Extensions are not validated here: ``FileExtensionValidator`` only runs with
        ``full_clean()``.
        """
        if not self.file:
            return
        # If the stored file vanished, keep the last known size rather than failing the save.
        with contextlib.suppress(OSError):
            self.file_size_bytes = self.file.size
        self.mime_type = mimetypes.guess_type(self.file.name)[0] or ""

    @property
    def extension(self) -> str:
        """Lowercase file extension without the dot (``""`` without a file)."""
        if not self.file:
            return ""
        return PurePath(self.file.name).suffix.lower().lstrip(".")

    @property
    def is_image(self) -> bool:
        """True for displayable images, decided on the extension (not on ``mime_type``)."""
        return self.extension in IMAGE_EXTENSIONS
