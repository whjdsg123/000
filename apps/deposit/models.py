from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from django.db import transaction


class BidderAccount(models.Model):
    bidder = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='deposit_account',
        verbose_name=_('投标人')
    )
    company_name = models.CharField(_('单位名称'), max_length=200)
    total_balance = models.DecimalField(_('总余额'), max_digits=18, decimal_places=2, default=0)
    frozen_balance = models.DecimalField(_('冻结余额'), max_digits=18, decimal_places=2, default=0)
    available_balance = models.DecimalField(_('可用余额'), max_digits=18, decimal_places=2, default=0)
    is_active = models.BooleanField(_('账户状态'), default=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('投标人保证金账户')
        verbose_name_plural = _('投标人保证金账户')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.company_name} - 保证金账户"

    def update_balance(self):
        self.available_balance = self.total_balance - self.frozen_balance
        self.save(update_fields=['available_balance', 'updated_at'])


class DepositTransaction(models.Model):
    TRANSACTION_TYPE_DEPOSIT = 'deposit'
    TRANSACTION_TYPE_WITHDRAW = 'withdraw'
    TRANSACTION_TYPE_FREEZE = 'freeze'
    TRANSACTION_TYPE_UNFREEZE = 'unfreeze'
    TRANSACTION_TYPE_REFUND = 'refund'

    TRANSACTION_TYPE_CHOICES = [
        (TRANSACTION_TYPE_DEPOSIT, _('充值')),
        (TRANSACTION_TYPE_WITHDRAW, _('提现')),
        (TRANSACTION_TYPE_FREEZE, _('冻结')),
        (TRANSACTION_TYPE_UNFREEZE, _('解冻')),
        (TRANSACTION_TYPE_REFUND, _('退款')),
    ]

    TRANSACTION_STATUS_PENDING = 'pending'
    TRANSACTION_STATUS_COMPLETED = 'completed'
    TRANSACTION_STATUS_FAILED = 'failed'
    TRANSACTION_STATUS_CANCELLED = 'cancelled'

    TRANSACTION_STATUS_CHOICES = [
        (TRANSACTION_STATUS_PENDING, _('待处理')),
        (TRANSACTION_STATUS_COMPLETED, _('已完成')),
        (TRANSACTION_STATUS_FAILED, _('失败')),
        (TRANSACTION_STATUS_CANCELLED, _('已取消')),
    ]

    bidder_account = models.ForeignKey(
        BidderAccount,
        on_delete=models.PROTECT,
        related_name='transactions',
        verbose_name=_('账户')
    )
    transaction_no = models.CharField(_('交易编号'), max_length=50, unique=True)
    transaction_type = models.CharField(_('交易类型'), max_length=30, choices=TRANSACTION_TYPE_CHOICES)
    amount = models.DecimalField(_('交易金额'), max_digits=18, decimal_places=2)
    before_balance = models.DecimalField(_('交易前余额'), max_digits=18, decimal_places=2)
    after_balance = models.DecimalField(_('交易后余额'), max_digits=18, decimal_places=2)
    before_frozen = models.DecimalField(_('交易前冻结'), max_digits=18, decimal_places=2, default=0)
    after_frozen = models.DecimalField(_('交易后冻结'), max_digits=18, decimal_places=2, default=0)
    status = models.CharField(_('交易状态'), max_length=30, choices=TRANSACTION_STATUS_CHOICES, 
                              default=TRANSACTION_STATUS_PENDING)
    related_section = models.ForeignKey(
        'projects.Section',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='deposit_transactions',
        verbose_name=_('关联标段')
    )
    related_bid = models.ForeignKey(
        'bidding.BidSubmission',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='deposit_transactions',
        verbose_name=_('关联投标')
    )
    remark = models.TextField(_('备注'), blank=True, null=True)
    operated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='operated_deposits',
        verbose_name=_('操作人')
    )
    processed_at = models.DateTimeField(_('处理时间'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('保证金交易流水')
        verbose_name_plural = _('保证金交易流水')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.transaction_no} - {self.get_transaction_type_display()}"

    def save(self, *args, **kwargs):
        if not self.transaction_no:
            self.transaction_no = self._generate_transaction_no()
        super().save(*args, **kwargs)

    def _generate_transaction_no(self):
        from datetime import datetime
        today = datetime.now()
        prefix = f"DEP{today.strftime('%Y%m%d%H%M%S')}"
        latest = DepositTransaction.objects.filter(
            transaction_no__startswith=f"DEP{today.strftime('%Y%m%d')}"
        ).order_by('-transaction_no').first()
        if latest:
            seq = int(latest.transaction_no[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"


class DepositFreeze(models.Model):
    FREEZE_STATUS_FROZEN = 'frozen'
    FREEZE_STATUS_PARTIAL_UNFROZEN = 'partial_unfrozen'
    FREEZE_STATUS_UNFROZEN = 'unfrozen'

    FREEZE_STATUS_CHOICES = [
        (FREEZE_STATUS_FROZEN, _('已冻结')),
        (FREEZE_STATUS_PARTIAL_UNFROZEN, _('部分解冻')),
        (FREEZE_STATUS_UNFROZEN, _('已解冻')),
    ]

    bidder_account = models.ForeignKey(
        BidderAccount,
        on_delete=models.PROTECT,
        related_name='freezes',
        verbose_name=_('账户')
    )
    section = models.ForeignKey(
        'projects.Section',
        on_delete=models.PROTECT,
        related_name='deposit_freezes',
        verbose_name=_('标段')
    )
    bid_submission = models.ForeignKey(
        'bidding.BidSubmission',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='deposit_freezes',
        verbose_name=_('投标文件')
    )
    freeze_amount = models.DecimalField(_('冻结金额'), max_digits=18, decimal_places=2)
    unfrozen_amount = models.DecimalField(_('已解冻金额'), max_digits=18, decimal_places=2, default=0)
    remaining_frozen = models.DecimalField(_('剩余冻结金额'), max_digits=18, decimal_places=2)
    status = models.CharField(_('冻结状态'), max_length=30, choices=FREEZE_STATUS_CHOICES,
                              default=FREEZE_STATUS_FROZEN)
    freeze_reason = models.CharField(_('冻结原因'), max_length=200, default=_('投标保证金冻结'))
    transaction = models.ForeignKey(
        DepositTransaction,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='freezes',
        verbose_name=_('交易记录')
    )
    frozen_at = models.DateTimeField(_('冻结时间'), auto_now_add=True)
    unfrozen_at = models.DateTimeField(_('解冻时间'), null=True, blank=True)
    remark = models.TextField(_('备注'), blank=True, null=True)

    class Meta:
        verbose_name = _('保证金冻结记录')
        verbose_name_plural = _('保证金冻结记录')
        ordering = ['-frozen_at']
        unique_together = ['bidder_account', 'section']

    def __str__(self):
        return f"{self.bidder_account.company_name} - {self.section.section_code} 冻结"

    def save(self, *args, **kwargs):
        self.remaining_frozen = self.freeze_amount - self.unfrozen_amount
        super().save(*args, **kwargs)


class DepositRefund(models.Model):
    REFUND_STATUS_PENDING = 'pending'
    REFUND_STATUS_APPROVING = 'approving'
    REFUND_STATUS_APPROVED = 'approved'
    REFUND_STATUS_REJECTED = 'rejected'
    REFUND_STATUS_PROCESSING = 'processing'
    REFUND_STATUS_COMPLETED = 'completed'
    REFUND_STATUS_FAILED = 'failed'

    REFUND_STATUS_CHOICES = [
        (REFUND_STATUS_PENDING, _('待提交')),
        (REFUND_STATUS_APPROVING, _('审批中')),
        (REFUND_STATUS_APPROVED, _('已批准')),
        (REFUND_STATUS_REJECTED, _('已驳回')),
        (REFUND_STATUS_PROCESSING, _('处理中')),
        (REFUND_STATUS_COMPLETED, _('已完成')),
        (REFUND_STATUS_FAILED, _('退款失败')),
    ]

    bidder_account = models.ForeignKey(
        BidderAccount,
        on_delete=models.PROTECT,
        related_name='refunds',
        verbose_name=_('账户')
    )
    section = models.ForeignKey(
        'projects.Section',
        on_delete=models.PROTECT,
        related_name='deposit_refunds',
        verbose_name=_('标段')
    )
    deposit_freeze = models.ForeignKey(
        DepositFreeze,
        on_delete=models.PROTECT,
        related_name='refunds',
        verbose_name=_('冻结记录')
    )
    refund_no = models.CharField(_('退款编号'), max_length=50, unique=True)
    request_amount = models.DecimalField(_('申请退款金额'), max_digits=18, decimal_places=2)
    actual_amount = models.DecimalField(_('实际退款金额'), max_digits=18, decimal_places=2, null=True, blank=True)
    status = models.CharField(_('退款状态'), max_length=30, choices=REFUND_STATUS_CHOICES,
                              default=REFUND_STATUS_PENDING)
    refund_bank = models.CharField(_('退款银行'), max_length=100, blank=True, null=True)
    refund_account = models.CharField(_('退款账号'), max_length=100, blank=True, null=True)
    refund_account_name = models.CharField(_('退款账户名'), max_length=200, blank=True, null=True)
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='refund_applications',
        verbose_name=_('申请人')
    )
    approval_remark = models.TextField(_('审批意见'), blank=True, null=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='refund_approvals',
        verbose_name=_('审批人')
    )
    approved_at = models.DateTimeField(_('审批时间'), null=True, blank=True)
    transaction = models.ForeignKey(
        DepositTransaction,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='refunds',
        verbose_name=_('交易记录')
    )
    completed_at = models.DateTimeField(_('完成时间'), null=True, blank=True)
    remark = models.TextField(_('备注'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('保证金退款申请')
        verbose_name_plural = _('保证金退款申请')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.refund_no} - {self.bidder_account.company_name} 退款"

    def save(self, *args, **kwargs):
        if not self.refund_no:
            self.refund_no = self._generate_refund_no()
        super().save(*args, **kwargs)

    def _generate_refund_no(self):
        from datetime import datetime
        today = datetime.now()
        prefix = f"REF{today.strftime('%Y%m%d')}"
        latest = DepositRefund.objects.filter(
            refund_no__startswith=f"REF{today.strftime('%Y%m%d')}"
        ).order_by('-refund_no').first()
        if latest:
            seq = int(latest.refund_no[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"

    def can_refund(self):
        if self.deposit_freeze.remaining_frozen < self.request_amount:
            return False, _('退款金额超过剩余冻结金额')
        if self.deposit_freeze.status != DepositFreeze.FREEZE_STATUS_FROZEN and \
           self.deposit_freeze.status != DepositFreeze.FREEZE_STATUS_PARTIAL_UNFROZEN:
            return False, _('冻结记录状态不允许退款')
        return True, ''


class BudgetControl(models.Model):
    BUDGET_TYPE_PROJECT = 'project'
    BUDGET_TYPE_SECTION = 'section'
    BUDGET_TYPE_YEAR = 'year'
    BUDGET_TYPE_DEPARTMENT = 'department'

    BUDGET_TYPE_CHOICES = [
        (BUDGET_TYPE_PROJECT, _('项目预算')),
        (BUDGET_TYPE_SECTION, _('标段预算')),
        (BUDGET_TYPE_YEAR, _('年度预算')),
        (BUDGET_TYPE_DEPARTMENT, _('部门预算')),
    ]

    budget_code = models.CharField(_('预算编号'), max_length=50, unique=True)
    budget_name = models.CharField(_('预算名称'), max_length=200)
    budget_type = models.CharField(_('预算类型'), max_length=30, choices=BUDGET_TYPE_CHOICES)
    project = models.ForeignKey(
        'projects.Project',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='budget_controls',
        verbose_name=_('关联项目')
    )
    section = models.ForeignKey(
        'projects.Section',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='budget_controls',
        verbose_name=_('关联标段')
    )
    department = models.ForeignKey(
        'core.Department',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='budget_controls',
        verbose_name=_('关联部门')
    )
    year = models.IntegerField(_('年度'), null=True, blank=True)
    total_budget = models.DecimalField(_('总预算金额'), max_digits=18, decimal_places=2)
    used_budget = models.DecimalField(_('已使用金额'), max_digits=18, decimal_places=2, default=0)
    available_budget = models.DecimalField(_('可用预算金额'), max_digits=18, decimal_places=2)
    is_active = models.BooleanField(_('是否启用'), default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_budgets',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('预算控制')
        verbose_name_plural = _('预算控制')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.budget_code} - {self.budget_name}"

    def save(self, *args, **kwargs):
        if not self.budget_code:
            self.budget_code = self._generate_budget_code()
        self.available_budget = self.total_budget - self.used_budget
        super().save(*args, **kwargs)

    def _generate_budget_code(self):
        from datetime import datetime
        today = datetime.now()
        prefix = f"BDG{today.strftime('%Y%m')}"
        latest = BudgetControl.objects.filter(
            budget_code__startswith=prefix
        ).order_by('-budget_code').first()
        if latest:
            seq = int(latest.budget_code[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"

    def can_allocate(self, amount):
        if self.available_budget < amount:
            return False, _('预算不足')
        if not self.is_active:
            return False, _('预算已禁用')
        return True, ''

    def allocate(self, amount):
        can_allocate, message = self.can_allocate(amount)
        if not can_allocate:
            raise ValueError(message)
        self.used_budget += amount
        self.save(update_fields=['used_budget', 'available_budget', 'updated_at'])
        return True


class BudgetUsageRecord(models.Model):
    budget_control = models.ForeignKey(
        BudgetControl,
        on_delete=models.PROTECT,
        related_name='usage_records',
        verbose_name=_('预算控制')
    )
    usage_no = models.CharField(_('使用编号'), max_length=50, unique=True)
    usage_type = models.CharField(_('使用类型'), max_length=100)
    amount = models.DecimalField(_('使用金额'), max_digits=18, decimal_places=2)
    before_budget = models.DecimalField(_('使用前可用预算'), max_digits=18, decimal_places=2)
    after_budget = models.DecimalField(_('使用后可用预算'), max_digits=18, decimal_places=2)
    related_section = models.ForeignKey(
        'projects.Section',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='budget_usage_records',
        verbose_name=_('关联标段')
    )
    related_contract = models.ForeignKey(
        'bidding.Contract',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='budget_usage_records',
        verbose_name=_('关联合同')
    )
    remark = models.TextField(_('备注'), blank=True, null=True)
    operated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='budget_usage_operated',
        verbose_name=_('操作人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('预算使用记录')
        verbose_name_plural = _('预算使用记录')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.usage_no} - {self.budget_control.budget_name}"

    def save(self, *args, **kwargs):
        if not self.usage_no:
            self.usage_no = self._generate_usage_no()
        super().save(*args, **kwargs)

    def _generate_usage_no(self):
        from datetime import datetime
        today = datetime.now()
        prefix = f"BUR{today.strftime('%Y%m%d%H%M%S')}"
        return f"{prefix}{0:04d}"
