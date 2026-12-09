import hashlib
import mimetypes
import posixpath
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from products.models import Product, StoredMedia


def ascii_safe_name(name):
    if name.isascii():
        return name

    directory, filename = posixpath.split(name)
    if not directory.isascii():
        directory = 'products'
    extension = posixpath.splitext(filename)[1].lower()
    digest = hashlib.sha256(name.encode('utf-8')).hexdigest()[:24]
    return posixpath.join(directory, f'{digest}{extension}')


class Command(BaseCommand):
    help = 'Import files from MEDIA_ROOT into the database-backed media storage.'

    def handle(self, *args, **options):
        media_root = Path(settings.MEDIA_ROOT)
        if not media_root.exists():
            self.stdout.write('No local media directory found.')
            return

        imported_count = 0
        skipped_count = 0
        renamed_count = 0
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

        for media in list(StoredMedia.objects.all()):
            new_name = ascii_safe_name(media.name)
            if new_name == media.name:
                continue

            with transaction.atomic():
                existing = StoredMedia.objects.filter(pk=new_name).first()
                if existing and bytes(existing.content) != bytes(media.content):
                    raise CommandError(
                        f'Cannot rename {media.name!r}: {new_name!r} already exists.'
                    )
                if existing is None:
                    StoredMedia.objects.create(
                        name=new_name,
                        content=media.content,
                        content_type=media.content_type,
                    )
                Product.objects.filter(image=media.name).update(image=new_name)
                media.delete()
            renamed_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Imported {imported_count} file(s); skipped {skipped_count} already stored; '
                f'renamed {renamed_count} non-ASCII media key(s).'
            )
        )
