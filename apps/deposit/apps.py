from django.apps import AppConfig


class DepositConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.deposit'
    verbose_name = '保证金与预算管理'
