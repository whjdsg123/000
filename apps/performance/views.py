import logging
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET
from django.views.decorators.csrf import csrf_protect
from django.contrib.auth.decorators import login_required
from django.utils.translation import gettext_lazy as _
from decimal import Decimal
from datetime import datetime

from .models import ApprovedPerformance, PerformanceClaim, PerformanceCategory
from .services import PerformanceClaimService, PerformanceLibraryService, PerformanceDuplicateService

logger = logging.getLogger(__name__)


@login_required
@require_GET
def get_claim_status(request, claim_id):
    try:
        claim = PerformanceClaim.objects.get(
            id=claim_id,
            claimant=request.user
        )
    except PerformanceClaim.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': _('业绩认领不存在')
        }, status=404)
    
    status_info = PerformanceClaimService.get_claim_status(claim)
    
    return JsonResponse({
        'success': True,
        'data': {
            'claim_id': claim.id,
            'claim_no': claim.claim_no,
            'project_name': claim.project_name,
            'company_name': claim.company_name,
            **status_info,
        }
    })


@login_required
@require_POST
@csrf_protect
def create_claim(request):
    try:
        data = {
            'project_name': request.POST.get('project_name'),
            'project_code': request.POST.get('project_code'),
            'company_name': request.POST.get('company_name'),
            'employer': request.POST.get('employer'),
            'project_location': request.POST.get('project_location'),
            'project_scale': request.POST.get('project_scale'),
            'contract_amount': Decimal(request.POST.get('contract_amount')) if request.POST.get('contract_amount') else None,
            'contract_date': datetime.strptime(request.POST.get('contract_date'), '%Y-%m-%d').date() if request.POST.get('contract_date') else None,
            'start_date': datetime.strptime(request.POST.get('start_date'), '%Y-%m-%d').date() if request.POST.get('start_date') else None,
            'completion_date': datetime.strptime(request.POST.get('completion_date'), '%Y-%m-%d').date() if request.POST.get('completion_date') else None,
            'project_manager': request.POST.get('project_manager'),
            'project_description': request.POST.get('project_description'),
        }
        
        category_id = request.POST.get('category_id')
        if category_id:
            try:
                data['category'] = PerformanceCategory.objects.get(id=category_id)
            except PerformanceCategory.DoesNotExist:
                pass
        
        claim = PerformanceClaimService.create_claim(data, request.user)
        
        return JsonResponse({
            'success': True,
            'message': _('业绩认领草稿已创建'),
            'data': {
                'claim_id': claim.id,
                'claim_no': claim.claim_no,
                'status': claim.status,
            }
        })
        
    except Exception as e:
        logger.error(f'[PerformanceViews] 创建业绩认领失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def submit_claim(request, claim_id):
    try:
        try:
            claim = PerformanceClaim.objects.get(
                id=claim_id,
                claimant=request.user
            )
        except PerformanceClaim.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('业绩认领不存在')
            }, status=404)
        
        claim = PerformanceClaimService.submit_claim(claim)
        
        return JsonResponse({
            'success': True,
            'message': _('业绩认领已提交，正在进行查重'),
            'data': {
                'claim_id': claim.id,
                'claim_no': claim.claim_no,
                'status': claim.status,
                'is_duplicate': claim.is_duplicate,
            }
        })
        
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)
    except Exception as e:
        logger.error(f'[PerformanceViews] 提交业绩认领失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_POST
@csrf_protect
def confirm_duplicate_check(request, claim_id):
    try:
        is_confirmed_duplicate = request.POST.get('is_confirmed_duplicate', 'false').lower() == 'true'
        
        try:
            claim = PerformanceClaim.objects.get(
                id=claim_id,
                claimant=request.user
            )
        except PerformanceClaim.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('业绩认领不存在')
            }, status=404)
        
        claim, message = PerformanceClaimService.approve_duplicate_check(
            performance_claim=claim,
            reviewer=request.user,
            is_confirmed_duplicate=is_confirmed_duplicate
        )
        
        return JsonResponse({
            'success': True,
            'message': message,
            'data': {
                'claim_id': claim.id,
                'status': claim.status,
            }
        })
        
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=400)
    except Exception as e:
        logger.error(f'[PerformanceViews] 确认查重失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_GET
def get_my_claims(request):
    status = request.GET.get('status')
    
    claims = PerformanceClaimService.get_user_claims(request.user, status=status)
    
    data = []
    for claim in claims:
        data.append({
            'id': claim.id,
            'claim_no': claim.claim_no,
            'project_name': claim.project_name,
            'company_name': claim.company_name,
            'employer': claim.employer,
            'contract_amount': str(claim.contract_amount) if claim.contract_amount else None,
            'status': claim.status,
            'status_display': claim.get_status_display(),
            'is_duplicate': claim.is_duplicate,
            'submitted_at': claim.submitted_at.isoformat() if claim.submitted_at else None,
            'created_at': claim.created_at.isoformat(),
        })
    
    return JsonResponse({
        'success': True,
        'data': data,
        'count': len(data),
    })


@login_required
@require_GET
def search_performances(request):
    keyword = request.GET.get('keyword')
    category_id = request.GET.get('category_id')
    company_name = request.GET.get('company_name')
    employer = request.GET.get('employer')
    min_amount = request.GET.get('min_amount')
    max_amount = request.GET.get('max_amount')
    
    try:
        performances = PerformanceLibraryService.search_performances(
            keyword=keyword,
            category=category_id,
            company_name=company_name,
            employer=employer,
            min_amount=Decimal(min_amount) if min_amount else None,
            max_amount=Decimal(max_amount) if max_amount else None,
        )
        
        data = []
        for perf in performances:
            data.append({
                'id': perf.id,
                'project_name': perf.project_name,
                'project_code': perf.project_code,
                'category_name': perf.category.name if perf.category else None,
                'company_name': perf.company_name,
                'employer': perf.employer,
                'project_location': perf.project_location,
                'contract_amount': str(perf.contract_amount) if perf.contract_amount else None,
                'contract_date': perf.contract_date.isoformat() if perf.contract_date else None,
                'start_date': perf.start_date.isoformat() if perf.start_date else None,
                'completion_date': perf.completion_date.isoformat() if perf.completion_date else None,
                'project_duration': perf.project_duration,
                'is_similar': perf.is_similar,
                'similarity_score': float(perf.similarity_score) if perf.similarity_score else None,
            })
        
        return JsonResponse({
            'success': True,
            'data': data,
            'count': len(data),
        })
        
    except Exception as e:
        logger.error(f'[PerformanceViews] 搜索业绩失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)


@login_required
@require_GET
def get_performance_detail(request, performance_id):
    detail = PerformanceLibraryService.get_performance_detail(performance_id)
    
    if not detail:
        return JsonResponse({
            'success': False,
            'message': _('业绩不存在')
        }, status=404)
    
    perf = detail['performance']
    
    return JsonResponse({
        'success': True,
        'data': {
            'id': perf.id,
            'project_name': perf.project_name,
            'project_code': perf.project_code,
            'category_name': perf.category.name if perf.category else None,
            'company_name': perf.company_name,
            'employer': perf.employer,
            'project_location': perf.project_location,
            'project_scale': perf.project_scale,
            'contract_amount': str(perf.contract_amount) if perf.contract_amount else None,
            'contract_date': perf.contract_date.isoformat() if perf.contract_date else None,
            'start_date': perf.start_date.isoformat() if perf.start_date else None,
            'completion_date': perf.completion_date.isoformat() if perf.completion_date else None,
            'project_duration': perf.project_duration,
            'project_manager': perf.project_manager,
            'project_description': perf.project_description,
            'is_similar': perf.is_similar,
            'similarity_score': float(perf.similarity_score) if perf.similarity_score else None,
            'files': [{
                'id': f.id,
                'file_name': f.file_name,
                'file_type': f.file_type,
                'file_size': f.file_size,
                'uploaded_at': f.uploaded_at.isoformat(),
            } for f in detail['files']],
            'bid_links': [{
                'id': l.id,
                'section_code': l.section.section_code if l.section else None,
                'section_name': l.section.section_name if l.section else None,
                'is_used_in_bid': l.is_used_in_bid,
                'similarity_score': float(l.similarity_score),
                'evaluator_comment': l.evaluator_comment,
            } for l in detail['bid_links']],
        }
    })


@login_required
@require_POST
@csrf_protect
def trigger_duplicate_check(request, claim_id):
    try:
        try:
            claim = PerformanceClaim.objects.get(
                id=claim_id,
                claimant=request.user
            )
        except PerformanceClaim.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': _('业绩认领不存在')
            }, status=404)
        
        claim = PerformanceClaimService.trigger_duplicate_check(claim)
        
        duplicates = []
        for dup in claim.duplicate_performances.all():
            duplicates.append({
                'id': dup.id,
                'project_name': dup.project_name,
                'company_name': dup.company_name,
                'employer': dup.employer,
                'contract_amount': str(dup.contract_amount) if dup.contract_amount else None,
            })
        
        return JsonResponse({
            'success': True,
            'data': {
                'claim_id': claim.id,
                'is_duplicate': claim.is_duplicate,
                'duplicate_count': len(duplicates),
                'duplicates': duplicates,
                'check_result': claim.duplicate_check_result,
                'status': claim.status,
            }
        })
        
    except Exception as e:
        logger.error(f'[PerformanceViews] 触发查重失败: {str(e)}', exc_info=True)
        return JsonResponse({
            'success': False,
            'message': _('系统错误，请稍后重试')
        }, status=500)
