from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from datetime import datetime, timedelta


class NotificationTemplate(models.Model):
    CHANNEL_SITE = 'site'
    CHANNEL_EMAIL = 'email'
    CHANNEL_SMS = 'sms'
    CHANNEL_ALL = 'all'

    CHANNEL_CHOICES = [
        (CHANNEL_SITE, _('站内信')),
        (CHANNEL_EMAIL, _('邮件')),
        (CHANNEL_SMS, _('短信')),
        (CHANNEL_ALL, _('全部渠道')),
    ]

    TRIGGER_TYPE_MANUAL = 'manual'
    TRIGGER_TYPE_AUTO = 'auto'

    TRIGGER_TYPE_CHOICES = [
        (TRIGGER_TYPE_MANUAL, _('手动发送')),
        (TRIGGER_TYPE_AUTO, _('自动触发')),
    ]

    CATEGORY_PROJECT = 'project'
    CATEGORY_BIDDING = 'bidding'
    CATEGORY_DEPOSIT = 'deposit'
    CATEGORY_EVALUATION = 'evaluation'
    CATEGORY_CONTRACT = 'contract'
    CATEGORY_PERFORMANCE = 'performance'
    CATEGORY_ROOM = 'room'
    CATEGORY_SYSTEM = 'system'

    CATEGORY_CHOICES = [
        (CATEGORY_PROJECT, _('项目相关')),
        (CATEGORY_BIDDING, _('招投标相关')),
        (CATEGORY_DEPOSIT, _('保证金相关')),
        (CATEGORY_EVALUATION, _('评标相关')),
        (CATEGORY_CONTRACT, _('合同相关')),
        (CATEGORY_PERFORMANCE, _('业绩相关')),
        (CATEGORY_ROOM, _('场地预约相关')),
        (CATEGORY_SYSTEM, _('系统相关')),
    ]

    template_code = models.CharField(_('模板编码'), max_length=50, unique=True)
    template_name = models.CharField(_('模板名称'), max_length=200)
    category = models.CharField(_('消息类别'), max_length=30, choices=CATEGORY_CHOICES)
    channel = models.CharField(_('发送渠道'), max_length=30, choices=CHANNEL_CHOICES, default=CHANNEL_ALL)
    trigger_type = models.CharField(_('触发类型'), max_length=30, choices=TRIGGER_TYPE_CHOICES,
                                     default=TRIGGER_TYPE_AUTO)
    trigger_event = models.CharField(_('触发事件'), max_length=100, blank=True, null=True,
        help_text=_('如：project_approved, bid_deadline_approaching等'))
    subject = models.CharField(_('消息标题'), max_length=200,
        help_text=_('支持变量：{project_name}, {section_name}, {deadline}等'))
    content = models.TextField(_('消息内容'),
        help_text=_('支持变量：{project_name}, {section_name}, {deadline}, {amount}等'))
    email_subject = models.CharField(_('邮件标题'), max_length=200, blank=True, null=True,
        help_text=_('如果为空，使用消息标题'))
    email_content = models.TextField(_('邮件内容'), blank=True, null=True,
        help_text=_('如果为空，使用消息内容。支持HTML格式'))
    sms_content = models.CharField(_('短信内容'), max_length=500, blank=True, null=True,
        help_text=_('短信专用内容，限制500字'))
    is_active = models.BooleanField(_('是否启用'), default=True)
    auto_send = models.BooleanField(_('自动发送'), default=True,
        help_text=_('是否自动触发发送'))
    advance_days = models.IntegerField(_('提前提醒天数'), default=0,
        help_text=_('用于截止日期提醒，如截标前3天提醒'))
    description = models.TextField(_('模板描述'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('消息模板')
        verbose_name_plural = _('消息模板')
        ordering = ['category', 'template_code']

    def __str__(self):
        return f"{self.template_code} - {self.template_name}"


class SiteMessage(models.Model):
    STATUS_UNREAD = 'unread'
    STATUS_READ = 'read'
    STATUS_DELETED = 'deleted'

    STATUS_CHOICES = [
        (STATUS_UNREAD, _('未读')),
        (STATUS_READ, _('已读')),
        (STATUS_DELETED, _('已删除')),
    ]

    PRIORITY_LOW = 'low'
    PRIORITY_MEDIUM = 'medium'
    PRIORITY_HIGH = 'high'
    PRIORITY_URGENT = 'urgent'

    PRIORITY_CHOICES = [
        (PRIORITY_LOW, _('低')),
        (PRIORITY_MEDIUM, _('中')),
        (PRIORITY_HIGH, _('高')),
        (PRIORITY_URGENT, _('紧急')),
    ]

    message_no = models.CharField(_('消息编号'), max_length=50, unique=True)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_messages',
        verbose_name=_('接收人')
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_messages',
        verbose_name=_('发送人'),
        help_text=_('系统消息可为空')
    )
    template = models.ForeignKey(
        NotificationTemplate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='messages',
        verbose_name=_('消息模板')
    )
    category = models.CharField(_('消息类别'), max_length=30, choices=NotificationTemplate.CATEGORY_CHOICES)
    priority = models.CharField(_('优先级'), max_length=30, choices=PRIORITY_CHOICES, default=PRIORITY_MEDIUM)
    subject = models.CharField(_('消息标题'), max_length=200)
    content = models.TextField(_('消息内容'))
    status = models.CharField(_('消息状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_UNREAD)
    read_at = models.DateTimeField(_('读取时间'), null=True, blank=True)
    is_important = models.BooleanField(_('是否重要'), default=False)
    related_project = models.ForeignKey(
        'projects.Project',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='messages',
        verbose_name=_('关联项目')
    )
    related_section = models.ForeignKey(
        'projects.Section',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='messages',
        verbose_name=_('关联标段')
    )
    related_object_type = models.CharField(_('关联对象类型'), max_length=100, blank=True, null=True)
    related_object_id = models.IntegerField(_('关联对象ID'), null=True, blank=True)
    action_url = models.URLField(_('操作链接'), max_length=500, blank=True, null=True,
        help_text=_('点击消息跳转的链接'))
    sent_at = models.DateTimeField(_('发送时间'), auto_now_add=True)
    expires_at = models.DateTimeField(_('过期时间'), null=True, blank=True,
        help_text=_('消息过期时间，过期后自动标记为已删除'))

    class Meta:
        verbose_name = _('站内消息')
        verbose_name_plural = _('站内消息')
        ordering = ['-sent_at']
        indexes = [
            models.Index(fields=['recipient', 'status']),
            models.Index(fields=['sent_at']),
        ]

    def __str__(self):
        return f"{self.message_no} - {self.subject}"

    def save(self, *args, **kwargs):
        if not self.message_no:
            self.message_no = self._generate_message_no()
        if self.category and not self.template:
            self.priority = self._get_default_priority()
        super().save(*args, **kwargs)

    def _generate_message_no(self):
        today = datetime.now()
        prefix = f"MSG{today.strftime('%Y%m%d%H%M%S')}"
        return f"{prefix}{0:04d}"

    def _get_default_priority(self):
        priority_map = {
            NotificationTemplate.CATEGORY_SYSTEM: SiteMessage.PRIORITY_HIGH,
            NotificationTemplate.CATEGORY_DEPOSIT: SiteMessage.PRIORITY_HIGH,
            NotificationTemplate.CATEGORY_EVALUATION: SiteMessage.PRIORITY_HIGH,
            NotificationTemplate.CATEGORY_BIDDING: SiteMessage.PRIORITY_MEDIUM,
            NotificationTemplate.CATEGORY_CONTRACT: SiteMessage.PRIORITY_MEDIUM,
            NotificationTemplate.CATEGORY_PROJECT: SiteMessage.PRIORITY_MEDIUM,
            NotificationTemplate.CATEGORY_PERFORMANCE: SiteMessage.PRIORITY_MEDIUM,
            NotificationTemplate.CATEGORY_ROOM: SiteMessage.PRIORITY_MEDIUM,
        }
        return priority_map.get(self.category, SiteMessage.PRIORITY_MEDIUM)

    def mark_as_read(self):
        if self.status == SiteMessage.STATUS_UNREAD:
            self.status = SiteMessage.STATUS_READ
            self.read_at = datetime.now()
            self.save()
            return True
        return False


class EmailNotification(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_SENDING = 'sending'
    STATUS_SENT = 'sent'
    STATUS_FAILED = 'failed'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_PENDING, _('待发送')),
        (STATUS_SENDING, _('发送中')),
        (STATUS_SENT, _('已发送')),
        (STATUS_FAILED, _('发送失败')),
        (STATUS_CANCELLED, _('已取消')),
    ]

    email_no = models.CharField(_('邮件编号'), max_length=50, unique=True)
    site_message = models.ForeignKey(
        SiteMessage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='email_notifications',
        verbose_name=_('关联站内消息')
    )
    recipient_email = models.EmailField(_('收件人邮箱'))
    recipient_name = models.CharField(_('收件人姓名'), max_length=100, blank=True, null=True)
    template = models.ForeignKey(
        NotificationTemplate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='email_notifications',
        verbose_name=_('邮件模板')
    )
    subject = models.CharField(_('邮件标题'), max_length=200)
    content = models.TextField(_('邮件内容'))
    is_html = models.BooleanField(_('是否HTML格式'), default=True)
    attachments = models.TextField(_('附件列表'), blank=True, null=True,
        help_text=_('JSON格式存储附件信息'))
    status = models.CharField(_('发送状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_PENDING)
    send_attempts = models.IntegerField(_('发送尝试次数'), default=0)
    last_error = models.TextField(_('最后错误信息'), blank=True, null=True)
    scheduled_at = models.DateTimeField(_('计划发送时间'), null=True, blank=True)
    sent_at = models.DateTimeField(_('实际发送时间'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('邮件通知')
        verbose_name_plural = _('邮件通知')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.email_no} - {self.recipient_email}"

    def save(self, *args, **kwargs):
        if not self.email_no:
            self.email_no = self._generate_email_no()
        super().save(*args, **kwargs)

    def _generate_email_no(self):
        today = datetime.now()
        prefix = f"EML{today.strftime('%Y%m%d%H%M%S')}"
        return f"{prefix}{0:04d}"


class TodoItem(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_EXPIRED = 'expired'

    STATUS_CHOICES = [
        (STATUS_PENDING, _('待处理')),
        (STATUS_IN_PROGRESS, _('处理中')),
        (STATUS_COMPLETED, _('已完成')),
        (STATUS_CANCELLED, _('已取消')),
        (STATUS_EXPIRED, _('已过期')),
    ]

    PRIORITY_LOW = 'low'
    PRIORITY_MEDIUM = 'medium'
    PRIORITY_HIGH = 'high'
    PRIORITY_URGENT = 'urgent'

    PRIORITY_CHOICES = [
        (PRIORITY_LOW, _('低')),
        (PRIORITY_MEDIUM, _('中')),
        (PRIORITY_HIGH, _('高')),
        (PRIORITY_URGENT, _('紧急')),
    ]

    CATEGORY_APPROVAL = 'approval'
    CATEGORY_BIDDING = 'bidding'
    CATEGORY_EVALUATION = 'evaluation'
    CATEGORY_CONTRACT = 'contract'
    CATEGORY_PERFORMANCE = 'performance'
    CATEGORY_DEPOSIT = 'deposit'
    CATEGORY_ROOM = 'room'
    CATEGORY_OTHER = 'other'

    CATEGORY_CHOICES = [
        (CATEGORY_APPROVAL, _('审批待办')),
        (CATEGORY_BIDDING, _('招投标待办')),
        (CATEGORY_EVALUATION, _('评标待办')),
        (CATEGORY_CONTRACT, _('合同待办')),
        (CATEGORY_PERFORMANCE, _('业绩待办')),
        (CATEGORY_DEPOSIT, _('保证金待办')),
        (CATEGORY_ROOM, _('场地待办')),
        (CATEGORY_OTHER, _('其他待办')),
    ]

    todo_no = models.CharField(_('待办编号'), max_length=50, unique=True)
    title = models.CharField(_('待办标题'), max_length=200)
    description = models.TextField(_('待办描述'), blank=True, null=True)
    category = models.CharField(_('待办类别'), max_length=30, choices=CATEGORY_CHOICES, default=CATEGORY_OTHER)
    priority = models.CharField(_('优先级'), max_length=30, choices=PRIORITY_CHOICES, default=PRIORITY_MEDIUM)
    status = models.CharField(_('状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_PENDING)
    
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assigned_todos',
        verbose_name=_('指派人')
    )
    assignor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_todos',
        verbose_name=_('创建人')
    )
    cc_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='cc_todos',
        blank=True,
        verbose_name=_('抄送人')
    )

    related_project = models.ForeignKey(
        'projects.Project',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='todos',
        verbose_name=_('关联项目')
    )
    related_section = models.ForeignKey(
        'projects.Section',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='todos',
        verbose_name=_('关联标段')
    )
    related_object_type = models.CharField(_('关联对象类型'), max_length=100, blank=True, null=True)
    related_object_id = models.IntegerField(_('关联对象ID'), null=True, blank=True)
    
    action_url = models.URLField(_('处理链接'), max_length=500, blank=True, null=True)
    
    deadline = models.DateTimeField(_('截止时间'), null=True, blank=True)
    reminder_sent = models.BooleanField(_('是否已发送提醒'), default=False)
    first_reminder_at = models.DateTimeField(_('首次提醒时间'), null=True, blank=True)
    second_reminder_at = models.DateTimeField(_('二次提醒时间'), null=True, blank=True)
    
    started_at = models.DateTimeField(_('开始处理时间'), null=True, blank=True)
    completed_at = models.DateTimeField(_('完成时间'), null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='completed_todos',
        verbose_name=_('完成人')
    )
    completion_note = models.TextField(_('完成备注'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('待办事项')
        verbose_name_plural = _('待办事项')
        ordering = ['-priority', 'deadline', '-created_at']
        indexes = [
            models.Index(fields=['assignee', 'status']),
            models.Index(fields=['deadline']),
            models.Index(fields=['status', 'deadline']),
        ]

    def __str__(self):
        return f"{self.todo_no} - {self.title}"

    def save(self, *args, **kwargs):
        if not self.todo_no:
            self.todo_no = self._generate_todo_no()
        super().save(*args, **kwargs)

    def _generate_todo_no(self):
        today = datetime.now()
        prefix = f"TODO{today.strftime('%Y%m')}"
        latest = TodoItem.objects.filter(
            todo_no__startswith=prefix
        ).order_by('-todo_no').first()
        if latest:
            seq = int(latest.todo_no[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"

    def is_overdue(self):
        if self.deadline and self.status in [TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS]:
            return datetime.now() > self.deadline
        return False

    def complete(self, user, note=None):
        if self.status in [TodoItem.STATUS_COMPLETED, TodoItem.STATUS_CANCELLED, TodoItem.STATUS_EXPIRED]:
            return False
        self.status = TodoItem.STATUS_COMPLETED
        self.completed_at = datetime.now()
        self.completed_by = user
        if note:
            self.completion_note = note
        self.save()
        
        TodoHistory.objects.create(
            todo_item=self,
            user=user,
            action=TodoHistory.ACTION_COMPLETE,
            remark=note or _('完成待办事项')
        )
        return True


class TodoHistory(models.Model):
    ACTION_CREATE = 'create'
    ACTION_ASSIGN = 'assign'
    ACTION_START = 'start'
    ACTION_COMPLETE = 'complete'
    ACTION_CANCEL = 'cancel'
    ACTION_REMINDER = 'reminder'
    ACTION_COMMENT = 'comment'

    ACTION_CHOICES = [
        (ACTION_CREATE, _('创建')),
        (ACTION_ASSIGN, _('指派')),
        (ACTION_START, _('开始处理')),
        (ACTION_COMPLETE, _('完成')),
        (ACTION_CANCEL, _('取消')),
        (ACTION_REMINDER, _('发送提醒')),
        (ACTION_COMMENT, _('评论')),
    ]

    todo_item = models.ForeignKey(
        TodoItem,
        on_delete=models.CASCADE,
        related_name='history',
        verbose_name=_('待办事项')
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='todo_history',
        verbose_name=_('操作人')
    )
    action = models.CharField(_('操作类型'), max_length=30, choices=ACTION_CHOICES)
    remark = models.TextField(_('备注'), blank=True, null=True)
    created_at = models.DateTimeField(_('操作时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('待办操作历史')
        verbose_name_plural = _('待办操作历史')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.todo_item.todo_no} - {self.get_action_display()} - {self.created_at}"


class NotificationLog(models.Model):
    CHANNEL_SITE = 'site'
    CHANNEL_EMAIL = 'email'
    CHANNEL_SMS = 'sms'

    CHANNEL_CHOICES = [
        (CHANNEL_SITE, _('站内信')),
        (CHANNEL_EMAIL, _('邮件')),
        (CHANNEL_SMS, _('短信')),
    ]

    STATUS_SUCCESS = 'success'
    STATUS_FAILED = 'failed'
    STATUS_PENDING = 'pending'

    STATUS_CHOICES = [
        (STATUS_SUCCESS, _('成功')),
        (STATUS_FAILED, _('失败')),
        (STATUS_PENDING, _('待处理')),
    ]

    log_no = models.CharField(_('日志编号'), max_length=50, unique=True)
    channel = models.CharField(_('通知渠道'), max_length=30, choices=CHANNEL_CHOICES)
    template = models.ForeignKey(
        NotificationTemplate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='logs',
        verbose_name=_('消息模板')
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notification_logs',
        verbose_name=_('接收人')
    )
    recipient_info = models.CharField(_('接收人信息'), max_length=200,
        help_text=_('邮箱地址/手机号等'))
    subject = models.CharField(_('消息标题'), max_length=200)
    content_preview = models.TextField(_('内容摘要'), blank=True, null=True)
    status = models.CharField(_('发送状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_PENDING)
    error_message = models.TextField(_('错误信息'), blank=True, null=True)
    sent_at = models.DateTimeField(_('发送时间'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('通知发送日志')
        verbose_name_plural = _('通知发送日志')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.log_no} - {self.get_channel_display()} - {self.status}"

    def save(self, *args, **kwargs):
        if not self.log_no:
            self.log_no = self._generate_log_no()
        super().save(*args, **kwargs)

    def _generate_log_no(self):
        today = datetime.now()
        prefix = f"LOG{today.strftime('%Y%m%d%H%M%S')}"
        return f"{prefix}{0:04d}"


class UserNotificationSetting(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_settings',
        verbose_name=_('用户')
    )
    receive_site_message = models.BooleanField(_('接收站内信'), default=True)
    receive_email = models.BooleanField(_('接收邮件'), default=True)
    receive_sms = models.BooleanField(_('接收短信'), default=False)
    
    email_for_notification = models.EmailField(_('通知邮箱'), blank=True, null=True,
        help_text=_('如果为空，使用用户注册邮箱'))
    phone_for_notification = models.CharField(_('通知手机号'), max_length=20, blank=True, null=True)
    
    project_notification = models.BooleanField(_('项目相关通知'), default=True)
    bidding_notification = models.BooleanField(_('招投标通知'), default=True)
    deposit_notification = models.BooleanField(_('保证金通知'), default=True)
    evaluation_notification = models.BooleanField(_('评标通知'), default=True)
    contract_notification = models.BooleanField(_('合同通知'), default=True)
    performance_notification = models.BooleanField(_('业绩通知'), default=True)
    room_notification = models.BooleanField(_('场地通知'), default=True)
    system_notification = models.BooleanField(_('系统通知'), default=True)
    
    advance_reminder_days = models.IntegerField(_('提前提醒天数'), default=3,
        help_text=_('截止日期提前提醒天数'))
    urgent_reminder_hours = models.IntegerField(_('紧急提醒小时数'), default=24,
        help_text=_('截止前紧急提醒小时数'))
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('用户通知设置')
        verbose_name_plural = _('用户通知设置')

    def __str__(self):
        return f"{self.user.username} - 通知设置"
