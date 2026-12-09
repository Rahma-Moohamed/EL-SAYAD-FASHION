import mimetypes
import posixpath
import uuid

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.urls import reverse


class DatabaseMediaStorage(Storage):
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
                f'The filename {name!r} is too long for database media storage.'
            )

        filename = f'{uuid.uuid4().hex[:available_length]}{extension}'
        return posixpath.join(directory, filename) if directory else filename

    def _media_model(self):
        from .models import StoredMedia

        return StoredMedia

    def _save(self, name, content):
        if hasattr(content, 'seek'):
            content.seek(0)
        if hasattr(content, 'chunks'):
            data = b''.join(content.chunks())
        else:
            data = content.read()

        content_type = (
            getattr(content, 'content_type', None)
            or mimetypes.guess_type(name)[0]
            or 'application/octet-stream'
        )
        self._media_model().objects.update_or_create(
            name=name,
            defaults={
                'content': data,
                'content_type': content_type,
            },
        )
        return name

    def _open(self, name, mode='rb'):
        media_model = self._media_model()
        try:
            media = media_model.objects.get(pk=name)
        except media_model.DoesNotExist:
            raise FileNotFoundError(name) from None
        return ContentFile(bytes(media.content), name=name)

    def exists(self, name):
        return self._media_model().objects.filter(pk=name).exists()

    def delete(self, name):
        self._media_model().objects.filter(pk=name).delete()

    def url(self, name):
        return reverse('stored_media', kwargs={'name': name})
