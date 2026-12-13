from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from portal.views import finalize_expired_attempts
from portal.models import RateLimitWindow

class Command(BaseCommand):
    help = 'Finalize timed-out attempts using answers saved before the deadline.'
    def handle(self, *args, **options):
        finalize_expired_attempts()
        removed, _ = RateLimitWindow.objects.filter(started_at__lt=timezone.now() - timedelta(days=1)).delete()
        self.stdout.write(self.style.SUCCESS(f'Expired attempts processed; {removed} old rate-limit records removed.'))
