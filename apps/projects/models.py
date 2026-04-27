from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from datetime import datetime


class Project(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_APPROVING = 'approving'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_APPROVING, _('审批中')),
        (STATUS_APPROVED, _('已立项')),
        (STATUS_REJECTED, _('已驳回')),
        (STATUS_CANCELLED, _('已取消')),
    ]

    project_code = models.CharField(_('项目编号'), max_length=50, unique=True)
    project_name = models.CharField(_('项目名称'), max_length=200)
    project_type = models.CharField(_('项目类型'), max_length=100)
    tenderer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='tenderer_projects',
        verbose_name=_('招标人')
    )
    tenderer_company = models.CharField(_('招标单位'), max_length=200)
    project_manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='managed_projects',
        verbose_name=_('项目经理')
    )
    total_budget = models.DecimalField(_('项目总预算'), max_digits=18, decimal_places=2)
    description = models.TextField(_('项目描述'), blank=True, null=True)
    location = models.CharField(_('项目地点'), max_length=200, blank=True, null=True)
    start_date = models.DateField(_('计划开始日期'), null=True, blank=True)
    end_date = models.DateField(_('计划结束日期'), null=True, blank=True)
    status = models.CharField(_('项目状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_projects',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    approved_at = models.DateTimeField(_('批准时间'), null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_projects',
        verbose_name=_('批准人')
    )

    class Meta:
        verbose_name = _('项目')
        verbose_name_plural = _('项目')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.project_code} - {self.project_name}"

    def save(self, *args, **kwargs):
        if not self.project_code:
            self.project_code = self._generate_project_code()
        super().save(*args, **kwargs)

    def _generate_project_code(self):
        today = datetime.now()
        prefix = f"PRJ{today.strftime('%Y%m')}"
        latest = Project.objects.filter(project_code__startswith=prefix).order_by('-project_code').first()
        if latest:
            seq = int(latest.project_code[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"


class ProjectApproval(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'

    STATUS_CHOICES = [
        (STATUS_PENDING, _('待审批')),
        (STATUS_APPROVED, _('已通过')),
        (STATUS_REJECTED, _('已驳回')),
    ]

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='approvals',
        verbose_name=_('项目')
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='project_approvals',
        verbose_name=_('审批人')
    )
    approval_level = models.IntegerField(_('审批级别'), default=1)
    status = models.CharField(_('审批状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_PENDING)
    comment = models.TextField(_('审批意见'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    processed_at = models.DateTimeField(_('处理时间'), null=True, blank=True)

    class Meta:
        verbose_name = _('项目审批')
        verbose_name_plural = _('项目审批')
        ordering = ['project', 'approval_level']

    def __str__(self):
        return f"{self.project.project_name} - 审批级别{self.approval_level}"


class Section(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_TENDERING = 'tendering'
    STATUS_OPENING = 'opening'
    STATUS_EVALUATING = 'evaluating'
    STATUS_AWARDING = 'awarding'
    STATUS_AWARDED = 'awarded'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_DRAFT, _('草稿')),
        (STATUS_TENDERING, _('招标中')),
        (STATUS_OPENING, _('开标中')),
        (STATUS_EVALUATING, _('评标中')),
        (STATUS_AWARDING, _('定标中')),
        (STATUS_AWARDED, _('已定标')),
        (STATUS_CANCELLED, _('已取消')),
    ]

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='sections',
        verbose_name=_('所属项目')
    )
    section_code = models.CharField(_('标段编号'), max_length=50, unique=True)
    section_name = models.CharField(_('标段名称'), max_length=200)
    section_description = models.TextField(_('标段描述'), blank=True, null=True)
    budget = models.DecimalField(_('标段预算'), max_digits=18, decimal_places=2)
    deposit_amount = models.DecimalField(_('投标保证金金额'), max_digits=18, decimal_places=2, default=0)
    status = models.CharField(_('标段状态'), max_length=30, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    tendering_start_date = models.DateTimeField(_('招标开始时间'), null=True, blank=True)
    tendering_end_date = models.DateTimeField(_('截标时间'), null=True, blank=True)
    opening_date = models.DateTimeField(_('开标时间'), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_sections',
        verbose_name=_('创建人')
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('标段')
        verbose_name_plural = _('标段')
        ordering = ['project', 'section_code']

    def __str__(self):
        return f"{self.section_code} - {self.section_name}"

    def save(self, *args, **kwargs):
        if not self.section_code:
            self.section_code = self._generate_section_code()
        super().save(*args, **kwargs)

    def _generate_section_code(self):
        today = datetime.now()
        prefix = f"SEC{today.strftime('%Y%m')}"
        latest = Section.objects.filter(section_code__startswith=prefix).order_by('-section_code').first()
        if latest:
            seq = int(latest.section_code[-4:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:04d}"


class SectionFile(models.Model):
    FILE_TYPE_TENDER_DOC = 'tender_doc'
    FILE_TYPE_CLARIFICATION = 'clarification'
    FILE_TYPE_SUPPLEMENT = 'supplement'
    FILE_TYPE_OTHER = 'other'

    FILE_TYPE_CHOICES = [
        (FILE_TYPE_TENDER_DOC, _('招标文件')),
        (FILE_TYPE_CLARIFICATION, _('澄清文件')),
        (FILE_TYPE_SUPPLEMENT, _('补充文件')),
        (FILE_TYPE_OTHER, _('其他文件')),
    ]

    section = models.ForeignKey(
        Section,
        on_delete=models.CASCADE,
        related_name='files',
        verbose_name=_('所属标段')
    )
    file_name = models.CharField(_('文件名称'), max_length=200)
    file_type = models.CharField(_('文件类型'), max_length=30, choices=FILE_TYPE_CHOICES)
    file_path = models.FileField(_('文件路径'), upload_to='section_files/')
    file_size = models.BigIntegerField(_('文件大小'), default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='uploaded_section_files',
        verbose_name=_('上传人')
    )
    is_public = models.BooleanField(_('是否公开'), default=True)
    created_at = models.DateTimeField(_('上传时间'), auto_now_add=True)

    class Meta:
        verbose_name = _('标段文件')
        verbose_name_plural = _('标段文件')
        ordering = ['-created_at']

    def __str__(self):
        return self.file_name
