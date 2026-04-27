from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from datetime import datetime
from .models import (
    NotificationTemplate, SiteMessage, EmailNotification, TodoItem,
    TodoHistory, NotificationLog, UserNotificationSetting
)


class TodoHistoryInline(admin.TabularInline):
    model = TodoHistory
    extra = 0
    fields = ['user', 'action', 'remark', 'created_at']
    readonly_fields = ['created_at']


@admin.register(NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    list_display = ['template_code', 'template_name', 'category', 'channel',
                    'trigger_type', 'is_active', 'auto_send', 'advance_days', 'created_at']
    list_filter = ['category', 'channel', 'trigger_type', 'is_active', 'auto_send']
    search_fields = ['template_code', 'template_name', 'subject']
    readonly_fields = ['created_at', 'updated_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('template_code', 'template_name', 'category', 'description')
        }),
        (_('渠道与触发'), {
            'fields': ('channel', 'trigger_type', 'trigger_event', 'is_active', 'auto_send', 'advance_days')
        }),
        (_('消息内容'), {
            'fields': ('subject', 'content')
        }),
        (_('渠道特定内容'), {
            'fields': ('email_subject', 'email_content', 'sms_content')
        }),
        (_('时间戳'), {
            'fields': ('created_at', 'updated_at')
        }),
    ]


@admin.register(SiteMessage)
class SiteMessageAdmin(admin.ModelAdmin):
    list_display = ['message_no', 'recipient', 'sender', 'category', 'priority',
                    'subject', 'status', 'is_important', 'sent_at']
    list_filter = ['category', 'priority', 'status', 'is_important', 'sent_at']
    search_fields = ['message_no', 'subject', 'content', 'recipient__username', 'sender__username']
    readonly_fields = ['message_no', 'sent_at', 'read_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('message_no', 'recipient', 'sender', 'template', 'category', 'priority')
        }),
        (_('消息内容'), {
            'fields': ('subject', 'content', 'action_url')
        }),
        (_('状态信息'), {
            'fields': ('status', 'read_at', 'is_important', 'expires_at')
        }),
        (_('关联信息'), {
            'fields': ('related_project', 'related_section', 'related_object_type', 'related_object_id')
        }),
        (_('时间戳'), {
            'fields': ('sent_at',)
        }),
    ]
    actions = ['mark_as_read', 'mark_as_important']

    def mark_as_read(self, request, queryset):
        queryset.filter(status=SiteMessage.STATUS_UNREAD).update(
            status=SiteMessage.STATUS_READ,
            read_at=datetime.now()
        )
        self.message_user(request, _('已批量标记为已读'))
    mark_as_read.short_description = _('批量标记为已读')

    def mark_as_important(self, request, queryset):
        queryset.update(is_important=True)
        self.message_user(request, _('已批量标记为重要'))
    mark_as_important.short_description = _('批量标记为重要')


@admin.register(EmailNotification)
class EmailNotificationAdmin(admin.ModelAdmin):
    list_display = ['email_no', 'recipient_email', 'subject', 'site_message',
                    'status', 'send_attempts', 'scheduled_at', 'sent_at']
    list_filter = ['status', 'is_html', 'scheduled_at', 'sent_at']
    search_fields = ['email_no', 'recipient_email', 'subject']
    readonly_fields = ['email_no', 'created_at', 'sent_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('email_no', 'site_message', 'template')
        }),
        (_('收件人'), {
            'fields': ('recipient_email', 'recipient_name')
        }),
        (_('邮件内容'), {
            'fields': ('subject', 'content', 'is_html', 'attachments')
        }),
        (_('发送状态'), {
            'fields': ('status', 'send_attempts', 'last_error', 'scheduled_at', 'sent_at')
        }),
        (_('时间戳'), {
            'fields': ('created_at',)
        }),
    ]
    actions = ['resend_emails']

    def resend_emails(self, request, queryset):
        count = queryset.filter(status=EmailNotification.STATUS_FAILED).update(
            status=EmailNotification.STATUS_PENDING,
            send_attempts=0
        )
        self.message_user(request, _(f'已重置 {count} 封失败邮件，等待重新发送'))
    resend_emails.short_description = _('重新发送失败邮件')


@admin.register(TodoItem)
class TodoItemAdmin(admin.ModelAdmin):
    list_display = ['todo_no', 'title', 'category', 'priority', 'assignee',
                    'status', 'deadline', 'created_at']
    list_filter = ['category', 'priority', 'status', 'deadline', 'created_at']
    search_fields = ['todo_no', 'title', 'description', 'assignee__username']
    readonly_fields = ['todo_no', 'created_at', 'updated_at']
    filter_horizontal = ['cc_users']
    inlines = [TodoHistoryInline]
    fieldsets = [
        (_('基本信息'), {
            'fields': ('todo_no', 'title', 'description', 'category', 'priority')
        }),
        (_('分配信息'), {
            'fields': ('assignee', 'assignor', 'cc_users')
        }),
        (_('关联信息'), {
            'fields': ('related_project', 'related_section', 'related_object_type',
                      'related_object_id', 'action_url')
        }),
        (_('时间与提醒'), {
            'fields': ('deadline', 'reminder_sent', 'first_reminder_at', 'second_reminder_at')
        }),
        (_('状态信息'), {
            'fields': ('status', 'started_at', 'completed_at', 'completed_by', 'completion_note')
        }),
        (_('时间戳'), {
            'fields': ('created_at', 'updated_at')
        }),
    ]
    actions = ['mark_complete', 'cancel_todos']

    def mark_complete(self, request, queryset):
        for todo in queryset.filter(status__in=[TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS]):
            todo.status = TodoItem.STATUS_COMPLETED
            todo.completed_at = datetime.now()
            todo.completed_by = request.user
            todo.save()
        self.message_user(request, _('已批量标记为完成'))
    mark_complete.short_description = _('批量标记完成')

    def cancel_todos(self, request, queryset):
        queryset.filter(status__in=[TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS]).update(
            status=TodoItem.STATUS_CANCELLED
        )
        self.message_user(request, _('已批量取消待办'))
    cancel_todos.short_description = _('批量取消待办')


@admin.register(TodoHistory)
class TodoHistoryAdmin(admin.ModelAdmin):
    list_display = ['todo_item', 'user', 'action', 'created_at']
    list_filter = ['action', 'created_at']
    search_fields = ['todo_item__todo_no', 'todo_item__title', 'user__username']
    readonly_fields = ['created_at']


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ['log_no', 'channel', 'recipient', 'recipient_info', 'subject',
                    'status', 'sent_at', 'created_at']
    list_filter = ['channel', 'status', 'sent_at', 'created_at']
    search_fields = ['log_no', 'recipient_info', 'subject', 'recipient__username']
    readonly_fields = ['log_no', 'created_at', 'sent_at']
    fieldsets = [
        (_('基本信息'), {
            'fields': ('log_no', 'channel', 'template')
        }),
        (_('接收人'), {
            'fields': ('recipient', 'recipient_info')
        }),
        (_('消息内容'), {
            'fields': ('subject', 'content_preview')
        }),
        (_('发送状态'), {
            'fields': ('status', 'error_message', 'sent_at')
        }),
        (_('时间戳'), {
            'fields': ('created_at',)
        }),
    ]


@admin.register(UserNotificationSetting)
class UserNotificationSettingAdmin(admin.ModelAdmin):
    list_display = ['user', 'receive_site_message', 'receive_email', 'receive_sms',
                    'advance_reminder_days', 'urgent_reminder_hours', 'updated_at']
    list_filter = ['receive_site_message', 'receive_email', 'receive_sms']
    search_fields = ['user__username', 'user__email']
    readonly_fields = ['created_at', 'updated_at']
    fieldsets = [
        (_('基本设置'), {
            'fields': ('user', 'receive_site_message', 'receive_email', 'receive_sms')
        }),
        (_('联系方式'), {
            'fields': ('email_for_notification', 'phone_for_notification')
        }),
        (_('通知类别开关'), {
            'fields': ('project_notification', 'bidding_notification', 'deposit_notification',
                      'evaluation_notification', 'contract_notification', 'performance_notification',
                      'room_notification', 'system_notification')
        }),
        (_('提醒设置'), {
            'fields': ('advance_reminder_days', 'urgent_reminder_hours')
        }),
        (_('时间戳'), {
            'fields': ('created_at', 'updated_at')
        }),
    ]
