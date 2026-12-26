import logging

from django.conf import settings
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsViewerOrAbove, ViewerReadEditorWrite
from apps.inquiries.models import Inquiry
from apps.inquiries.serializers import AdminInquirySerializer, PublicInquiryCreateSerializer

logger = logging.getLogger(__name__)


class InquirySubmitThrottle(AnonRateThrottle):
    scope = 'inquiries'


class InquiryListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == 'POST':
            return [AllowAny()]
        return [IsViewerOrAbove()]

    def get_throttles(self):
        if self.request.method == 'POST':
            return [InquirySubmitThrottle()]
        return []

    def get(self, request):
        qs = Inquiry.objects.all()
        status_filter = request.query_params.get('status')
        if status_filter and status_filter != 'all':
            qs = qs.filter(status=status_filter)
        return Response(AdminInquirySerializer(qs, many=True).data)

    def post(self, request):
        serializer = PublicInquiryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inquiry = serializer.save()

        try:
            recipient = getattr(settings, 'SHOWROOM_INQUIRY_EMAIL', 'showroom@pursetime.example.com')
            subject = f'[Purse TIME] New Inquiry {inquiry.reference_id}'
            if inquiry.piece_name:
                subject += f' — {inquiry.piece_name}'
            body = (
                f'Reference: {inquiry.reference_id}\n'
                f'From: {inquiry.name} <{inquiry.email}>\n'
                f'Piece: {inquiry.piece_name or "General showroom inquiry"}\n\n'
                f'{inquiry.message}\n'
            )
            send_mail(subject, body, None, [recipient], fail_silently=True)
        except Exception:
            logger.warning('Failed to send inquiry notification email for %s', inquiry.reference_id)

        return Response(
            {
                'status': 'sent',
                'reference_id': inquiry.reference_id,
                'received_at': inquiry.received_at.isoformat(),
            },
            status=status.HTTP_201_CREATED,
        )


class InquiryDetailView(APIView):
    permission_classes = [ViewerReadEditorWrite]

    def get(self, request, pk: str):
        inquiry = get_object_or_404(Inquiry, pk=pk)
        return Response(AdminInquirySerializer(inquiry).data)

    def patch(self, request, pk: str):
        inquiry = get_object_or_404(Inquiry, pk=pk)
        serializer = AdminInquirySerializer(inquiry, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        return Response(AdminInquirySerializer(updated).data)

    def delete(self, request, pk: str):
        inquiry = get_object_or_404(Inquiry, pk=pk)
        inquiry.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
