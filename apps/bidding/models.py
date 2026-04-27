from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from datetime import datetime


class TenderDocument(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_PUBLISHED = 'published'
    STATUS_REVISED = 'revised'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_PUBLISHED, _('已发布')),
        (STATUS_REVISED, _('已修订')),
    ]

    section = models.ForeignKey(
        'projects.Section',
        on_delete=models.CASCADE,
        related_name='tender_documents',
        verbose_name=_('所属标段')
    )
    version = models.CharField(_('版本'), max_length=20, default='1.0')
    document_name = models.CharField(_('文件名称'), max_length=200)
    document_path = models.FileField(_('文件路径'), upload_to='tender_documents/')
    document_size = models.BigIntegerField(_('文件大小'), default=0)
    status = models.CharField(_('状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    publish_date = models.DateTimeField(_('发布时间'), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_tender_docs',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('招标文件')
        verbose_name_plural = _('招标文件')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.section.section_code} - {self.document_name} v{self.version}"


class ClarificationNotice(models.Model):
    section = models.ForeignKey(
        'projects.Section',
        on_delete=models.CASCADE,
        related_name='clarifications',
        verbose_name=_('所属标段')
    )
    title = models.CharField(_('标题'), max_length=200)
    content = models.TextField(_('内容'))
    document_path = models.FileField(_('附件'), upload_to='clarifications/', null=True, blank=True)
    publish_date = models.DateTimeField(_('发布时间'), null=True, blank=True)
    is_published = models.BooleanField(_('是否发布'), default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_clarifications',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('澄清公告')
        verbose_name_plural = _('澄清公告')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.section.section_code} - {self.title}"


class BidSubmission(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_SUBMITTED = 'submitted'
    STATUS_WITHDRAWN = 'withdrawn'
    STATUS_DISQUALIFIED = 'disqualified'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_SUBMITTED, _('已提交')),
        (STATUS_WITHDRAWN, _('已撤回')),
        (STATUS_DISQUALIFIED, _('已取消资格')),
    ]

    section = models.ForeignKey(
        'projects.Section',
        on_delete=models.CASCADE,
        related_name='bids',
        verbose_name=_('所属标段')
    )
    bidder = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='bids_submitted',
        verbose_name=_('投标人')
    )
    bidder_company = models.CharField(_('投标单位'), max_length=200)
    bid_code = models.CharField(_('投标编号'), max_length=50, unique=True)
    bid_amount = models.DecimalField(_('投标金额'), max_digits=18, decimal_places=2, null=True, blank=True)
    status = models.CharField(_('投标状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    submitted_at = models.DateTimeField(_('提交时间'), null=True, blank=True)
    withdrawn_at = models.DateTimeField(_('撤回时间'), null=True, blank=True)
    disqualification_reason = models.TextField(_('取消资格原因'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('投标文件')
        verbose_name_plural = _('投标文件')
        unique_together = ['section', 'bidder']
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.bid_code} - {self.bidder_company}"

    def save(self, *args, **kwargs):
        if not self.bid_code:
            self.bid_code = self._generate_bid_code()
        if not self.bidder_company and self.bidder:
            self.bidder_company = self.bidder.company_name or ''
        super().save(*args, **kwargs)

    def _generate_bid_code(self):
        today = datetime.now()
        prefix = f"BID{today.strftime('%Y%m')}"
        latest = BidSubmission.objects.filter(bid_code__startswith=prefix).order_by('-bid_code').first()
        if latest:
            seq = int(latest.bid_code[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"


class BidDocument(models.Model):
    DOC_TYPE_TECHNICAL = 'technical'
    DOC_TYPE_COMMERCIAL = 'commercial'
    DOC_TYPE_PRICE = 'price'
    DOC_TYPE_OTHER = 'other'

    DOC_TYPE_CHOICES = [
        (DOC_TYPE_TECHNICAL, _('技术标')),
        (DOC_TYPE_COMMERCIAL, _('商务标')),
        (DOC_TYPE_PRICE, _('价格标')),
        (DOC_TYPE_OTHER, _('其他文件')),
    ]

    bid_submission = models.ForeignKey(
        BidSubmission,
        on_delete=models.CASCADE,
        related_name='documents',
        verbose_name=_('所属投标')
    )
    document_name = models.CharField(_('文件名称'), max_length=200)
    document_type = models.CharField(_('文件类型'), max_length=30, choices=DOC_TYPE_CHOICES)
    document_path = models.FileField(_('文件路径'), upload_to='bid_documents/')
    file_size = models.BigIntegerField(_('文件大小'), default=0)
    is_sealed = models.BooleanField(_('是否密封'), default=True)
    sealed_at = models.DateTimeField(_('密封时间'), null=True, blank=True)
    uploaded_at = models.DateTimeField(_('上传时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('投标文件附件')
        verbose_name_plural = _('投标文件附件')
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.document_name


class BidOpening(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_COMPLETED = 'completed'

    STATUS_CHOICES = [
        (STATUS_PENDING, _('待开始')),
        (STATUS_IN_PROGRESS, _('进行中')),
        (STATUS_COMPLETED, _('已完成')),
    ]

    section = models.OneToOneField(
        'projects.Section',
        on_delete=models.CASCADE,
        related_name='bid_opening',
        verbose_name=_('所属标段')
    )
    status = models.CharField(_('开标状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_PENDING)
    opening_location = models.CharField(_('开标地点'), max_length=200, blank=True, null=True)
    started_at = models.DateTimeField(_('开始时间'), null=True, blank=True)
    completed_at = models.DateTimeField(_('完成时间'), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_openings',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('开标记录')
        verbose_name_plural = _('开标记录')

    def __str__(self):
        return f"{self.section.section_code} - 开标记录"


class BidOpeningRecord(models.Model):
    bid_opening = models.ForeignKey(
        BidOpening,
        on_delete=models.CASCADE,
        related_name='records',
        verbose_name=_('所属开标')
    )
    bid_submission = models.ForeignKey(
        BidSubmission,
        on_delete=models.CASCADE,
        related_name='opening_records',
        verbose_name=_('投标文件')
    )
    opening_order = models.IntegerField(_('开标顺序'))
    bid_amount = models.DecimalField(_('投标金额'), max_digits=18, decimal_places=2)
    bid_duration = models.IntegerField(_('工期'), blank=True, null=True, help_text=_('单位：天'))
    is_valid = models.BooleanField(_('是否有效'), default=True)
    invalid_reason = models.TextField(_('无效原因'), blank=True, null=True)
    opened_at = models.DateTimeField(_('开标时间'), auto_now_add=True)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='opened_records',
        verbose_name=_('开标人')
    )

    class Meta:
        verbose_name = _('开标明细')
        verbose_name_plural = _('开标明细')
        ordering = ['opening_order']

    def __str__(self):
        return f"{self.bid_submission.bid_code} - 开标记录"


class BidEvaluation(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_COMPLETED = 'completed'

    STATUS_CHOICES = [
        (STATUS_PENDING, _('待开始')),
        (STATUS_IN_PROGRESS, _('进行中')),
        (STATUS_COMPLETED, _('已完成')),
    ]

    section = models.OneToOneField(
        'projects.Section',
        on_delete=models.CASCADE,
        related_name='bid_evaluation',
        verbose_name=_('所属标段')
    )
    status = models.CharField(_('评标状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_PENDING)
    started_at = models.DateTimeField(_('开始时间'), null=True, blank=True)
    completed_at = models.DateTimeField(_('完成时间'), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_evaluations',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('评标记录')
        verbose_name_plural = _('评标记录')

    def __str__(self):
        return f"{self.section.section_code} - 评标记录"


class EvaluatorAssignment(models.Model):
    bid_evaluation = models.ForeignKey(
        BidEvaluation,
        on_delete=models.CASCADE,
        related_name='evaluators',
        verbose_name=_('所属评标')
    )
    evaluator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='evaluator_assignments',
        verbose_name=_('评标专家')
    )
    is_leader = models.BooleanField(_('是否组长'), default=False)
    joined_at = models.DateTimeField(_('加入时间'), auto_now_add=True)
    signature = models.TextField(_('专家签名'), blank=True, null=True)

    class Meta:
        verbose_name = _('评标专家分配')
        verbose_name_plural = _('评标专家分配')
        unique_together = ['bid_evaluation', 'evaluator']

    def __str__(self):
        return f"{self.evaluator.username} - {self.bid_evaluation.section.section_code}"


class EvaluationScore(models.Model):
    bid_evaluation = models.ForeignKey(
        BidEvaluation,
        on_delete=models.CASCADE,
        related_name='scores',
        verbose_name=_('所属评标')
    )
    bid_submission = models.ForeignKey(
        BidSubmission,
        on_delete=models.CASCADE,
        related_name='evaluation_scores',
        verbose_name=_('投标文件')
    )
    evaluator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='given_scores',
        verbose_name=_('评标专家')
    )
    technical_score = models.DecimalField(_('技术得分'), max_digits=5, decimal_places=2, default=0)
    commercial_score = models.DecimalField(_('商务得分'), max_digits=5, decimal_places=2, default=0)
    price_score = models.DecimalField(_('价格得分'), max_digits=5, decimal_places=2, default=0)
    total_score = models.DecimalField(_('总分'), max_digits=5, decimal_places=2, default=0)
    comment = models.TextField(_('评审意见'), blank=True, null=True)
    scored_at = models.DateTimeField(_('评分时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('评标打分')
        verbose_name_plural = _('评标打分')
        unique_together = ['bid_evaluation', 'bid_submission', 'evaluator']

    def __str__(self):
        return f"{self.bid_submission.bid_code} - {self.evaluator.username} 打分"

    def save(self, *args, **kwargs):
        self.total_score = self.technical_score + self.commercial_score + self.price_score
        super().save(*args, **kwargs)


class EvaluationReport(models.Model):
    bid_evaluation = models.OneToOneField(
        BidEvaluation,
        on_delete=models.CASCADE,
        related_name='report',
        verbose_name=_('所属评标')
    )
    report_content = models.TextField(_('评标报告内容'))
    recommended_winner = models.ForeignKey(
        BidSubmission,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recommended_winner',
        verbose_name=_('推荐中标人')
    )
    second_recommended = models.ForeignKey(
        BidSubmission,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='second_recommended',
        verbose_name=_('第二中标候选人')
    )
    third_recommended = models.ForeignKey(
        BidSubmission,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='third_recommended',
        verbose_name=_('第三中标候选人')
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_eval_reports',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('评标报告')
        verbose_name_plural = _('评标报告')

    def __str__(self):
        return f"{self.bid_evaluation.section.section_code} - 评标报告"


class AwardNotice(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_PUBLISHED = 'published'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_PUBLISHED, _('已发布')),
        (STATUS_CANCELLED, _('已取消')),
    ]

    section = models.OneToOneField(
        'projects.Section',
        on_delete=models.CASCADE,
        related_name='award_notice',
        verbose_name=_('所属标段')
    )
    awardee = models.ForeignKey(
        BidSubmission,
        on_delete=models.PROTECT,
        related_name='awarded',
        verbose_name=_('中标人')
    )
    award_amount = models.DecimalField(_('中标金额'), max_digits=18, decimal_places=2)
    award_duration = models.IntegerField(_('中标工期'), blank=True, null=True, help_text=_('单位：天'))
    status = models.CharField(_('状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    publish_date = models.DateTimeField(_('发布时间'), null=True, blank=True)
    end_publish_date = models.DateTimeField(_('公示结束时间'), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_awards',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('中标通知书')
        verbose_name_plural = _('中标通知书')

    def __str__(self):
        return f"{self.section.section_code} - 中标通知书"


class Contract(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_NEGOTIATING = 'negotiating'
    STATUS_SIGNED = 'signed'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_NEGOTIATING, _('谈判中')),
        (STATUS_SIGNED, _('已签订')),
        (STATUS_CANCELLED, _('已取消')),
    ]

    section = models.OneToOneField(
        'projects.Section',
        on_delete=models.CASCADE,
        related_name='contract',
        verbose_name=_('所属标段')
    )
    contract_code = models.CharField(_('合同编号'), max_length=50, unique=True)
    contract_name = models.CharField(_('合同名称'), max_length=200)
    contract_amount = models.DecimalField(_('合同金额'), max_digits=18, decimal_places=2)
    contract_duration = models.IntegerField(_('合同工期'), help_text=_('单位：天'))
    start_date = models.DateField(_('合同开始日期'), null=True, blank=True)
    end_date = models.DateField(_('合同结束日期'), null=True, blank=True)
    contract_file = models.FileField(_('合同文件'), upload_to='contracts/', null=True, blank=True)
    status = models.CharField(_('合同状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    signed_date = models.DateField(_('签订日期'), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_contracts',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('合同')
        verbose_name_plural = _('合同')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.contract_code} - {self.contract_name}"

    def save(self, *args, **kwargs):
        if not self.contract_code:
            self.contract_code = self._generate_contract_code()
        super().save(*args, **kwargs)

    def _generate_contract_code(self):
        today = datetime.now()
        prefix = f"CTR{today.strftime('%Y%m')}"
        latest = Contract.objects.filter(contract_code__startswith=prefix).order_by('-contract_code').first()
        if latest:
            seq = int(latest.contract_code[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"
