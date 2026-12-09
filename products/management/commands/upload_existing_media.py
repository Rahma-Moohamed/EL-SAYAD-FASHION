import os
import posixpath
from pathlib import Path

import cloudinary.api
import cloudinary.exceptions
import cloudinary.uploader
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Upload existing local media files to Cloudinary without replacing existing assets.'

    def handle(self, *args, **options):
        if not os.environ.get('CLOUDINARY_URL', '').strip():
            raise CommandError('Set CLOUDINARY_URL before uploading media.')

        media_root = Path(settings.MEDIA_ROOT)
        if not media_root.exists():
            self.stdout.write('No local media directory found.')
            return

        uploaded_count = 0
        skipped_count = 0
        for path in sorted(media_root.rglob('*')):
            if not path.is_file():
                continue

            name = path.relative_to(media_root).as_posix()
            public_id = posixpath.splitext(name)[0]
            try:
                cloudinary.api.resource(public_id, resource_type='image')
            except cloudinary.exceptions.NotFound:
                cloudinary.uploader.upload(
                    str(path),
                    public_id=public_id,
                    resource_type='image',
                    overwrite=False,
                    unique_filename=False,
                )
                uploaded_count += 1
            else:
                skipped_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Uploaded {uploaded_count} file(s); skipped {skipped_count} already in Cloudinary.'
            )
        )
