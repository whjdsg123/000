import logging
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.csrf import csrf_protect
from django.contrib.auth.decorators import login_required
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import PermissionDenied, ValidationError
from decimal import Decimal

from .models import BidderAccount, DepositFreeze, DepositRefund
from .services import DepositService, BudgetService

logger = logging.getLogger(__name__)


@login_required
@require_GET
def get_account_balance(request):
    user = request.user
    balance_info = DepositService.get_account_balance(user)
    
    return JsonResponse({
        'success': True,
        'data': {
            'total_balance': str(balance_info['total_balance']),
            'frozen_balance': str(balance_info['frozen_balance']),
            'available_balance': str(balance_info['available_balance']),
            'is_new_account': balance_info['is_new_account'],
        }
    })


@login_required
@require_GET
def get_frozen_records(request):
    user = request.user
    include_all = request.GET.get('include_all', 'false').lower() == 'true'
    
    records = DepositService.get_frozen_records(user, include_all=include_all)
    
    data = []
    for record in records:
        data.append({
            'id': record.id,
            'section_id': record.section.id,
            'section_code': record.section.section_code,
            'section_name': record.section.section_name,
            'freeze_amount': str(record.freeze_amount),
            'unfrozen_amount': str(record.unfrozen_amount),
            'remaining_frozen': str(record.remaining_frozen),
            'status': record.status,
            'status_display': record.get_status_display(),
            'frozen_at': record.frozen_at.isoformat() if record.frozen_at else None,
            'unfrozen_at': record.unfrozen_at.isoformat() if record.unfrozen_at else None,
        })
    
    return JsonResponse({
        'success': True,
        'data': data,
        'count': len(data),
    })


@login_required
@require_POST
@csrf_protect
def create_refund_request(request):
    try:
        freeze_id = request.POST.get('freeze_id')
        amount = request.POST.get('amount')
        
        if not freeze_id or not amount:
            return JsonResponse({
                'success': False,
                'message': _('缺少必要参数')
            }, status=400)
        
        try:
            freeze = DepositFreeze.objects.get(
                id=freeze_id,
                bidder_account__bidder=request.user
            )
        except DepositFreeze.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('冻结记录不存在')
            }, status=404)
        
        try:
            amount_decimal = Decimal(amount)
        except (ValueError, TypeError):
            return JsonResponse({
                'success': False,
                'message': _('金额格式不正确')
            }, status=400)
        
        can_refund, message = DepositService.can_request_refund(freeze, amount_decimal)
        if not can_refund:
            return JsonResponse({
                'success': False,
                'message': message
            }, status=400)
        
        refund_details = {
            'refund_bank': request.POST.get('refund_bank'),
            'refund_account': request.POST.get('refund_account'),
            'refund_account_name': request.POST.get('refund_account_name'),
            'remark': request.POST.get('remark'),
        }
        
        refund = DepositService.create_refund_request(
            deposit_freeze=freeze,
            request_amount=amount_decimal,
            applicant=request.user,
            refund_details=refund_details
        )
        
        return JsonResponse({
            'success': True,
            'message': _('退款申请已创建'),
            'data': {
                'refund_id': refund.id,
                'refund_no': refund.refund_no,
                'request_amount': str(refund.request_amount),
                'status': refund.status,
            }
        })
        
    except Exception as e:
        logger.error(f'[DepositViews] 创建退款申请失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_GET
def get_refund_history(request):
    user = request.user
    status = request.GET.get('status')
    
    refunds = DepositRefund.objects.filter(
        bidder_account__bidder=user
    ).select_related('section', 'deposit_freeze')
    
    if status:
        refunds = refunds.filter(status=status)
    
    data = []
    for refund in refunds:
        data.append({
            'id': refund.id,
            'refund_no': refund.refund_no,
            'section_id': refund.section.id,
            'section_code': refund.section.section_code,
            'section_name': refund.section.section_name,
            'request_amount': str(refund.request_amount),
            'actual_amount': str(refund.actual_amount) if refund.actual_amount else None,
            'status': refund.status,
            'status_display': refund.get_status_display(),
            'created_at': refund.created_at.isoformat(),
            'approved_at': refund.approved_at.isoformat() if refund.approved_at else None,
            'completed_at': refund.completed_at.isoformat() if refund.completed_at else None,
        })
    
    return JsonResponse({
        'success': True,
        'data': data,
        'count': len(data),
    })


@login_required
@require_GET
def check_bid_eligibility(request, section_id):
    from apps.projects.models import Section
    from apps.bidding.models import BidSubmission
    
    try:
        section = Section.objects.get(id=section_id)
    except Section.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': _('标段不存在')
        }, status=404)
    
    try:
        bid = BidSubmission.objects.get(
            section=section,
            bidder=request.user
        )
    except BidSubmission.DoesNotExist:
        bid = BidSubmission(
            section=section,
            bidder=request.user,
            bidder_company=request.user.company_name or request.user.username
        )
    
    eligible, message = DepositService.check_bid_eligibility(bid)
    
    return JsonResponse({
        'success': True,
        'data': {
            'eligible': eligible,
            'message': message,
            'section_deposit': str(section.deposit_amount),
            'available_balance': str(DepositService.get_account_balance(request.user)['available_balance']),
        }
    })


@login_required
@require_GET
def get_project_budget_status(request, project_id):
    from apps.projects.models import Project
    
    try:
        project = Project.objects.get(id=project_id)
    except Project.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': _('项目不存在')
        }, status=404)
    
    status = BudgetService.get_project_budget_status(project)
    
    if not status:
        return JsonResponse({
            'success': True,
            'data': None,
            'message': _('该项目暂无预算配置')
        })
    
    return JsonResponse({
        'success': True,
        'data': {
            'project_budget': {
                'total': str(status['project_budget']['total']),
                'used': str(status['project_budget']['used']),
                'available': str(status['project_budget']['available']),
            },
            'section_budgets': [{
                'section_id': sb['section'].id if sb['section'] else None,
                'section_code': sb['section_code'],
                'section_name': sb['section_name'],
                'total_budget': str(sb['total_budget']),
                'used_budget': str(sb['used_budget']),
                'available_budget': str(sb['available_budget']),
            } for sb in status['section_budgets']] if status['section_budgets'] else []
        }
    })
