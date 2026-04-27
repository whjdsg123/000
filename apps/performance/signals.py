import logging
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils.translation import gettext_lazy as _
from datetime import datetime

from .models import PerformanceClaim
from .services import PerformanceClaimService
from apps.notification.services import NotificationService, TodoService

logger = logging.getLogger(__name__)


@receiver(post_save, sender=PerformanceClaim)
def handle_performance_claim_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[PerformanceSignals] 新业绩认领创建: 认领ID={instance.id}, 项目={instance.project_name}')

    if instance.status == PerformanceClaim.STATUS_SUBMITTED:
        _handle_claim_submitted(instance)
    elif instance.status == PerformanceClaim.STATUS_DUPLICATE:
        _handle_duplicate_found(instance)
    elif instance.status == PerformanceClaim.STATUS_APPROVING:
        _handle_claim_approving(instance)
    elif instance.status == PerformanceClaim.STATUS_APPROVED:
        _handle_claim_approved(instance)
    elif instance.status == PerformanceClaim.STATUS_REJECTED:
        _handle_claim_rejected(instance)


def _handle_claim_submitted(claim):
    logger.info(f'[PerformanceSignals] 处理业绩认领提交: 认领ID={claim.id}')

    try:
        PerformanceClaimService.trigger_duplicate_check(claim)
        logger.info(f'[PerformanceSignals] 业绩查重完成: 认领ID={claim.id}, 发现重复={claim.is_duplicate}')

    except Exception as e:
        logger.error(f'[PerformanceSignals] 业绩查重失败: {str(e)}', exc_info=True)


def _handle_duplicate_found(claim):
    logger.info(f'[PerformanceSignals] 处理发现重复业绩: 认领ID={claim.id}')

    duplicate_count = claim.duplicate_performances.count()
    context = {
        'project_name': claim.project_name,
        'company_name': claim.company_name,
        'employer': claim.employer,
        'contract_amount': claim.contract_amount or 0,
        'duplicate_count': duplicate_count,
    }

    NotificationService.notify_user(
        recipient=claim.claimant,
        template_code='PERFORMANCE_DUPLICATE_FOUND',
        context=context,
        related_object=claim
    )

    TodoService.create_todo_and_notify(
        title=_('业绩查重确认：{project_name}').format(project_name=claim.project_name),
        assignee=claim.claimant,
        template_code='PERFORMANCE_DUPLICATE_FOUND',
        context=context,
        category='performance',
        priority='high',
        related_object=claim
    )


def _handle_claim_approving(claim):
    logger.info(f'[PerformanceSignals] 处理业绩认领进入审核: 认领ID={claim.id}')

    from apps.core.models import User

    reviewers = User.objects.filter(
        role__in=['admin', 'project_manager'],
        is_active=True
    )

    for reviewer in reviewers:
        context = {
            'project_name': claim.project_name,
            'company_name': claim.company_name,
            'employer': claim.employer,
            'contract_amount': claim.contract_amount or 0,
            'claimant': claim.claimant.username,
            'submitted_at': claim.submitted_at.strftime('%Y-%m-%d %H:%M') if claim.submitted_at else '',
        }

        TodoService.create_todo_and_notify(
            title=_('业绩审核：{project_name}').format(project_name=claim.project_name),
            assignee=reviewer,
            template_code='EVALUATION_TASK_ASSIGNED',
            context=context,
            category='performance',
            priority='medium',
            related_object=claim
        )

        logger.info(f'[PerformanceSignals] 已分配业绩审核给: 审核人ID={reviewer.id}')


def _handle_claim_approved(claim):
    logger.info(f'[PerformanceSignals] 处理业绩认领审核通过: 认领ID={claim.id}')

    context = {
        'project_name': claim.project_name,
        'company_name': claim.company_name,
        'employer': claim.employer,
        'contract_amount': claim.contract_amount or 0,
        'approval_time': datetime.now().strftime('%Y-%m-%d %H:%M'),
    }

    NotificationService.notify_user(
        recipient=claim.claimant,
        template_code='PROJECT_APPROVED',
        context=context,
        related_object=claim
    )

    logger.info(f'[PerformanceSignals] 业绩认领通过通知已发送: 认领ID={claim.id}')


def _handle_claim_rejected(claim):
    logger.info(f'[PerformanceSignals] 处理业绩认领被驳回: 认领ID={claim.id}')

    context = {
        'project_name': claim.project_name,
        'company_name': claim.company_name,
        'employer': claim.employer,
        'contract_amount': claim.contract_amount or 0,
        'reject_time': datetime.now().strftime('%Y-%m-%d %H:%M'),
    }

    NotificationService.notify_user(
        recipient=claim.claimant,
        template_code='PROJECT_APPROVED',
        context=context,
        related_object=claim
    )

    logger.info(f'[PerformanceSignals] 业绩认领驳回通知已发送: 认领ID={claim.id}')
