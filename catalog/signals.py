from django.db.models.signals import post_delete
from django.dispatch import receiver

from catalog.models import Attachment


@receiver(post_delete, sender=Attachment)
def delete_attachment_file(sender, instance, **kwargs):
    """Remove the file from storage with its row (also when a task is deleted)."""
    if instance.file:
        instance.file.delete(save=False)
