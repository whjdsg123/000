from django.core.management.base import BaseCommand
from apps.notification.services import NotificationTemplateProvider


class Command(BaseCommand):
    help = 'Initialize notification templates for the bidding system'

    def handle(self, *args, **options):
        self.stdout.write('Initializing notification templates...')
        
        count = NotificationTemplateProvider.init_templates()
        
        if count > 0:
            self.stdout.write(self.style.SUCCESS(
                f'Successfully created {count} new notification templates.'
            ))
        else:
            self.stdout.write(self.style.WARNING(
                'No new templates were created (templates may already exist).'
            ))
        
        self.stdout.write(self.style.SUCCESS('Template initialization completed.'))
