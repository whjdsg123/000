import logging
import re
from datetime import datetime, timedelta
from decimal import Decimal
from django.db import transaction
from django.template import Template, Context
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from django.core.mail import send_mail
from django.utils.html import strip_tags

from .models import (
    NotificationTemplate, SiteMessage, EmailNotification, TodoItem,
    TodoHistory, NotificationLog, UserNotificationSetting
)

logger = logging.getLogger(__name__)


class TemplateService:
    VARIABLE_PATTERN = re.compile(r'\{(\w+)\}')

    @staticmethod
    def render_template(template_content, context):
        def replace_variable(match):
            var_name = match.group(1)
            value = context.get(var_name, match.group(0))
            return str(value) if value is not None else ''

        return TemplateService.VARIABLE_PATTERN.sub(replace_variable, template_content)

    @staticmethod
    def get_template(template_code):
        try:
            return NotificationTemplate.objects.get(template_code=template_code, is_active=True)
        except NotificationTemplate.DoesNotExist:
            logger.warning(f'[TemplateService] 模板不存在: {template_code}')
            return None

    @staticmethod
    def get_template_for_event(trigger_event):
        return NotificationTemplate.objects.filter(
            trigger_event=trigger_event,
            is_active=True,
            auto_send=True
        ).first()


class SiteMessageService:
    @staticmethod
    @transaction.atomic
    def create_message(recipient, subject, content, category=None, priority=None,
                       related_project=None, related_section=None, related_object=None,
                       action_url=None, sender=None, template=None):
        if priority is None:
            priority = SiteMessage.PRIORITY_MEDIUM

        message = SiteMessage.objects.create(
            recipient=recipient,
            sender=sender,
            template=template,
            category=category or SiteMessage.CATEGORY_OTHER,
            priority=priority,
            subject=subject,
            content=content,
            status=SiteMessage.STATUS_UNREAD,
            related_project=related_project,
            related_section=related_section,
            action_url=action_url
        )

        if related_object:
            message.related_object_type = related_object.__class__.__name__
            message.related_object_id = related_object.id
            message.save()

        NotificationLog.objects.create(
            channel=NotificationLog.CHANNEL_SITE,
            template=template,
            recipient=recipient,
            recipient_info=recipient.username,
            subject=subject,
            content_preview=content[:200] if content else '',
            status=NotificationLog.STATUS_SUCCESS,
            sent_at=datetime.now()
        )

        logger.info(f'[SiteMessageService] 创建站内信: 接收人={recipient.id}, 主题={subject}')
        return message

    @staticmethod
    @transaction.atomic
    def send_message_from_template(recipient, template_code, context, sender=None,
                                    related_project=None, related_section=None, related_object=None):
        template = TemplateService.get_template(template_code)
        if not template:
            return None

        subject = TemplateService.render_template(template.subject, context)
        content = TemplateService.render_template(template.content, context)

        category_map = {
            NotificationTemplate.CATEGORY_PROJECT: SiteMessage.CATEGORY_OTHER,
            NotificationTemplate.CATEGORY_BIDDING: TodoItem.CATEGORY_BIDDING,
            NotificationTemplate.CATEGORY_DEPOSIT: TodoItem.CATEGORY_DEPOSIT,
            NotificationTemplate.CATEGORY_EVALUATION: TodoItem.CATEGORY_EVALUATION,
            NotificationTemplate.CATEGORY_CONTRACT: TodoItem.CATEGORY_CONTRACT,
            NotificationTemplate.CATEGORY_PERFORMANCE: TodoItem.CATEGORY_PERFORMANCE,
            NotificationTemplate.CATEGORY_ROOM: TodoItem.CATEGORY_ROOM,
            NotificationTemplate.CATEGORY_SYSTEM: SiteMessage.CATEGORY_OTHER,
        }

        return SiteMessageService.create_message(
            recipient=recipient,
            subject=subject,
            content=content,
            category=category_map.get(template.category),
            related_project=related_project,
            related_section=related_section,
            related_object=related_object,
            sender=sender,
            template=template
        )

    @staticmethod
    def get_unread_count(user):
        return SiteMessage.objects.filter(
            recipient=user,
            status=SiteMessage.STATUS_UNREAD
        ).count()

    @staticmethod
    def mark_as_read(message_id, user):
        try:
            message = SiteMessage.objects.get(id=message_id, recipient=user)
            return message.mark_as_read()
        except SiteMessage.DoesNotExist:
            return False

    @staticmethod
    def mark_all_as_read(user):
        count = SiteMessage.objects.filter(
            recipient=user,
            status=SiteMessage.STATUS_UNREAD
        ).update(
            status=SiteMessage.STATUS_READ,
            read_at=datetime.now()
        )
        return count


class EmailService:
    @staticmethod
    @transaction.atomic
    def create_email_notification(recipient_email, subject, content, recipient_name=None,
                                   recipient_user=None, template=None, is_html=True,
                                   related_site_message=None, scheduled_at=None):
        email = EmailNotification.objects.create(
            site_message=related_site_message,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            template=template,
            subject=subject,
            content=content,
            is_html=is_html,
            status=EmailNotification.STATUS_PENDING,
            scheduled_at=scheduled_at or datetime.now()
        )

        logger.info(f'[EmailService] 创建邮件通知: 收件人={recipient_email}, 主题={subject}')
        return email

    @staticmethod
    @transaction.atomic
    def send_email(email_notification):
        if email_notification.status != EmailNotification.STATUS_PENDING:
            return False, _('邮件状态不正确')

        email_notification.status = EmailNotification.STATUS_SENDING
        email_notification.send_attempts += 1
        email_notification.save()

        try:
            if email_notification.is_html:
                plain_content = strip_tags(email_notification.content)
                sent = send_mail(
                    subject=email_notification.subject,
                    message=plain_content,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[email_notification.recipient_email],
                    html_message=email_notification.content,
                    fail_silently=False,
                )
            else:
                sent = send_mail(
                    subject=email_notification.subject,
                    message=email_notification.content,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[email_notification.recipient_email],
                    fail_silently=False,
                )

            if sent:
                email_notification.status = EmailNotification.STATUS_SENT
                email_notification.sent_at = datetime.now()
                email_notification.save()

                NotificationLog.objects.create(
                    channel=NotificationLog.CHANNEL_EMAIL,
                    template=email_notification.template,
                    recipient=email_notification.site_message.recipient if email_notification.site_message else None,
                    recipient_info=email_notification.recipient_email,
                    subject=email_notification.subject,
                    content_preview=email_notification.content[:200] if email_notification.content else '',
                    status=NotificationLog.STATUS_SUCCESS,
                    sent_at=datetime.now()
                )

                logger.info(f'[EmailService] 邮件发送成功: 邮件ID={email_notification.id}')
                return True, _('发送成功')
            else:
                raise Exception('send_mail returned 0')

        except Exception as e:
            email_notification.status = EmailNotification.STATUS_FAILED
            email_notification.last_error = str(e)
            email_notification.save()

            NotificationLog.objects.create(
                channel=NotificationLog.CHANNEL_EMAIL,
                template=email_notification.template,
                recipient=email_notification.site_message.recipient if email_notification.site_message else None,
                recipient_info=email_notification.recipient_email,
                subject=email_notification.subject,
                content_preview=email_notification.content[:200] if email_notification.content else '',
                status=NotificationLog.STATUS_FAILED,
                error_message=str(e)
            )

            logger.error(f'[EmailService] 邮件发送失败: 邮件ID={email_notification.id}, 错误={str(e)}')
            return False, str(e)

    @staticmethod
    @transaction.atomic
    def send_email_from_template(recipient_user, template_code, context,
                                  related_project=None, related_section=None):
        template = TemplateService.get_template(template_code)
        if not template:
            return None, _('模板不存在')

        user_settings, _ = UserNotificationSetting.objects.get_or_create(user=recipient_user)
        if not user_settings.receive_email:
            return None, _('用户设置不接收邮件')

        subject = TemplateService.render_template(template.subject, context)
        content = TemplateService.render_template(
            template.email_content or template.content,
            context
        )
        email_subject = TemplateService.render_template(
            template.email_subject or template.subject,
            context
        )

        recipient_email = user_settings.email_for_notification or recipient_user.email
        if not recipient_email:
            return None, _('用户没有设置邮箱')

        site_message = None
        if template.channel in [NotificationTemplate.CHANNEL_SITE, NotificationTemplate.CHANNEL_ALL]:
            site_message = SiteMessageService.create_message(
                recipient=recipient_user,
                subject=subject,
                content=content,
                related_project=related_project,
                related_section=related_section,
                template=template
            )

        email = EmailService.create_email_notification(
            recipient_email=recipient_email,
            subject=email_subject,
            content=content,
            recipient_name=recipient_user.username,
            recipient_user=recipient_user,
            template=template,
            related_site_message=site_message
        )

        success, message = EmailService.send_email(email)
        return email, message


class TodoService:
    @staticmethod
    @transaction.atomic
    def create_todo(title, assignee, category=None, priority=None, description=None,
                    assignor=None, deadline=None, related_project=None, related_section=None,
                    related_object=None, action_url=None, cc_users=None):
        if category is None:
            category = TodoItem.CATEGORY_OTHER
        if priority is None:
            priority = TodoItem.PRIORITY_MEDIUM

        todo = TodoItem.objects.create(
            title=title,
            description=description,
            category=category,
            priority=priority,
            assignee=assignee,
            assignor=assignor,
            deadline=deadline,
            related_project=related_project,
            related_section=related_section,
            action_url=action_url
        )

        if related_object:
            todo.related_object_type = related_object.__class__.__name__
            todo.related_object_id = related_object.id
            todo.save()

        if cc_users:
            todo.cc_users.set(cc_users)

        TodoHistory.objects.create(
            todo_item=todo,
            user=assignor or assignee,
            action=TodoHistory.ACTION_CREATE,
            remark=_('创建待办事项')
        )

        logger.info(f'[TodoService] 创建待办: 指派人={assignee.id}, 标题={title}')
        return todo

    @staticmethod
    @transaction.atomic
    def start_todo(todo, user):
        if todo.status != TodoItem.STATUS_PENDING:
            raise ValueError(_('只有待处理的待办可以开始处理'))

        todo.status = TodoItem.STATUS_IN_PROGRESS
        todo.started_at = datetime.now()
        todo.save()

        TodoHistory.objects.create(
            todo_item=todo,
            user=user,
            action=TodoHistory.ACTION_START,
            remark=_('开始处理')
        )

        logger.info(f'[TodoService] 开始处理待办: 待办ID={todo.id}')
        return todo

    @staticmethod
    @transaction.atomic
    def complete_todo(todo, user, completion_note=None):
        if todo.status not in [TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS]:
            raise ValueError(_('当前状态不允许完成'))

        todo.status = TodoItem.STATUS_COMPLETED
        todo.completed_at = datetime.now()
        todo.completed_by = user
        todo.completion_note = completion_note
        todo.save()

        TodoHistory.objects.create(
            todo_item=todo,
            user=user,
            action=TodoHistory.ACTION_COMPLETE,
            remark=completion_note or _('完成待办事项')
        )

        logger.info(f'[TodoService] 完成待办: 待办ID={todo.id}')
        return todo

    @staticmethod
    @transaction.atomic
    def cancel_todo(todo, user, reason=None):
        if todo.status in [TodoItem.STATUS_COMPLETED, TodoItem.STATUS_CANCELLED, TodoItem.STATUS_EXPIRED]:
            raise ValueError(_('当前状态不允许取消'))

        todo.status = TodoItem.STATUS_CANCELLED
        todo.save()

        TodoHistory.objects.create(
            todo_item=todo,
            user=user,
            action=TodoHistory.ACTION_CANCEL,
            remark=reason or _('取消待办事项')
        )

        logger.info(f'[TodoService] 取消待办: 待办ID={todo.id}')
        return todo

    @staticmethod
    def get_pending_todos(user):
        return TodoItem.objects.filter(
            assignee=user,
            status__in=[TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS]
        ).select_related('related_project', 'related_section').order_by('-priority', 'deadline')

    @staticmethod
    def get_overdue_todos(user):
        now = datetime.now()
        return TodoItem.objects.filter(
            assignee=user,
            status__in=[TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS],
            deadline__lt=now
        ).select_related('related_project', 'related_section').order_by('deadline')


class NotificationService:
    @staticmethod
    def notify_user(recipient, template_code, context, sender=None,
                    related_project=None, related_section=None, related_object=None,
                    channels=None):
        if channels is None:
            channels = ['site', 'email']

        results = {}

        if 'site' in channels:
            site_message = SiteMessageService.send_message_from_template(
                recipient=recipient,
                template_code=template_code,
                context=context,
                sender=sender,
                related_project=related_project,
                related_section=related_section,
                related_object=related_object
            )
            results['site'] = site_message

        if 'email' in channels:
            email, message = EmailService.send_email_from_template(
                recipient_user=recipient,
                template_code=template_code,
                context=context,
                related_project=related_project,
                related_section=related_section
            )
            results['email'] = {'email': email, 'message': message}

        return results

    @staticmethod
    def create_todo_and_notify(title, assignee, template_code, context, category=None,
                                priority=None, deadline=None, related_project=None,
                                related_section=None, action_url=None):
        todo = TodoService.create_todo(
            title=title,
            assignee=assignee,
            category=category,
            priority=priority,
            deadline=deadline,
            related_project=related_project,
            related_section=related_section,
            action_url=action_url
        )

        context['todo_title'] = title
        context['todo_deadline'] = deadline.strftime('%Y-%m-%d %H:%M') if deadline else ''
        context['action_url'] = action_url or ''

        NotificationService.notify_user(
            recipient=assignee,
            template_code=template_code,
            context=context,
            related_project=related_project,
            related_section=related_section
        )

        return todo


class ReminderService:
    @staticmethod
    def check_deadline_reminders():
        now = datetime.now()
        one_day_later = now + timedelta(days=1)
        three_days_later = now + timedelta(days=3)
        urgent_threshold = now + timedelta(hours=24)

        todos_needing_reminder = TodoItem.objects.filter(
            status__in=[TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS],
            deadline__isnull=False,
            reminder_sent=False
        ).select_related('assignee')

        for todo in todos_needing_reminder:
            if not todo.deadline:
                continue

            needs_reminder = False
            reminder_type = None

            if three_days_later >= todo.deadline > one_day_later:
                needs_reminder = True
                reminder_type = 'first'
            elif one_day_later >= todo.deadline > urgent_threshold:
                needs_reminder = True
                reminder_type = 'second'
            elif urgent_threshold >= todo.deadline > now:
                needs_reminder = True
                reminder_type = 'urgent'

            if needs_reminder:
                ReminderService._send_todo_reminder(todo, reminder_type)

    @staticmethod
    def _send_todo_reminder(todo, reminder_type):
        context = {
            'todo_title': todo.title,
            'todo_description': todo.description or '',
            'deadline': todo.deadline.strftime('%Y-%m-%d %H:%M'),
            'reminder_type': reminder_type,
        }

        template_code_map = {
            'first': 'TODO_REMINDER_3DAYS',
            'second': 'TODO_REMINDER_1DAY',
            'urgent': 'TODO_REMINDER_URGENT',
        }

        template_code = template_code_map.get(reminder_type)
        if not template_code:
            return

        NotificationService.notify_user(
            recipient=todo.assignee,
            template_code=template_code,
            context=context,
            related_project=todo.related_project,
            related_section=todo.related_section
        )

        if reminder_type == 'first':
            todo.first_reminder_at = datetime.now()
        elif reminder_type == 'second':
            todo.second_reminder_at = datetime.now()

        if reminder_type == 'urgent':
            todo.reminder_sent = True

        todo.save()

        TodoHistory.objects.create(
            todo_item=todo,
            user=todo.assignee,
            action=TodoHistory.ACTION_REMINDER,
            remark=f'{reminder_type}提醒已发送'
        )

        logger.info(f'[ReminderService] 发送待办提醒: 待办ID={todo.id}, 类型={reminder_type}')

    @staticmethod
    def check_expired_todos():
        now = datetime.now()
        expired_todos = TodoItem.objects.filter(
            status__in=[TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS],
            deadline__lt=now
        )

        count = expired_todos.update(status=TodoItem.STATUS_EXPIRED)
        if count > 0:
            logger.info(f'[ReminderService] 标记过期待办: {count} 条')

        return count

    @staticmethod
    def check_bid_deadlines():
        from apps.projects.models import Section
        from apps.bidding.models import BidSubmission

        now = datetime.now()
        soon_deadlines = Section.objects.filter(
            status=Section.STATUS_TENDERING,
            tendering_end_date__isnull=False,
            tendering_end_date__gt=now,
            tendering_end_date__lte=now + timedelta(days=3)
        ).select_related('project')

        for section in soon_deadlines:
            time_left = section.tendering_end_date - now
            hours_left = time_left.total_seconds() / 3600

            if hours_left <= 24:
                reminder_type = 'urgent'
            elif hours_left <= 72:
                reminder_type = 'soon'
            else:
                continue

            bids = BidSubmission.objects.filter(
                section=section,
                status=BidSubmission.STATUS_DRAFT
            ).select_related('bidder')

            for bid in bids:
                context = {
                    'section_name': section.section_name,
                    'section_code': section.section_code,
                    'project_name': section.project.project_name,
                    'deadline': section.tendering_end_date.strftime('%Y-%m-%d %H:%M'),
                    'hours_left': round(hours_left, 1),
                    'reminder_type': reminder_type,
                }

                template_code = 'BID_DEADLINE_URGENT' if hours_left <= 24 else 'BID_DEADLINE_SOON'

                NotificationService.notify_user(
                    recipient=bid.bidder,
                    template_code=template_code,
                    context=context,
                    related_project=section.project,
                    related_section=section,
                    related_object=bid
                )

                logger.info(f'[ReminderService] 发送截标提醒: 标段={section.id}, 投标人={bid.bidder.id}')


class NotificationTemplateProvider:
    DEFAULT_TEMPLATES = [
        {
            'template_code': 'PROJECT_APPROVED',
            'template_name': '项目立项通过通知',
            'category': NotificationTemplate.CATEGORY_PROJECT,
            'trigger_event': 'project_approved',
            'subject': '您的项目「{project_name}」已通过立项审批',
            'content': '''
            您好，

            您申请的项目「{project_name}」（编号：{project_code}）已通过立项审批。

            项目详情：
            - 项目名称：{project_name}
            - 项目编号：{project_code}
            - 项目类型：{project_type}
            - 总预算：{total_budget} 元

            请登录系统查看详情并进行后续操作。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'BID_DEADLINE_SOON',
            'template_name': '截标日期即将到来',
            'category': NotificationTemplate.CATEGORY_BIDDING,
            'trigger_event': 'bid_deadline_soon',
            'subject': '提醒：标段「{section_name}」即将截标',
            'content': '''
            您好，

            您正在参与的标段「{section_name}」即将截标，请及时提交投标文件。

            截标信息：
            - 项目名称：{project_name}
            - 标段名称：{section_name}
            - 标段编号：{section_code}
            - 截标时间：{deadline}
            - 剩余时间：{hours_left} 小时

            请确保在截标时间前完成投标文件的提交。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'BID_DEADLINE_URGENT',
            'template_name': '截标日期紧急提醒',
            'category': NotificationTemplate.CATEGORY_BIDDING,
            'trigger_event': 'bid_deadline_urgent',
            'subject': '【紧急提醒】标段「{section_name}」即将截标',
            'content': '''
            您好，

            【紧急提醒】您正在参与的标段「{section_name}」即将截标！

            截标信息：
            - 项目名称：{project_name}
            - 标段名称：{section_name}
            - 截标时间：{deadline}
            - 剩余时间：{hours_left} 小时

            请立即登录系统提交投标文件，避免错过截标时间。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'DEPOSIT_FREEZED',
            'template_name': '保证金冻结通知',
            'category': NotificationTemplate.CATEGORY_DEPOSIT,
            'trigger_event': 'deposit_freezed',
            'subject': '保证金冻结通知 - 标段「{section_name}」',
            'content': '''
            您好，

            您参与投标的标段「{section_name}」保证金已被冻结。

            冻结详情：
            - 标段名称：{section_name}
            - 标段编号：{section_code}
            - 冻结金额：{amount} 元
            - 冻结时间：{freeze_time}

            您的账户信息：
            - 总余额：{total_balance} 元
            - 冻结余额：{frozen_balance} 元
            - 可用余额：{available_balance} 元

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'EVALUATION_TASK_ASSIGNED',
            'template_name': '评标任务分配通知',
            'category': NotificationTemplate.CATEGORY_EVALUATION,
            'trigger_event': 'evaluation_task_assigned',
            'subject': '您有新的评标任务待处理 - 标段「{section_name}」',
            'content': '''
            您好，

            您已被分配为标段「{section_name}」的评标专家，请及时处理评标任务。

            评标信息：
            - 标段名称：{section_name}
            - 标段编号：{section_code}
            - 项目名称：{project_name}
            - 评标开始时间：{start_time}
            - 评标地点：{location}

            请登录系统查看评标详情并开始评标工作。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'AWARD_RESULT_PUBLISHED',
            'template_name': '中标结果公示通知',
            'category': NotificationTemplate.CATEGORY_BIDDING,
            'trigger_event': 'award_published',
            'subject': '中标结果公示 - 标段「{section_name}」',
            'content': '''
            您好，

            标段「{section_name}」的中标结果已公示。

            中标信息：
            - 标段名称：{section_name}
            - 标段编号：{section_code}
            - 项目名称：{project_name}
            - 中标单位：{awardee_name}
            - 中标金额：{award_amount} 元
            - 公示开始时间：{publish_date}
            - 公示结束时间：{end_publish_date}

            请登录系统查看详细的中标结果。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'PERFORMANCE_DUPLICATE_FOUND',
            'template_name': '业绩查重发现重复',
            'category': NotificationTemplate.CATEGORY_PERFORMANCE,
            'trigger_event': 'performance_duplicate_found',
            'subject': '业绩认领查重发现疑似重复',
            'content': '''
            您好，

            您提交的业绩认领「{project_name}」在查重时发现疑似重复业绩。

            业绩信息：
            - 项目名称：{project_name}
            - 承建单位：{company_name}
            - 建设单位：{employer}
            - 合同金额：{contract_amount} 元

            系统已发现 {duplicate_count} 个疑似重复的业绩记录，请登录系统查看详情并确认。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'ROOM_RESERVATION_CONFIRMED',
            'template_name': '场地预约确认通知',
            'category': NotificationTemplate.CATEGORY_ROOM,
            'trigger_event': 'room_reservation_confirmed',
            'subject': '场地预约已确认 - {room_name}',
            'content': '''
            您好，

            您的场地预约已确认。

            预约详情：
            - 场地名称：{room_name}
            - 场地编号：{room_code}
            - 预约用途：{purpose}
            - 开始时间：{start_time}
            - 结束时间：{end_time}

            请在预约时间前30分钟到达场地，使用二维码扫码入场。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'TODO_REMINDER_3DAYS',
            'template_name': '待办3天提醒',
            'category': NotificationTemplate.CATEGORY_SYSTEM,
            'trigger_event': 'todo_reminder_3days',
            'subject': '待办提醒：「{todo_title}」将在3天内到期',
            'content': '''
            您好，

            您有一项待办事项「{todo_title}」将在3天内到期。

            待办详情：
            - 标题：{todo_title}
            - 描述：{todo_description}
            - 截止时间：{deadline}

            请及时处理该待办事项。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'TODO_REMINDER_1DAY',
            'template_name': '待办1天提醒',
            'category': NotificationTemplate.CATEGORY_SYSTEM,
            'trigger_event': 'todo_reminder_1day',
            'subject': '待办提醒：「{todo_title}」将在1天内到期',
            'content': '''
            您好，

            您有一项待办事项「{todo_title}」将在1天内到期，请尽快处理。

            待办详情：
            - 标题：{todo_title}
            - 截止时间：{deadline}

            请立即登录系统处理该待办事项。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'TODO_REMINDER_URGENT',
            'template_name': '待办紧急提醒',
            'category': NotificationTemplate.CATEGORY_SYSTEM,
            'trigger_event': 'todo_reminder_urgent',
            'subject': '【紧急】待办事项「{todo_title}」即将到期',
            'content': '''
            您好，

            【紧急提醒】您有一项待办事项「{todo_title}」即将到期！

            待办详情：
            - 标题：{todo_title}
            - 截止时间：{deadline}

            请立即处理该待办事项，避免逾期。

            此致，
            招投标管理系统
            ''',
        },
        {
            'template_code': 'CONTRACT_SIGNED',
            'template_name': '合同签订通知',
            'category': NotificationTemplate.CATEGORY_CONTRACT,
            'trigger_event': 'contract_signed',
            'subject': '合同已签订 - {contract_name}',
            'content': '''
            您好，

            标段「{section_name}」的合同已签订。

            合同详情：
            - 合同编号：{contract_code}
            - 合同名称：{contract_name}
            - 标段名称：{section_name}
            - 合同金额：{contract_amount} 元
            - 签订日期：{signed_date}
            - 合同开始日期：{start_date}
            - 合同结束日期：{end_date}

            请登录系统查看合同详情。

            此致，
            招投标管理系统
            ''',
        },
    ]

    @staticmethod
    @transaction.atomic
    def init_templates():
        created_count = 0
        for template_data in NotificationTemplateProvider.DEFAULT_TEMPLATES:
            template, created = NotificationTemplate.objects.get_or_create(
                template_code=template_data['template_code'],
                defaults=template_data
            )
            if created:
                created_count += 1

        logger.info(f'[NotificationTemplateProvider] 初始化模板完成，创建了 {created_count} 个模板')
        return created_count
