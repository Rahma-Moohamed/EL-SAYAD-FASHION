import posixpath
import uuid

import cloudinary
import cloudinary.api
import cloudinary.exceptions
import cloudinary.uploader
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import Storage


class CloudinaryMediaStorage(Storage):
    def get_available_name(self, name, max_length=None):
        directory, filename = posixpath.split(name)
        extension = posixpath.splitext(filename)[1]
        prefix_length = len(directory) + (1 if directory else 0)
        available_length = (
            max_length - prefix_length - len(extension)
            if max_length is not None
            else 32
        )
        if available_length < 32:
            raise SuspiciousFileOperation(
                f'The filename {name!r} is too long for Cloudinary storage.'
            )

        filename = f'{uuid.uuid4().hex[:available_length]}{extension}'
        return posixpath.join(directory, filename) if directory else filename

    def _save(self, name, content):
        if hasattr(content, 'seek'):
            content.seek(0)

        public_id = posixpath.splitext(name)[0]
        uploaded = cloudinary.uploader.upload(
            content,
            public_id=public_id,
            resource_type='image',
            overwrite=False,
            unique_filename=False,
        )
        return f"{uploaded['public_id']}.{uploaded['format']}"

    def _public_id(self, name):
        return posixpath.splitext(name)[0]

    def url(self, name):
        return cloudinary.CloudinaryImage(self._public_id(name)).build_url(
            secure=True,
        )

    def exists(self, name):
        try:
            cloudinary.api.resource(self._public_id(name), resource_type='image')
        except cloudinary.exceptions.NotFound:
            return False
        return True

    def delete(self, name):
        cloudinary.uploader.destroy(
            self._public_id(name),
            resource_type='image',
        )
