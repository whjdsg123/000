from django.core.management.base import BaseCommand
from apps.notification.services import ReminderService


class Command(BaseCommand):
    help = 'Run reminder tasks for deadline notifications'

    def handle(self, *args, **options):
        self.stdout.write('Running reminder tasks...')
        
        self.stdout.write('Checking deadline reminders...')
        ReminderService.check_deadline_reminders()
        
        self.stdout.write('Checking expired todos...')
        expired_count = ReminderService.check_expired_todos()
        if expired_count > 0:
            self.stdout.write(f'  Marked {expired_count} todos as expired.')
        
        self.stdout.write('Checking bid deadlines...')
        ReminderService.check_bid_deadlines()
        
        self.stdout.write(self.style.SUCCESS('Reminder tasks completed successfully.'))
