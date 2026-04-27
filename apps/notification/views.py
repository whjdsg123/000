import logging
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.csrf import csrf_protect
from django.contrib.auth.decorators import login_required
from django.utils.translation import gettext_lazy as _
from datetime import datetime, timedelta

from .models import SiteMessage, TodoItem, UserNotificationSetting
from .services import SiteMessageService, TodoService, NotificationService, ReminderService

logger = logging.getLogger(__name__)


@login_required
@require_GET
def get_unread_count(request):
    count = SiteMessageService.get_unread_count(request.user)
    
    pending_todos = TodoService.get_pending_todos(request.user).count()
    overdue_todos = TodoService.get_overdue_todos(request.user).count()
    
    return JsonResponse({
        'success': True,
        'data': {
            'unread_messages': count,
            'pending_todos': pending_todos,
            'overdue_todos': overdue_todos,
            'total_alerts': count + pending_todos,
        }
    })


@login_required
@require_GET
def get_messages(request):
    status = request.GET.get('status')
    page = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 20))
    
    queryset = SiteMessage.objects.filter(
        recipient=request.user,
        status__ne=SiteMessage.STATUS_DELETED
    ).select_related('sender', 'related_project', 'related_section')
    
    if status:
        queryset = queryset.filter(status=status)
    
    total = queryset.count()
    start = (page - 1) * page_size
    end = start + page_size
    
    messages = queryset.order_by('-sent_at')[start:end]
    
    data = []
    for msg in messages:
        data.append({
            'id': msg.id,
            'message_no': msg.message_no,
            'sender_id': msg.sender.id if msg.sender else None,
            'sender_name': msg.sender.username if msg.sender else _('系统'),
            'category': msg.category,
            'priority': msg.priority,
            'subject': msg.subject,
            'content': msg.content[:200] + '...' if len(msg.content) > 200 else msg.content,
            'full_content': msg.content,
            'status': msg.status,
            'status_display': msg.get_status_display(),
            'is_important': msg.is_important,
            'read_at': msg.read_at.isoformat() if msg.read_at else None,
            'related_project_id': msg.related_project.id if msg.related_project else None,
            'related_section_id': msg.related_section.id if msg.related_section else None,
            'action_url': msg.action_url,
            'sent_at': msg.sent_at.isoformat(),
        })
    
    return JsonResponse({
        'success': True,
        'data': data,
        'pagination': {
            'page': page,
            'page_size': page_size,
            'total': total,
            'total_pages': (total + page_size - 1) // page_size,
        }
    })


@login_required
@require_POST
@csrf_protect
def mark_message_read(request, message_id):
    try:
        success = SiteMessageService.mark_as_read(message_id, request.user)
        
        if success:
            return JsonResponse({
                'success': True,
                'message': _('已标记为已读')
            })
        else:
            return JsonResponse({
                'success': False,
                'message': _('消息不存在或已被删除')
            }, status=404)
            
    except Exception as e:
        logger.error(f'[NotificationViews] 标记已读失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def mark_all_messages_read(request):
    try:
        count = SiteMessageService.mark_all_as_read(request.user)
        
        return JsonResponse({
            'success': True,
            'message': _('已将 %(count)d 条消息标记为已读') % {'count': count},
            'data': {
                'marked_count': count
            }
        })
        
    except Exception as e:
        logger.error(f'[NotificationViews] 批量标记已读失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_GET
def get_todos(request):
    status = request.GET.get('status')
    include_overdue = request.GET.get('include_overdue', 'true').lower() == 'true'
    
    if status == 'pending':
        todos = TodoService.get_pending_todos(request.user)
    elif status == 'overdue':
        todos = TodoService.get_overdue_todos(request.user)
    else:
        todos = TodoItem.objects.filter(
            assignee=request.user
        ).select_related('assignor', 'related_project', 'related_section').order_by('-priority', 'deadline')
    
    data = []
    for todo in todos:
        is_overdue = False
        if todo.deadline and todo.status in [TodoItem.STATUS_PENDING, TodoItem.STATUS_IN_PROGRESS]:
            is_overdue = datetime.now() > todo.deadline
        
        if not include_overdue and is_overdue and status not in ['overdue']:
            continue
        
        data.append({
            'id': todo.id,
            'todo_no': todo.todo_no,
            'title': todo.title,
            'description': todo.description,
            'category': todo.category,
            'category_display': todo.get_category_display(),
            'priority': todo.priority,
            'priority_display': todo.get_priority_display(),
            'status': todo.status,
            'status_display': todo.get_status_display(),
            'assignor_id': todo.assignor.id if todo.assignor else None,
            'assignor_name': todo.assignor.username if todo.assignor else None,
            'deadline': todo.deadline.isoformat() if todo.deadline else None,
            'is_overdue': is_overdue,
            'started_at': todo.started_at.isoformat() if todo.started_at else None,
            'completed_at': todo.completed_at.isoformat() if todo.completed_at else None,
            'related_project_id': todo.related_project.id if todo.related_project else None,
            'related_section_id': todo.related_section.id if todo.related_section else None,
            'action_url': todo.action_url,
            'created_at': todo.created_at.isoformat(),
        })
    
    return JsonResponse({
        'success': True,
        'data': data,
        'count': len(data),
    })


@login_required
@require_POST
@csrf_protect
def create_todo(request):
    try:
        title = request.POST.get('title')
        assignee_id = request.POST.get('assignee_id')
        category = request.POST.get('category', TodoItem.CATEGORY_OTHER)
        priority = request.POST.get('priority', TodoItem.PRIORITY_MEDIUM)
        description = request.POST.get('description')
        
        deadline_str = request.POST.get('deadline')
        deadline = None
        if deadline_str:
            deadline = datetime.fromisoformat(deadline_str.replace('Z', '+00:00'))
        
        if not title or not assignee_id:
            return JsonResponse({
                'success': False,
                'message': _('缺少必要参数')
            }, status=400)
        
        from apps.core.models import User
        try:
            assignee = User.objects.get(id=assignee_id)
        except User.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('指派人不存在')
            }, status=404)
        
        todo = TodoService.create_todo(
            title=title,
            assignee=assignee,
            category=category,
            priority=priority,
            description=description,
            assignor=request.user,
            deadline=deadline,
        )
        
        return JsonResponse({
            'success': True,
            'message': _('待办已创建'),
            'data': {
                'todo_id': todo.id,
                'todo_no': todo.todo_no,
                'title': todo.title,
                'status': todo.status,
            }
        })
        
    except Exception as e:
        logger.error(f'[NotificationViews] 创建待办失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def start_todo(request, todo_id):
    try:
        try:
            todo = TodoItem.objects.get(
                id=todo_id,
                assignee=request.user
            )
        except TodoItem.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('待办不存在')
            }, status=404)
        
        todo = TodoService.start_todo(todo, request.user)
        
        return JsonResponse({
            'success': True,
            'message': _('已开始处理'),
            'data': {
                'todo_id': todo.id,
                'status': todo.status,
                'started_at': todo.started_at.isoformat(),
            }
        })
        
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)
    except Exception as e:
        logger.error(f'[NotificationViews] 开始待办失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def complete_todo(request, todo_id):
    try:
        completion_note = request.POST.get('completion_note')
        
        try:
            todo = TodoItem.objects.get(
                id=todo_id,
                assignee=request.user
            )
        except TodoItem.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('待办不存在')
            }, status=404)
        
        todo = TodoService.complete_todo(todo, request.user, completion_note)
        
        return JsonResponse({
            'success': True,
            'message': _('待办已完成'),
            'data': {
                'todo_id': todo.id,
                'status': todo.status,
                'completed_at': todo.completed_at.isoformat(),
            }
        })
        
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)
    except Exception as e:
        logger.error(f'[NotificationViews] 完成待办失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def cancel_todo(request, todo_id):
    try:
        reason = request.POST.get('reason', _('用户取消'))
        
        try:
            todo = TodoItem.objects.get(
                id=todo_id,
                assignee=request.user
            )
        except TodoItem.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('待办不存在')
            }, status=404)
        
        todo = TodoService.cancel_todo(todo, request.user, reason)
        
        return JsonResponse({
            'success': True,
            'message': _('待办已取消'),
            'data': {
                'todo_id': todo.id,
                'status': todo.status,
            }
        })
        
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)
    except Exception as e:
        logger.error(f'[NotificationViews] 取消待办失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_GET
def get_notification_settings(request):
    settings, created = UserNotificationSetting.objects.get_or_create(user=request.user)
    
    data = {
        'receive_site_message': settings.receive_site_message,
        'receive_email': settings.receive_email,
        'receive_sms': settings.receive_sms,
        'email_for_notification': settings.email_for_notification,
        'phone_for_notification': settings.phone_for_notification,
        'project_notification': settings.project_notification,
        'bidding_notification': settings.bidding_notification,
        'deposit_notification': settings.deposit_notification,
        'evaluation_notification': settings.evaluation_notification,
        'contract_notification': settings.contract_notification,
        'performance_notification': settings.performance_notification,
        'room_notification': settings.room_notification,
        'system_notification': settings.system_notification,
        'advance_reminder_days': settings.advance_reminder_days,
        'urgent_reminder_hours': settings.urgent_reminder_hours,
    }
    
    return JsonResponse({
        'success': True,
        'data': data,
    })


@login_required
@require_POST
@csrf_protect
def update_notification_settings(request):
    try:
        settings, created = UserNotificationSetting.objects.get_or_create(user=request.user)
        
        settings.receive_site_message = request.POST.get('receive_site_message', 'true').lower() == 'true'
        settings.receive_email = request.POST.get('receive_email', 'true').lower() == 'true'
        settings.receive_sms = request.POST.get('receive_sms', 'false').lower() == 'true'
        
        if 'email_for_notification' in request.POST:
            settings.email_for_notification = request.POST.get('email_for_notification')
        if 'phone_for_notification' in request.POST:
            settings.phone_for_notification = request.POST.get('phone_for_notification')
        
        settings.project_notification = request.POST.get('project_notification', 'true').lower() == 'true'
        settings.bidding_notification = request.POST.get('bidding_notification', 'true').lower() == 'true'
        settings.deposit_notification = request.POST.get('deposit_notification', 'true').lower() == 'true'
        settings.evaluation_notification = request.POST.get('evaluation_notification', 'true').lower() == 'true'
        settings.contract_notification = request.POST.get('contract_notification', 'true').lower() == 'true'
        settings.performance_notification = request.POST.get('performance_notification', 'true').lower() == 'true'
        settings.room_notification = request.POST.get('room_notification', 'true').lower() == 'true'
        settings.system_notification = request.POST.get('system_notification', 'true').lower() == 'true'
        
        if 'advance_reminder_days' in request.POST:
            settings.advance_reminder_days = int(request.POST.get('advance_reminder_days', 3))
        if 'urgent_reminder_hours' in request.POST:
            settings.urgent_reminder_hours = int(request.POST.get('urgent_reminder_hours', 24))
        
        settings.save()
        
        return JsonResponse({
            'success': True,
            'message': _('通知设置已更新')
        })
        
    except Exception as e:
        logger.error(f'[NotificationViews] 更新通知设置失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def trigger_reminders(request):
    if not request.user.is_staff:
        return JsonResponse({
            'success': False,
            'message': _('没有权限执行此操作')
        }, status=403)
    
    try:
        ReminderService.check_deadline_reminders()
        expired_count = ReminderService.check_expired_todos()
        ReminderService.check_bid_deadlines()
        
        return JsonResponse({
            'success': True,
            'message': _('提醒任务已执行'),
            'data': {
                'expired_todos': expired_count
            }
        })
        
    except Exception as e:
        logger.error(f'[NotificationViews] 触发提醒失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)
