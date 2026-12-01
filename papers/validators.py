from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError


def validate_pdf(file):
    """Allow only real PDF files up to MAX_UPLOAD_SIZE bytes."""
    if Path(file.name).suffix.lower() != '.pdf':
        raise ValidationError('Only .pdf files can be uploaded.')
    if getattr(file, '_committed', False):
        # Already stored earlier and validated then; the file may even be gone
        # from ephemeral hosting disks, so don't touch it again.
        return
    limit = settings.MAX_UPLOAD_SIZE
    if file.size > limit:
        raise ValidationError(f'PDF files must be {limit // (1024 * 1024)} MB or smaller.')
    file.seek(0)
    header = file.read(1024)
    file.seek(0)
    if b'%PDF' not in header:
        raise ValidationError('This file does not look like a valid PDF.')
