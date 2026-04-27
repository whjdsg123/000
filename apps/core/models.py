from django.db import models
from django.contrib.auth.models import AbstractUser, Group, Permission
from django.utils.translation import gettext_lazy as _


class Department(models.Model):
    name = models.CharField(_('部门名称'), max_length=100)
    code = models.CharField(_('部门编码'), max_length=50, unique=True)
    parent = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='children',
        verbose_name=_('上级部门')
    )
    description = models.TextField(_('部门描述'), blank=True, null=True)
    is_active = models.BooleanField(_('是否启用'), default=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('部门')
        verbose_name_plural = _('部门')
        ordering = ['code']

    def __str__(self):
        return self.name


class User(AbstractUser):
    ROLE_ADMIN = 'admin'
    ROLE_PROJECT_MANAGER = 'project_manager'
    ROLE_BIDDING_STAFF = 'bidding_staff'
    ROLE_TENDERER = 'tenderer'
    ROLE_BIDDER = 'bidder'
    ROLE_EVALUATOR = 'evaluator'
    ROLE_FINANCE = 'finance'
    ROLE_MONITOR = 'monitor'

    ROLE_CHOICES = [
        (ROLE_ADMIN, _('系统管理员')),
        (ROLE_PROJECT_MANAGER, _('项目经理')),
        (ROLE_BIDDING_STAFF, _('招标专员')),
        (ROLE_TENDERER, _('招标人')),
        (ROLE_BIDDER, _('投标人')),
        (ROLE_EVALUATOR, _('评标专家')),
        (ROLE_FINANCE, _('财务人员')),
        (ROLE_MONITOR, _('监督人员')),
    ]

    phone = models.CharField(_('手机号码'), max_length=20, blank=True, null=True)
    role = models.CharField(_('角色'), max_length=30, choices=ROLE_CHOICES, default=ROLE_BIDDER)
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='members',
        verbose_name=_('所属部门')
    )
    id_number = models.CharField(_('身份证号'), max_length=50, blank=True, null=True)
    company_name = models.CharField(_('单位名称'), max_length=200, blank=True, null=True)
    company_code = models.CharField(_('单位编码'), max_length=50, blank=True, null=True)
    is_evaluator = models.BooleanField(_('是否评标专家'), default=False)
    evaluator_code = models.CharField(_('专家编码'), max_length=50, blank=True, null=True)
    groups = models.ManyToManyField(
        Group,
        verbose_name=_('groups'),
        blank=True,
        help_text=_(
            'The groups this user belongs to. A user will get all permissions '
            'granted to each of their groups.'
        ),
        related_name="core_user_set",
        related_query_name="user",
    )
    user_permissions = models.ManyToManyField(
        Permission,
        verbose_name=_('user permissions'),
        blank=True,
        help_text=_('Specific permissions for this user.'),
        related_name="core_user_set",
        related_query_name="user",
    )

    class Meta:
        verbose_name = _('用户')
        verbose_name_plural = _('用户')

    def __str__(self):
        return f"{self.username} - {self.get_role_display()}"


class RolePermission(models.Model):
    role = models.CharField(_('角色'), max_length=30, choices=User.ROLE_CHOICES, unique=True)
    permissions = models.ManyToManyField(
        Permission,
        related_name='role_permissions',
        verbose_name=_('权限列表')
    )
    description = models.TextField(_('角色描述'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)

    class Meta:
        verbose_name = _('角色权限配置')
        verbose_name_plural = _('角色权限配置')

    def __str__(self):
        return self.get_role_display()
