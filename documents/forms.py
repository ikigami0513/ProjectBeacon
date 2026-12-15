"""Forms of the vault pages (author mode only, D-015)."""

from django import forms

from documents.models import ALLOWED_EXTENSIONS, Document
from documents.services.vault_write import format_upload_limit, validate_upload_size


class DocumentUploadForm(forms.ModelForm):
    """Quick upload: title, file, existing tags and notes.

    ``uploaded_by`` and ``slug`` are not form fields: the first is set by the view from
    ``request.user``, the second is generated from the title. Any value sent for them is ignored.
    """

    class Meta:
        model = Document
        fields = ["title", "file", "tags", "notes"]
        widgets = {
            "tags": forms.CheckboxSelectMultiple,
            "notes": forms.Textarea(attrs={"rows": 5}),
        }
        help_texts = {
            "title": "Obligatoire. L'identifiant du document est généré à partir du titre.",
            "tags": "Facultatif. Seules les étiquettes existantes peuvent être choisies.",
            "notes": "Facultatif. Visibles uniquement en mode Auteur.",
        }
        error_messages = {
            "title": {"required": "Le titre est obligatoire."},
            "file": {
                "required": "Choisissez un fichier.",
                "empty": "Le fichier envoyé est vide.",
                "invalid": "Le fichier envoyé n'est pas valide.",
            },
            "tags": {
                "invalid_choice": "Une des étiquettes choisies n'existe pas.",
                "invalid_pk_value": "Une des étiquettes choisies n'existe pas.",
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        file_field = self.fields["file"]
        # The stored name never uses the original one, whose length is therefore irrelevant.
        file_field.max_length = None
        # Read at runtime so that the limit and its help text always agree.
        file_field.help_text = (
            f"Formats acceptés : {', '.join(ALLOWED_EXTENSIONS)}. "
            f"Taille maximale : {format_upload_limit()}."
        )
        self.fields["tags"].required = False

    def clean_file(self):
        file = self.cleaned_data.get("file")
        if file:
            validate_upload_size(file)
        return file
