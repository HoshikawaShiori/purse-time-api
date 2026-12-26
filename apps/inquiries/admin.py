from django.contrib import admin

from apps.inquiries.models import Inquiry


@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ['reference_id', 'name', 'email', 'piece_name', 'status', 'received_at']
    list_filter = ['status', 'received_at']
    search_fields = ['reference_id', 'name', 'email', 'piece_name', 'message']
