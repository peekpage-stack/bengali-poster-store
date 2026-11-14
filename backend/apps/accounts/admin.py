"""
Django Admin Configuration for Customer Accounts
------------------------------------------------
Registers the custom PostgreSQL User model in the default /django-admin/ interface
for quick database inspection during local development[cite: 1].
"""

from django.contrib import admin
from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    # Columns shown in the user table list
    list_display = ('id', 'full_name', 'email', 'phone', 'is_active', 'is_staff', 'created_at')
    
    # Sidebar filters
    list_filter = ('is_active', 'is_staff', 'created_at')
    
    # Search bar fields
    search_fields = ('full_name', 'email', 'phone')
    
    # Default sorting (newest customers first)
    ordering = ('-created_at',)
    
    # Prevent accidental modification of timestamps
    readonly_fields = ('created_at', 'updated_at', 'last_login')