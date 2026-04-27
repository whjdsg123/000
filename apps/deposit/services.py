import logging
from decimal import Decimal
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from datetime import datetime

from .models import (
    BidderAccount, DepositTransaction, DepositFreeze, DepositRefund,
    BudgetControl, BudgetUsageRecord
)

logger = logging.getLogger(__name__)


class DepositService:
    @staticmethod
    def get_or_create_account(user):
        try:
            account = BidderAccount.objects.get(bidder=user)
            return account, False
        except BidderAccount.DoesNotExist:
            account = BidderAccount.objects.create(
                bidder=user,
                company_name=user.company_name or user.username,
                total_balance=Decimal('0.00'),
                frozen_balance=Decimal('0.00'),
                available_balance=Decimal('0.00')
            )
            return account, True

    @staticmethod
    @transaction.atomic
    def deposit_funds(account, amount, operated_by=None, remark=None):
        if amount <= 0:
            raise ValueError(_('充值金额必须大于0'))

        before_balance = account.total_balance
        before_frozen = account.frozen_balance

        account.total_balance += amount
        account.save(update_fields=['total_balance', 'updated_at'])

        transaction_record = DepositTransaction.objects.create(
            bidder_account=account,
            transaction_type=DepositTransaction.TRANSACTION_TYPE_DEPOSIT,
            amount=amount,
            before_balance=before_balance,
            after_balance=account.total_balance,
            before_frozen=before_frozen,
            after_frozen=before_frozen,
            status=DepositTransaction.TRANSACTION_STATUS_COMPLETED,
            remark=remark or _('保证金充值'),
            operated_by=operated_by,
            processed_at=datetime.now()
        )

        account.update_balance()
        logger.info(f'[DepositService] 充值成功: 账户={account.id}, 金额={amount}')
        return transaction_record

    @staticmethod
    @transaction.atomic
    def withdraw_funds(account, amount, operated_by=None, remark=None):
        if amount <= 0:
            raise ValueError(_('提现金额必须大于0'))

        if account.available_balance < amount:
            raise ValueError(_('可用余额不足'))

        before_balance = account.total_balance
        before_frozen = account.frozen_balance

        account.total_balance -= amount
        account.save(update_fields=['total_balance', 'updated_at'])

        transaction_record = DepositTransaction.objects.create(
            bidder_account=account,
            transaction_type=DepositTransaction.TRANSACTION_TYPE_WITHDRAW,
            amount=amount,
            before_balance=before_balance,
            after_balance=account.total_balance,
            before_frozen=before_frozen,
            after_frozen=before_frozen,
            status=DepositTransaction.TRANSACTION_STATUS_COMPLETED,
            remark=remark or _('保证金提现'),
            operated_by=operated_by,
            processed_at=datetime.now()
        )

        account.update_balance()
        logger.info(f'[DepositService] 提现成功: 账户={account.id}, 金额={amount}')
        return transaction_record

    @staticmethod
    @transaction.atomic
    def freeze_deposit_for_bid(bid_submission, operated_by=None):
        section = bid_submission.section
        bidder = bid_submission.bidder
        freeze_amount = section.deposit_amount

        if freeze_amount <= 0:
            logger.warning(f'[DepositService] 标段{section.section_code}保证金为0，跳过冻结')
            return None, _('该标段无保证金要求')

        account, _ = DepositService.get_or_create_account(bidder)

        if account.available_balance < freeze_amount:
            raise ValueError(
                _('保证金余额不足。可用余额: %(available)s, 需要冻结: %(required)s') %
                {'available': account.available_balance, 'required': freeze_amount}
            )

        if DepositFreeze.objects.filter(
            bidder_account=account,
            section=section,
            status__in=[
                DepositFreeze.FREEZE_STATUS_FROZEN,
                DepositFreeze.FREEZE_STATUS_PARTIAL_UNFROZEN
            ]
        ).exists():
            raise ValueError(_('该标段已存在有效的保证金冻结记录'))

        before_balance = account.total_balance
        before_frozen = account.frozen_balance
        after_frozen = before_frozen + freeze_amount

        transaction_record = DepositTransaction.objects.create(
            bidder_account=account,
            transaction_type=DepositTransaction.TRANSACTION_TYPE_FREEZE,
            amount=freeze_amount,
            before_balance=before_balance,
            after_balance=before_balance,
            before_frozen=before_frozen,
            after_frozen=after_frozen,
            status=DepositTransaction.TRANSACTION_STATUS_COMPLETED,
            related_section=section,
            related_bid=bid_submission,
            remark=_('投标保证金冻结 - 标段: %(section)s') % {'section': section.section_code},
            operated_by=operated_by,
            processed_at=datetime.now()
        )

        deposit_freeze = DepositFreeze.objects.create(
            bidder_account=account,
            section=section,
            bid_submission=bid_submission,
            freeze_amount=freeze_amount,
            unfrozen_amount=Decimal('0.00'),
            remaining_frozen=freeze_amount,
            status=DepositFreeze.FREEZE_STATUS_FROZEN,
            freeze_reason=_('投标保证金冻结'),
            transaction=transaction_record
        )

        account.frozen_balance = after_frozen
        account.save(update_fields=['frozen_balance', 'updated_at'])
        account.update_balance()

        logger.info(f'[DepositService] 保证金冻结成功: 账户={account.id}, 标段={section.id}, 金额={freeze_amount}')
        return deposit_freeze, _('保证金冻结成功')

    @staticmethod
    @transaction.atomic
    def unfreeze_deposit(deposit_freeze, amount=None, operated_by=None, reason=None):
        account = deposit_freeze.bidder_account
        section = deposit_freeze.section

        if deposit_freeze.status == DepositFreeze.FREEZE_STATUS_UNFROZEN:
            raise ValueError(_('该冻结记录已全部解冻'))

        if amount is None:
            amount = deposit_freeze.remaining_frozen

        if amount <= 0:
            raise ValueError(_('解冻金额必须大于0'))

        if amount > deposit_freeze.remaining_frozen:
            raise ValueError(
                _('解冻金额超过剩余冻结金额。剩余: %(remaining)s, 申请: %(requested)s') %
                {'remaining': deposit_freeze.remaining_frozen, 'requested': amount}
            )

        before_frozen = account.frozen_balance
        after_frozen = before_frozen - amount

        transaction_record = DepositTransaction.objects.create(
            bidder_account=account,
            transaction_type=DepositTransaction.TRANSACTION_TYPE_UNFREEZE,
            amount=amount,
            before_balance=account.total_balance,
            after_balance=account.total_balance,
            before_frozen=before_frozen,
            after_frozen=after_frozen,
            status=DepositTransaction.TRANSACTION_STATUS_COMPLETED,
            related_section=section,
            related_bid=deposit_freeze.bid_submission,
            remark=reason or _('保证金解冻 - 标段: %(section)s') % {'section': section.section_code},
            operated_by=operated_by,
            processed_at=datetime.now()
        )

        deposit_freeze.unfrozen_amount += amount
        deposit_freeze.remaining_frozen = deposit_freeze.freeze_amount - deposit_freeze.unfrozen_amount

        if deposit_freeze.remaining_frozen == 0:
            deposit_freeze.status = DepositFreeze.FREEZE_STATUS_UNFROZEN
            deposit_freeze.unfrozen_at = datetime.now()
        else:
            deposit_freeze.status = DepositFreeze.FREEZE_STATUS_PARTIAL_UNFROZEN

        deposit_freeze.save()

        account.frozen_balance = after_frozen
        account.save(update_fields=['frozen_balance', 'updated_at'])
        account.update_balance()

        logger.info(f'[DepositService] 保证金解冻成功: 冻结记录={deposit_freeze.id}, 金额={amount}')
        return transaction_record, _('解冻成功')

    @staticmethod
    def can_request_refund(deposit_freeze, request_amount):
        if request_amount <= 0:
            return False, _('退款金额必须大于0')

        if deposit_freeze.remaining_frozen < request_amount:
            return False, (
                _('退款金额超过剩余冻结金额。剩余冻结: %(remaining)s, 申请退款: %(requested)s') %
                {'remaining': deposit_freeze.remaining_frozen, 'requested': request_amount}
            )

        if deposit_freeze.status not in [
            DepositFreeze.FREEZE_STATUS_FROZEN,
            DepositFreeze.FREEZE_STATUS_PARTIAL_UNFROZEN
        ]:
            return False, _('冻结记录状态不允许退款')

        return True, ''

    @staticmethod
    @transaction.atomic
    def create_refund_request(deposit_freeze, request_amount, applicant, refund_details=None):
        can_refund, message = DepositService.can_request_refund(deposit_freeze, request_amount)
        if not can_refund:
            raise ValueError(message)

        account = deposit_freeze.bidder_account

        refund = DepositRefund.objects.create(
            bidder_account=account,
            section=deposit_freeze.section,
            deposit_freeze=deposit_freeze,
            request_amount=request_amount,
            status=DepositRefund.REFUND_STATUS_PENDING,
            applicant=applicant,
            refund_bank=refund_details.get('refund_bank') if refund_details else None,
            refund_account=refund_details.get('refund_account') if refund_details else None,
            refund_account_name=refund_details.get('refund_account_name') if refund_details else None,
            remark=refund_details.get('remark') if refund_details else _('保证金退款申请')
        )

        logger.info(f'[DepositService] 退款申请创建成功: 退款={refund.id}, 金额={request_amount}')
        return refund

    @staticmethod
    @transaction.atomic
    def approve_refund(refund, approver, comment=None):
        if refund.status != DepositRefund.REFUND_STATUS_APPROVING:
            raise ValueError(_('退款申请状态不正确，当前状态: %(status)s') %
                           {'status': refund.get_status_display()})

        deposit_freeze = refund.deposit_freeze
        can_refund, message = DepositService.can_request_refund(deposit_freeze, refund.request_amount)
        if not can_refund:
            raise ValueError(message)

        refund.status = DepositRefund.REFUND_STATUS_APPROVED
        refund.approved_by = approver
        refund.approval_remark = comment
        refund.approved_at = datetime.now()
        refund.save()

        try:
            transaction_record, _ = DepositService.unfreeze_deposit(
                deposit_freeze=deposit_freeze,
                amount=refund.request_amount,
                operated_by=approver,
                reason=_('退款审批通过 - 退款编号: %(refund_no)s') % {'refund_no': refund.refund_no}
            )
            refund.transaction = transaction_record
            refund.actual_amount = refund.request_amount
            refund.status = DepositRefund.REFUND_STATUS_COMPLETED
            refund.completed_at = datetime.now()
            refund.save()

            logger.info(f'[DepositService] 退款审批完成: 退款={refund.id}')
            return refund

        except Exception as e:
            logger.error(f'[DepositService] 退款处理失败: {str(e)}')
            refund.status = DepositRefund.REFUND_STATUS_FAILED
            refund.save()
            raise

    @staticmethod
    def get_account_balance(user):
        account, created = DepositService.get_or_create_account(user)
        return {
            'total_balance': account.total_balance,
            'frozen_balance': account.frozen_balance,
            'available_balance': account.available_balance,
            'is_new_account': created
        }

    @staticmethod
    def get_frozen_records(user, include_all=False):
        account, _ = DepositService.get_or_create_account(user)
        queryset = DepositFreeze.objects.filter(bidder_account=account)
        if not include_all:
            queryset = queryset.filter(
                status__in=[
                    DepositFreeze.FREEZE_STATUS_FROZEN,
                    DepositFreeze.FREEZE_STATUS_PARTIAL_UNFROZEN
                ]
            )
        return queryset.select_related('section', 'bid_submission')

    @staticmethod
    def check_bid_eligibility(bid_submission):
        section = bid_submission.section
        if section.deposit_amount <= 0:
            return True, _('无保证金要求')

        account, _ = DepositService.get_or_create_account(bid_submission.bidder)

        if account.available_balance < section.deposit_amount:
            return False, (
                _('保证金余额不足。可用余额: %(available)s, 需要: %(required)s') %
                {'available': account.available_balance, 'required': section.deposit_amount}
            )

        return True, _('保证金充足')


class BudgetService:
    @staticmethod
    @transaction.atomic
    def allocate_budget(budget_control, amount, usage_type, operator, related_section=None, related_contract=None, remark=None):
        if amount <= 0:
            raise ValueError(_('预算分配金额必须大于0'))

        can_allocate, message = budget_control.can_allocate(amount)
        if not can_allocate:
            raise ValueError(message)

        before_budget = budget_control.available_budget

        budget_control.allocate(amount)

        usage_record = BudgetUsageRecord.objects.create(
            budget_control=budget_control,
            usage_type=usage_type,
            amount=amount,
            before_budget=before_budget,
            after_budget=budget_control.available_budget,
            related_section=related_section,
            related_contract=related_contract,
            remark=remark,
            operated_by=operator
        )

        logger.info(f'[BudgetService] 预算分配成功: 预算={budget_control.id}, 金额={amount}')
        return usage_record

    @staticmethod
    def check_section_budget(section):
        from apps.projects.models import Project

        budget_controls = []
        total_allocated = 0

        if section.budget > 0:
            try:
                section_budget = BudgetControl.objects.get(
                    section=section,
                    budget_type=BudgetControl.BUDGET_TYPE_SECTION,
                    is_active=True
                )
                budget_controls.append(section_budget)
            except BudgetControl.DoesNotExist:
                pass

        try:
            project_budget = BudgetControl.objects.get(
                project=section.project,
                budget_type=BudgetControl.BUDGET_TYPE_PROJECT,
                is_active=True
            )
            budget_controls.append(project_budget)
        except BudgetControl.DoesNotExist:
            pass

        for bc in budget_controls:
            if bc.available_budget < section.budget:
                return False, (
                    _('预算不足。预算项: %(name)s, 可用: %(available)s, 需要: %(required)s') %
                    {'name': bc.budget_name, 'available': bc.available_budget, 'required': section.budget}
                )

        return True, _('预算充足')

    @staticmethod
    def get_project_budget_status(project):
        try:
            project_budget = BudgetControl.objects.get(
                project=project,
                budget_type=BudgetControl.BUDGET_TYPE_PROJECT,
                is_active=True
            )
        except BudgetControl.DoesNotExist:
            return None

        section_budgets = BudgetControl.objects.filter(
            project=project,
            budget_type=BudgetControl.BUDGET_TYPE_SECTION,
            is_active=True
        )

        section_summary = []
        for sb in section_budgets:
            section_summary.append({
                'section': sb.section.section_name if sb.section else None,
                'section_code': sb.section.section_code if sb.section else None,
                'total_budget': sb.total_budget,
                'used_budget': sb.used_budget,
                'available_budget': sb.available_budget
            })

        return {
            'project_budget': {
                'total': project_budget.total_budget,
                'used': project_budget.used_budget,
                'available': project_budget.available_budget
            },
            'section_budgets': section_summary
        }
