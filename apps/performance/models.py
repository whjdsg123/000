from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from datetime import datetime


class PerformanceCategory(models.Model):
    name = models.CharField(_('类别名称'), max_length=100)
    code = models.CharField(_('类别编码'), max_length=50, unique=True)
    description = models.TextField(_('类别描述'), blank=True, null=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='children',
        verbose_name=_('上级类别')
    )
    sort_order = models.IntegerField(_('排序'), default=0)
    is_active = models.BooleanField(_('是否启用'), default=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('业绩类别')
        verbose_name_plural = _('业绩类别')
        ordering = ['sort_order', 'code']

    def __str__(self):
        return self.name


class ApprovedPerformance(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_PENDING, _('待审核')),
        (STATUS_APPROVED, _('已入库')),
        (STATUS_REJECTED, _('已驳回')),
    ]

    project_name = models.CharField(_('项目名称'), max_length=200)
    project_code = models.CharField(_('项目编号'), max_length=50, blank=True, null=True)
    category = models.ForeignKey(
        PerformanceCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='performances',
        verbose_name=_('业绩类别')
    )
    company_name = models.CharField(_('承建单位'), max_length=200)
    employer = models.CharField(_('建设单位'), max_length=200)
    project_location = models.CharField(_('项目地点'), max_length=200, blank=True, null=True)
    project_scale = models.TextField(_('项目规模'), blank=True, null=True)
    contract_amount = models.DecimalField(_('合同金额'), max_digits=18, decimal_places=2, null=True, blank=True)
    contract_date = models.DateField(_('合同签订日期'), null=True, blank=True)
    start_date = models.DateField(_('开工日期'), null=True, blank=True)
    completion_date = models.DateField(_('竣工日期'), null=True, blank=True)
    project_duration = models.IntegerField(_('工期（天）'), blank=True, null=True)
    project_manager = models.CharField(_('项目经理'), max_length=100, blank=True, null=True)
    project_description = models.TextField(_('项目描述'), blank=True, null=True)
    is_similar = models.BooleanField(_('是否类似项目'), default=True)
    similarity_score = models.DecimalField(_('相似度评分'), max_digits=5, decimal_places=2, null=True, blank=True)
    status = models.CharField(_('状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='submitted_performances',
        verbose_name=_('提交人')
    )
    submitted_at = models.DateTimeField(_('提交时间'), null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_performances',
        verbose_name=_('审核人')
    )
    reviewed_at = models.DateTimeField(_('审核时间'), null=True, blank=True)
    review_comment = models.TextField(_('审核意见'), blank=True, null=True)
    duplicate_check_result = models.TextField(_('查重结果'), blank=True, null=True)
    is_duplicate = models.BooleanField(_('是否重复'), default=False)
    duplicate_with = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='duplicates',
        verbose_name=_('重复业绩')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('已入库业绩')
        verbose_name_plural = _('已入库业绩')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['project_name']),
            models.Index(fields=['company_name']),
            models.Index(fields=['employer']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.project_name} - {self.company_name}"

    def save(self, *args, **kwargs):
        if self.start_date and self.completion_date:
            self.project_duration = (self.completion_date - self.start_date).days
        super().save(*args, **kwargs)


class PerformanceClaim(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_SUBMITTED = 'submitted'
    STATUS_CHECKING = 'checking'
    STATUS_DUPLICATE = 'duplicate'
    STATUS_APPROVING = 'approving'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_SUBMITTED, _('已提交')),
        (STATUS_CHECKING, _('查重中')),
        (STATUS_DUPLICATE, _('疑似重复')),
        (STATUS_APPROVING, _('审核中')),
        (STATUS_APPROVED, _('已审核通过')),
        (STATUS_REJECTED, _('已驳回')),
    ]

    claim_no = models.CharField(_('认领编号'), max_length=50, unique=True)
    project_name = models.CharField(_('项目名称'), max_length=200)
    project_code = models.CharField(_('项目编号'), max_length=50, blank=True, null=True)
    category = models.ForeignKey(
        PerformanceCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='claims',
        verbose_name=_('业绩类别')
    )
    company_name = models.CharField(_('承建单位'), max_length=200)
    employer = models.CharField(_('建设单位'), max_length=200)
    project_location = models.CharField(_('项目地点'), max_length=200, blank=True, null=True)
    project_scale = models.TextField(_('项目规模'), blank=True, null=True)
    contract_amount = models.DecimalField(_('合同金额'), max_digits=18, decimal_places=2, null=True, blank=True)
    contract_date = models.DateField(_('合同签订日期'), null=True, blank=True)
    start_date = models.DateField(_('开工日期'), null=True, blank=True)
    completion_date = models.DateField(_('竣工日期'), null=True, blank=True)
    project_duration = models.IntegerField(_('工期（天）'), blank=True, null=True)
    project_manager = models.CharField(_('项目经理'), max_length=100, blank=True, null=True)
    project_description = models.TextField(_('项目描述'), blank=True, null=True)
    contract_file = models.FileField(_('合同扫描件'), upload_to='performance_contracts/', blank=True, null=True)
    acceptance_file = models.FileField(_('验收证明'), upload_to='performance_acceptance/', blank=True, null=True)
    other_files = models.TextField(_('其他证明材料'), blank=True, null=True)
    claimant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='performance_claims',
        verbose_name=_('认领人')
    )
    status = models.CharField(_('状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    duplicate_check_result = models.TextField(_('查重结果'), blank=True, null=True)
    is_duplicate = models.BooleanField(_('是否重复'), default=False)
    duplicate_performances = models.ManyToManyField(
        ApprovedPerformance,
        related_name='duplicate_claims',
        blank=True,
        verbose_name=_('疑似重复业绩')
    )
    review_level = models.IntegerField(_('审核级别'), default=1)
    current_approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pending_performance_claims',
        verbose_name=_('当前审核人')
    )
    submitted_at = models.DateTimeField(_('提交时间'), null=True, blank=True)
    approved_at = models.DateTimeField(_('审核通过时间'), null=True, blank=True)
    approved_performance = models.ForeignKey(
        ApprovedPerformance,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='source_claim',
        verbose_name=_('已入库业绩')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('业绩认领申请')
        verbose_name_plural = _('业绩认领申请')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.claim_no} - {self.project_name}"

    def save(self, *args, **kwargs):
        if not self.claim_no:
            self.claim_no = self._generate_claim_no()
        if self.start_date and self.completion_date:
            self.project_duration = (self.completion_date - self.start_date).days
        super().save(*args, **kwargs)

    def _generate_claim_no(self):
        today = datetime.now()
        prefix = f"PCL{today.strftime('%Y%m')}"
        latest = PerformanceClaim.objects.filter(
            claim_no__startswith=prefix
        ).order_by('-claim_no').first()
        if latest:
            seq = int(latest.claim_no[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"

    def check_duplicate(self):
        duplicates = []
        
        existing = ApprovedPerformance.objects.filter(
            project_name=self.project_name,
            company_name=self.company_name,
            employer=self.employer,
            status=ApprovedPerformance.STATUS_APPROVED
        )
        
        if self.contract_amount:
            existing = existing.filter(contract_amount=self.contract_amount)
        
        if self.contract_date:
            existing = existing.filter(contract_date=self.contract_date)
        
        if existing.exists():
            self.is_duplicate = True
            self.duplicate_performances.set(existing)
            
            result_text = "查重结果：发现以下疑似重复业绩：\n"
            for perf in existing:
                result_text += f"- {perf.project_name} (编号: {perf.id})\n"
            self.duplicate_check_result = result_text
        else:
            self.is_duplicate = False
            self.duplicate_check_result = "查重结果：未发现重复业绩"
        
        self.save()
        return self.is_duplicate, self.duplicate_check_result


class PerformanceReview(models.Model):
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_PENDING = 'pending'

    STATUS_CHOICES = [
        (STATUS_PENDING, _('待处理')),
        (STATUS_APPROVED, _('通过')),
        (STATUS_REJECTED, _('驳回')),
    ]

    performance_claim = models.ForeignKey(
        PerformanceClaim,
        on_delete=models.CASCADE,
        related_name='reviews',
        verbose_name=_('业绩认领申请')
    )
    review_level = models.IntegerField(_('审核级别'))
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='performance_reviews',
        verbose_name=_('审核人')
    )
    status = models.CharField(_('审核结果'), max_length=30, choices=STATUS_CHOICES, default=STATUS_PENDING)
    comment = models.TextField(_('审核意见'), blank=True, null=True)
    reviewed_at = models.DateTimeField(_('审核时间'), null=True, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('业绩审核记录')
        verbose_name_plural = _('业绩审核记录')
        ordering = ['performance_claim', 'review_level', '-created_at']

    def __str__(self):
        return f"{self.performance_claim.claim_no} - 级别{self.review_level}审核"


class PerformanceFile(models.Model):
    FILE_TYPE_CONTRACT = 'contract'
    FILE_TYPE_ACCEPTANCE = 'acceptance'
    FILE_TYPE_OTHER = 'other'

    FILE_TYPE_CHOICES = [
        (FILE_TYPE_CONTRACT, _('合同文件')),
        (FILE_TYPE_ACCEPTANCE, _('验收证明')),
        (FILE_TYPE_OTHER, _('其他材料')),
    ]

    performance = models.ForeignKey(
        ApprovedPerformance,
        on_delete=models.CASCADE,
        related_name='files',
        verbose_name=_('业绩'),
        null=True,
        blank=True
    )
    claim = models.ForeignKey(
        PerformanceClaim,
        on_delete=models.CASCADE,
        related_name='files',
        verbose_name=_('认领申请'),
        null=True,
        blank=True
    )
    file_name = models.CharField(_('文件名称'), max_length=200)
    file_type = models.CharField(_('文件类型'), max_length=30, choices=FILE_TYPE_CHOICES)
    file_path = models.FileField(_('文件路径'), upload_to='performance_files/')
    file_size = models.BigIntegerField(_('文件大小'), default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='performance_files',
        verbose_name=_('上传人')
    )
    uploaded_at = models.DateTimeField(_('上传时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('业绩证明文件')
        verbose_name_plural = _('业绩证明文件')
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.file_name


class PerformanceEvaluationLink(models.Model):
    performance = models.ForeignKey(
        ApprovedPerformance,
        on_delete=models.CASCADE,
        related_name='evaluation_links',
        verbose_name=_('业绩')
    )
    section = models.ForeignKey(
        'projects.Section',
        on_delete=models.CASCADE,
        related_name='performance_links',
        verbose_name=_('标段')
    )
    bid_submission = models.ForeignKey(
        'bidding.BidSubmission',
        on_delete=models.CASCADE,
        related_name='performance_links',
        verbose_name=_('投标文件')
    )
    is_used_in_bid = models.BooleanField(_('是否在投标中使用'), default=True)
    similarity_score = models.DecimalField(_('相似度评分'), max_digits=5, decimal_places=2, default=100)
    evaluator_comment = models.TextField(_('专家意见'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('投标业绩关联')
        verbose_name_plural = _('投标业绩关联')
        unique_together = ['performance', 'section', 'bid_submission']

    def __str__(self):
        return f"{self.performance.project_name} - {self.section.section_code}"
