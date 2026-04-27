import logging
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils.translation import gettext_lazy as _
from datetime import datetime

from .models import (
    BidSubmission, TenderDocument, ClarificationNotice,
    BidOpening, BidEvaluation, AwardNotice, Contract
)
from apps.deposit.services import DepositService
from apps.notification.services import NotificationService, TodoService

logger = logging.getLogger(__name__)


@receiver(post_save, sender=BidSubmission)
def handle_bid_submission_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[BidSignals] 新投标文件创建: 投标ID={instance.id}, 投标人={instance.bidder.id}')

    if instance.status == BidSubmission.STATUS_SUBMITTED:
        _handle_bid_submitted(instance)


def _handle_bid_submitted(bid_submission):
    section = bid_submission.section
    bidder = bid_submission.bidder

    logger.info(f'[BidSignals] 处理投标提交: 投标ID={bid_submission.id}, 标段={section.id}')

    try:
        eligible, message = DepositService.check_bid_eligibility(bid_submission)
        if not eligible:
            logger.warning(f'[BidSignals] 投标保证金不足: 投标ID={bid_submission.id}, 原因={message}')
            return

        if section.deposit_amount > 0:
            freeze, msg = DepositService.freeze_deposit_for_bid(bid_submission)
            if freeze:
                logger.info(f'[BidSignals] 保证金冻结成功: 冻结记录ID={freeze.id}')

                account_info = DepositService.get_account_balance(bidder)
                context = {
                    'section_name': section.section_name,
                    'section_code': section.section_code,
                    'project_name': section.project.project_name if section.project else '',
                    'amount': section.deposit_amount,
                    'freeze_time': datetime.now().strftime('%Y-%m-%d %H:%M'),
                    'total_balance': account_info['total_balance'],
                    'frozen_balance': account_info['frozen_balance'],
                    'available_balance': account_info['available_balance'],
                }

                NotificationService.notify_user(
                    recipient=bidder,
                    template_code='DEPOSIT_FREEZED',
                    context=context,
                    related_project=section.project,
                    related_section=section
                )
            else:
                logger.warning(f'[BidSignals] 保证金冻结失败: {msg}')

    except Exception as e:
        logger.error(f'[BidSignals] 处理投标提交时出错: {str(e)}', exc_info=True)


@receiver(post_save, sender=BidEvaluation)
def handle_bid_evaluation_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[BidSignals] 新评标创建: 评标ID={instance.id}, 标段={instance.section.id}')

    if instance.status == BidEvaluation.STATUS_IN_PROGRESS:
        _handle_evaluation_started(instance)


def _handle_evaluation_started(evaluation):
    section = evaluation.section
    logger.info(f'[BidSignals] 处理评标开始: 评标ID={evaluation.id}')

    from apps.bidding.models import EvaluatorAssignment

    assignments = EvaluatorAssignment.objects.filter(bid_evaluation=evaluation)
    for assignment in assignments:
        evaluator = assignment.evaluator
        context = {
            'section_name': section.section_name,
            'section_code': section.section_code,
            'project_name': section.project.project_name if section.project else '',
            'start_time': evaluation.started_at.strftime('%Y-%m-%d %H:%M') if evaluation.started_at else '',
            'location': _('系统评标室'),
            'is_leader': assignment.is_leader,
        }

        TodoService.create_todo_and_notify(
            title=_('评标任务：{section_name}').format(section_name=section.section_name),
            assignee=evaluator,
            template_code='EVALUATION_TASK_ASSIGNED',
            context=context,
            category='evaluation',
            priority='high',
            related_project=section.project,
            related_section=section,
        )

        logger.info(f'[BidSignals] 已分配评标任务给专家: 专家ID={evaluator.id}')


@receiver(post_save, sender=AwardNotice)
def handle_award_notice_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[BidSignals] 新中标通知创建: 通知ID={instance.id}, 标段={instance.section.id}')

    if instance.status == AwardNotice.STATUS_PUBLISHED:
        _handle_award_published(instance)


def _handle_award_published(award_notice):
    section = award_notice.section
    awardee = award_notice.awardee

    logger.info(f'[BidSignals] 处理中标公示: 标段={section.id}, 中标人={awardee.id}')

    context = {
        'section_name': section.section_name,
        'section_code': section.section_code,
        'project_name': section.project.project_name if section.project else '',
        'awardee_name': awardee.bidder_company,
        'award_amount': award_notice.award_amount,
        'publish_date': award_notice.publish_date.strftime('%Y-%m-%d %H:%M') if award_notice.publish_date else '',
        'end_publish_date': award_notice.end_publish_date.strftime('%Y-%m-%d %H:%M') if award_notice.end_publish_date else '',
    }

    all_bidders = list(section.bids.values_list('bidder', flat=True).distinct())

    for bidder_id in all_bidders:
        from apps.core.models import User
        try:
            bidder = User.objects.get(id=bidder_id)
            NotificationService.notify_user(
                recipient=bidder,
                template_code='AWARD_RESULT_PUBLISHED',
                context=context,
                related_project=section.project,
                related_section=section
            )
        except User.DoesNotExist:
            pass

    _unfreeze_deposit_for_losers(section, awardee)


def _unfreeze_deposit_for_losers(section, winner_bid):
    from apps.deposit.models import DepositFreeze

    all_bids = section.bids.exclude(id=winner_bid.id)
    for bid in all_bids:
        try:
            freeze = DepositFreeze.objects.get(
                section=section,
                bid_submission=bid
            )
            if freeze.status in [DepositFreeze.FREEZE_STATUS_FROZEN, DepositFreeze.FREEZE_STATUS_PARTIAL_UNFROZEN]:
                DepositService.unfreeze_deposit(
                    deposit_freeze=freeze,
                    reason=_('未中标，保证金解冻')
                )
                logger.info(f'[BidSignals] 未中标人保证金解冻: 投标ID={bid.id}')
        except DepositFreeze.DoesNotExist:
            pass


@receiver(post_save, sender=Contract)
def handle_contract_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[BidSignals] 新合同创建: 合同ID={instance.id}, 标段={instance.section.id}')

    if instance.status == Contract.STATUS_SIGNED:
        _handle_contract_signed(instance)


def _handle_contract_signed(contract):
    section = contract.section
    logger.info(f'[BidSignals] 处理合同签订: 合同ID={contract.id}')

    context = {
        'contract_code': contract.contract_code,
        'contract_name': contract.contract_name,
        'section_name': section.section_name,
        'section_code': section.section_code,
        'project_name': section.project.project_name if section.project else '',
        'contract_amount': contract.contract_amount,
        'signed_date': contract.signed_date.strftime('%Y-%m-%d') if contract.signed_date else '',
        'start_date': contract.start_date.strftime('%Y-%m-%d') if contract.start_date else '',
        'end_date': contract.end_date.strftime('%Y-%m-%d') if contract.end_date else '',
    }

    from apps.core.models import User

    stakeholders = []
    if section.project and section.project.tenderer:
        stakeholders.append(section.project.tenderer)
    if section.project and section.project.project_manager:
        stakeholders.append(section.project.project_manager)

    for stakeholder in stakeholders:
        if stakeholder:
            NotificationService.notify_user(
                recipient=stakeholder,
                template_code='CONTRACT_SIGNED',
                context=context,
                related_project=section.project,
                related_section=section,
                related_object=contract
            )

    _unfreeze_winner_deposit(section)


def _unfreeze_winner_deposit(section):
    from apps.deposit.models import DepositFreeze

    try:
        award_notice = section.award_notice
        winner_bid = award_notice.awardee

        freeze = DepositFreeze.objects.get(
            section=section,
            bid_submission=winner_bid
        )
        if freeze.status in [DepositFreeze.FREEZE_STATUS_FROZEN, DepositFreeze.FREEZE_STATUS_PARTIAL_UNFROZEN]:
            DepositService.unfreeze_deposit(
                deposit_freeze=freeze,
                reason=_('签订合同，保证金解冻')
            )
            logger.info(f'[BidSignals] 中标人保证金解冻: 投标ID={winner_bid.id}')
    except Exception as e:
        logger.warning(f'[BidSignals] 中标人保证金解冻失败: {str(e)}')


@receiver(post_save, sender=TenderDocument)
def handle_tender_document_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[BidSignals] 新招标文件创建: 文档ID={instance.id}, 标段={instance.section.id}')

    if instance.status == TenderDocument.STATUS_PUBLISHED:
        logger.info(f'[BidSignals] 招标文件已发布: 文档ID={instance.id}')


@receiver(post_save, sender=ClarificationNotice)
def handle_clarification_notice_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[BidSignals] 新澄清公告创建: 公告ID={instance.id}, 标段={instance.section.id}')

    if instance.is_published:
        logger.info(f'[BidSignals] 澄清公告已发布: 公告ID={instance.id}')


@receiver(post_save, sender=BidOpening)
def handle_bid_opening_save(sender, instance, created, **kwargs):
    if created:
        logger.info(f'[BidSignals] 新开标记录创建: 开标ID={instance.id}, 标段={instance.section.id}')

    if instance.status == BidOpening.STATUS_COMPLETED:
        logger.info(f'[BidSignals] 开标已完成: 开标ID={instance.id}')
