from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import ApplicationAttachment


@receiver(post_delete, sender=ApplicationAttachment)
def delete_attachment_file(sender, instance, **kwargs):
    """Rows removed by a cascade (withdrawn application, deleted job) skip .delete(),
    so clean the uploaded file up here."""
    if instance.file:
        instance.file.delete(save=False)
