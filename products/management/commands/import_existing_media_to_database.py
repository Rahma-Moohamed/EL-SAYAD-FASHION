import mimetypes
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from products.models import StoredMedia


class Command(BaseCommand):
    help = 'Import files from MEDIA_ROOT into the database-backed media storage.'

    def handle(self, *args, **options):
        media_root = Path(settings.MEDIA_ROOT)
        if not media_root.exists():
            self.stdout.write('No local media directory found.')
            return

        imported_count = 0
        skipped_count = 0
        for path in sorted(media_root.rglob('*')):
            if not path.is_file():
                continue

            name = path.relative_to(media_root).as_posix()
            if StoredMedia.objects.filter(pk=name).exists():
                skipped_count += 1
                continue

            StoredMedia.objects.create(
                name=name,
                content=path.read_bytes(),
                content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream',
            )
            imported_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Imported {imported_count} file(s); skipped {skipped_count} already stored.'
            )
        )
