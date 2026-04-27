import logging
from decimal import Decimal
from django.db import transaction, models
from django.utils.translation import gettext_lazy as _
from datetime import datetime, date
from difflib import SequenceMatcher

from .models import (
    PerformanceCategory, ApprovedPerformance, PerformanceClaim,
    PerformanceReview, PerformanceFile
)

logger = logging.getLogger(__name__)


class PerformanceDuplicateService:
    SIMILARITY_THRESHOLD_HIGH = 0.95
    SIMILARITY_THRESHOLD_MEDIUM = 0.80
    SIMILARITY_THRESHOLD_LOW = 0.60

    @staticmethod
    def calculate_text_similarity(text1, text2):
        if not text1 or not text2:
            return 0.0
        return SequenceMatcher(None, str(text1).strip(), str(text2).strip()).ratio()

    @staticmethod
    def calculate_date_similarity(date1, date2):
        if not date1 or not date2:
            return 0.5
        if date1 == date2:
            return 1.0
        try:
            d1 = date1 if isinstance(date1, date) else date.fromisoformat(str(date1))
            d2 = date2 if isinstance(date2, date) else date.fromisoformat(str(date2))
            diff_days = abs((d1 - d2).days)
            if diff_days <= 7:
                return 0.95
            elif diff_days <= 30:
                return 0.80
            elif diff_days <= 90:
                return 0.60
            else:
                return 0.30
        except (ValueError, TypeError):
            return 0.5

    @staticmethod
    def calculate_amount_similarity(amount1, amount2):
        if amount1 is None or amount2 is None:
            return 0.5
        try:
            a1 = Decimal(str(amount1))
            a2 = Decimal(str(amount2))
            if a1 == 0 or a2 == 0:
                return 0.5
            min_amount = min(a1, a2)
            max_amount = max(a1, a2)
            ratio = min_amount / max_amount
            return float(ratio)
        except (ValueError, TypeError):
            return 0.5

    @staticmethod
    def calculate_overall_similarity(claim_data, existing_performance):
        weights = {
            'project_name': 0.25,
            'company_name': 0.20,
            'employer': 0.20,
            'contract_amount': 0.15,
            'contract_date': 0.10,
            'project_location': 0.10,
        }

        scores = {}

        scores['project_name'] = PerformanceDuplicateService.calculate_text_similarity(
            claim_data.get('project_name', ''),
            existing_performance.project_name
        )

        scores['company_name'] = PerformanceDuplicateService.calculate_text_similarity(
            claim_data.get('company_name', ''),
            existing_performance.company_name
        )

        scores['employer'] = PerformanceDuplicateService.calculate_text_similarity(
            claim_data.get('employer', ''),
            existing_performance.employer
        )

        scores['contract_amount'] = PerformanceDuplicateService.calculate_amount_similarity(
            claim_data.get('contract_amount'),
            existing_performance.contract_amount
        )

        scores['contract_date'] = PerformanceDuplicateService.calculate_date_similarity(
            claim_data.get('contract_date'),
            existing_performance.contract_date
        )

        scores['project_location'] = PerformanceDuplicateService.calculate_text_similarity(
            claim_data.get('project_location', ''),
            existing_performance.project_location
        )

        total_score = sum(score * weights.get(field, 0) for field, score in scores.items())

        detail_scores = {
            'field_scores': scores,
            'weights': weights,
            'total_score': round(total_score, 4)
        }

        return total_score, detail_scores

    @staticmethod
    def find_potential_duplicates(performance_claim, exclude_self=True):
        claim_data = {
            'project_name': performance_claim.project_name,
            'company_name': performance_claim.company_name,
            'employer': performance_claim.employer,
            'contract_amount': performance_claim.contract_amount,
            'contract_date': performance_claim.contract_date,
            'project_location': performance_claim.project_location,
            'project_scale': performance_claim.project_scale,
        }

        candidates = ApprovedPerformance.objects.filter(
            status=ApprovedPerformance.STATUS_APPROVED
        )

        if exclude_self:
            if performance_claim.approved_performance:
                candidates = candidates.exclude(id=performance_claim.approved_performance.id)

        quick_filter_candidates = candidates.filter(
            project_name=performance_claim.project_name,
            company_name=performance_claim.company_name
        )

        if performance_claim.contract_amount:
            quick_filter_candidates = quick_filter_candidates.filter(
                contract_amount=performance_claim.contract_amount
            )

        all_candidates = set(quick_filter_candidates)
        if len(all_candidates) < 5:
            name_match = candidates.filter(
                project_name__icontains=performance_claim.project_name[:20] if performance_claim.project_name else ''
            )
            all_candidates.update(name_match)

        duplicates = []
        for candidate in all_candidates:
            score, details = PerformanceDuplicateService.calculate_overall_similarity(
                claim_data, candidate
            )
            if score >= PerformanceDuplicateService.SIMILARITY_THRESHOLD_LOW:
                duplicates.append({
                    'performance': candidate,
                    'score': score,
                    'details': details,
                    'match_level': PerformanceDuplicateService._get_match_level(score)
                })

        duplicates.sort(key=lambda x: x['score'], reverse=True)
        return duplicates

    @staticmethod
    def _get_match_level(score):
        if score >= PerformanceDuplicateService.SIMILARITY_THRESHOLD_HIGH:
            return 'high'
        elif score >= PerformanceDuplicateService.SIMILARITY_THRESHOLD_MEDIUM:
            return 'medium'
        else:
            return 'low'


class PerformanceClaimService:
    @staticmethod
    @transaction.atomic
    def create_claim(data, claimant):
        claim = PerformanceClaim.objects.create(
            project_name=data.get('project_name', ''),
            project_code=data.get('project_code'),
            category=data.get('category'),
            company_name=data.get('company_name', ''),
            employer=data.get('employer', ''),
            project_location=data.get('project_location'),
            project_scale=data.get('project_scale'),
            contract_amount=data.get('contract_amount'),
            contract_date=data.get('contract_date'),
            start_date=data.get('start_date'),
            completion_date=data.get('completion_date'),
            project_manager=data.get('project_manager'),
            project_description=data.get('project_description'),
            contract_file=data.get('contract_file'),
            acceptance_file=data.get('acceptance_file'),
            other_files=data.get('other_files'),
            claimant=claimant,
            status=PerformanceClaim.STATUS_DRAFT
        )

        logger.info(f'[PerformanceClaimService] 创建业绩认领草稿: 认领ID={claim.id}')
        return claim

    @staticmethod
    @transaction.atomic
    def submit_claim(performance_claim):
        if performance_claim.status != PerformanceClaim.STATUS_DRAFT:
            raise ValueError(_('只有草稿状态的业绩认领可以提交'))

        if not performance_claim.project_name:
            raise ValueError(_('项目名称不能为空'))
        if not performance_claim.company_name:
            raise ValueError(_('承建单位不能为空'))
        if not performance_claim.employer:
            raise ValueError(_('建设单位不能为空'))

        performance_claim.status = PerformanceClaim.STATUS_SUBMITTED
        performance_claim.submitted_at = datetime.now()
        performance_claim.save()

        PerformanceClaimService.trigger_duplicate_check(performance_claim)

        logger.info(f'[PerformanceClaimService] 提交业绩认领: 认领ID={performance_claim.id}')
        return performance_claim

    @staticmethod
    @transaction.atomic
    def trigger_duplicate_check(performance_claim):
        duplicates = PerformanceDuplicateService.find_potential_duplicates(performance_claim)

        result_text = _('查重结果：\n')

        if duplicates:
            result_text += _('发现 %(count)d 个疑似重复业绩：\n') % {'count': len(duplicates)}

            high_duplicates = []
            for dup in duplicates:
                perf = dup['performance']
                score = dup['score']
                match_level = dup['match_level']

                level_text = _('高') if match_level == 'high' else (_('中') if match_level == 'medium' else _('低'))
                result_text += (
                    _(' - 项目名称: %(name)s, 相似度: %(score).1f%% (%(level)s匹配)\n') %
                    {'name': perf.project_name, 'score': score * 100, 'level': level_text}
                )

                if match_level == 'high' or score >= PerformanceDuplicateService.SIMILARITY_THRESHOLD_MEDIUM:
                    high_duplicates.append(perf)

            if high_duplicates:
                performance_claim.duplicate_performances.set(high_duplicates)
                performance_claim.is_duplicate = True
                performance_claim.status = PerformanceClaim.STATUS_DUPLICATE
            else:
                performance_claim.is_duplicate = False
                performance_claim.status = PerformanceClaim.STATUS_CHECKING
        else:
            result_text += _('未发现疑似重复业绩。')
            performance_claim.is_duplicate = False
            performance_claim.status = PerformanceClaim.STATUS_CHECKING

        performance_claim.duplicate_check_result = result_text
        performance_claim.save()

        logger.info(f'[PerformanceClaimService] 查重完成: 认领ID={performance_claim.id}, 发现重复={performance_claim.is_duplicate}')
        return performance_claim

    @staticmethod
    @transaction.atomic
    def approve_duplicate_check(performance_claim, reviewer, is_confirmed_duplicate=False):
        if performance_claim.status not in [
            PerformanceClaim.STATUS_CHECKING,
            PerformanceClaim.STATUS_DUPLICATE
        ]:
            raise ValueError(_('当前状态不允许进行查重确认'))

        if is_confirmed_duplicate:
            performance_claim.status = PerformanceClaim.STATUS_REJECTED
            performance_claim.save()
            return performance_claim, _('已确认为重复业绩，驳回申请')

        performance_claim.status = PerformanceClaim.STATUS_APPROVING
        performance_claim.save()

        PerformanceReview.objects.create(
            performance_claim=performance_claim,
            review_level=1,
            reviewer=reviewer,
            status=PerformanceReview.STATUS_PENDING,
            remark=_('查重通过，进入审核流程')
        )

        logger.info(f'[PerformanceClaimService] 查重确认通过: 认领ID={performance_claim.id}')
        return performance_claim, _('查重确认通过，已进入审核流程')

    @staticmethod
    @transaction.atomic
    def review_claim(performance_claim, reviewer, is_approved, comment=None, review_level=1):
        if performance_claim.status != PerformanceClaim.STATUS_APPROVING:
            raise ValueError(_('当前状态不允许审核'))

        review = PerformanceReview.objects.create(
            performance_claim=performance_claim,
            review_level=review_level,
            reviewer=reviewer,
            status=PerformanceReview.STATUS_APPROVED if is_approved else PerformanceReview.STATUS_REJECTED,
            comment=comment,
            reviewed_at=datetime.now()
        )

        if is_approved:
            approved_performance = PerformanceClaimService._create_approved_performance(performance_claim)

            performance_claim.status = PerformanceClaim.STATUS_APPROVED
            performance_claim.approved_at = datetime.now()
            performance_claim.approved_performance = approved_performance
            performance_claim.save()

            PerformanceClaimService._copy_files_to_approved(performance_claim, approved_performance)

            logger.info(f'[PerformanceClaimService] 业绩审核通过: 认领ID={performance_claim.id}, 入库业绩ID={approved_performance.id}')
            return performance_claim, approved_performance
        else:
            performance_claim.status = PerformanceClaim.STATUS_REJECTED
            performance_claim.save()

            logger.info(f'[PerformanceClaimService] 业绩审核驳回: 认领ID={performance_claim.id}')
            return performance_claim, None

    @staticmethod
    def _create_approved_performance(performance_claim):
        return ApprovedPerformance.objects.create(
            project_name=performance_claim.project_name,
            project_code=performance_claim.project_code,
            category=performance_claim.category,
            company_name=performance_claim.company_name,
            employer=performance_claim.employer,
            project_location=performance_claim.project_location,
            project_scale=performance_claim.project_scale,
            contract_amount=performance_claim.contract_amount,
            contract_date=performance_claim.contract_date,
            start_date=performance_claim.start_date,
            completion_date=performance_claim.completion_date,
            project_duration=performance_claim.project_duration,
            project_manager=performance_claim.project_manager,
            project_description=performance_claim.project_description,
            is_similar=True,
            status=ApprovedPerformance.STATUS_APPROVED,
            submitted_by=performance_claim.claimant,
            submitted_at=performance_claim.submitted_at,
            reviewed_at=datetime.now()
        )

    @staticmethod
    def _copy_files_to_approved(performance_claim, approved_performance):
        for claim_file in performance_claim.files.all():
            PerformanceFile.objects.create(
                performance=approved_performance,
                file_name=claim_file.file_name,
                file_type=claim_file.file_type,
                file_path=claim_file.file_path,
                file_size=claim_file.file_size,
                uploaded_by=claim_file.uploaded_by
            )

    @staticmethod
    def get_claim_status(performance_claim):
        status_info = {
            'status_code': performance_claim.status,
            'status_display': performance_claim.get_status_display(),
            'is_duplicate': performance_claim.is_duplicate,
        }

        if performance_claim.is_duplicate:
            duplicates = performance_claim.duplicate_performances.all()
            status_info['duplicate_count'] = duplicates.count()
            status_info['duplicates'] = [
                {'id': d.id, 'project_name': d.project_name, 'company_name': d.company_name}
                for d in duplicates
            ]

        return status_info

    @staticmethod
    def get_user_claims(user, status=None):
        queryset = PerformanceClaim.objects.filter(claimant=user)
        if status:
            queryset = queryset.filter(status=status)
        return queryset.select_related('category', 'approved_performance').order_by('-created_at')

    @staticmethod
    def get_pending_reviews(reviewer):
        return PerformanceClaim.objects.filter(
            status=PerformanceClaim.STATUS_APPROVING
        ).select_related('claimant', 'category').order_by('submitted_at')


class PerformanceLibraryService:
    @staticmethod
    def search_performances(keyword=None, category=None, company_name=None, employer=None,
                             min_amount=None, max_amount=None, start_date_from=None, start_date_to=None):
        queryset = ApprovedPerformance.objects.filter(
            status=ApprovedPerformance.STATUS_APPROVED
        ).select_related('category')

        if keyword:
            queryset = queryset.filter(
                models.Q(project_name__icontains=keyword) |
                models.Q(company_name__icontains=keyword) |
                models.Q(employer__icontains=keyword)
            )

        if category:
            queryset = queryset.filter(category=category)

        if company_name:
            queryset = queryset.filter(company_name__icontains=company_name)

        if employer:
            queryset = queryset.filter(employer__icontains=employer)

        if min_amount is not None:
            queryset = queryset.filter(contract_amount__gte=min_amount)

        if max_amount is not None:
            queryset = queryset.filter(contract_amount__lte=max_amount)

        if start_date_from:
            queryset = queryset.filter(start_date__gte=start_date_from)

        if start_date_to:
            queryset = queryset.filter(start_date__lte=start_date_to)

        return queryset.order_by('-created_at')

    @staticmethod
    def link_performance_to_bid(performance, bid_submission, evaluator_comment=None):
        from apps.performance.models import PerformanceEvaluationLink

        link, created = PerformanceEvaluationLink.objects.get_or_create(
            performance=performance,
            section=bid_submission.section,
            bid_submission=bid_submission,
            defaults={
                'is_used_in_bid': True,
                'similarity_score': Decimal('100.00'),
                'evaluator_comment': evaluator_comment
            }
        )

        if not created:
            link.is_used_in_bid = True
            link.evaluator_comment = evaluator_comment
            link.save()

        logger.info(f'[PerformanceLibraryService] 业绩关联投标: 业绩ID={performance.id}, 投标ID={bid_submission.id}')
        return link

    @staticmethod
    def get_performance_detail(performance_id):
        try:
            performance = ApprovedPerformance.objects.select_related('category').get(id=performance_id)
        except ApprovedPerformance.DoesNotExist:
            return None

        files = list(performance.files.all())
        links = list(performance.evaluation_links.select_related('section', 'bid_submission').all())

        return {
            'performance': performance,
            'files': files,
            'bid_links': links
        }

    @staticmethod
    def update_similarity_for_bid(performance, section, similarity_score, evaluator_comment=None):
        from apps.performance.models import PerformanceEvaluationLink

        try:
            link = PerformanceEvaluationLink.objects.get(
                performance=performance,
                section=section
            )
            link.similarity_score = similarity_score
            if evaluator_comment:
                link.evaluator_comment = evaluator_comment
            link.save()
            return link
        except PerformanceEvaluationLink.DoesNotExist:
            return None
