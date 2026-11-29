# Generated manually — adds admin_notes, is_deleted, deleted_at to accounts_user

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_rename_banhistory_user_banned_at_idx_accounts_cu_user_id_d6572d_idx_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='admin_notes',
            field=models.TextField(blank=True, default='', help_text='Private internal administrator notes regarding this customer.'),
        ),
        migrations.AddField(
            model_name='user',
            name='deleted_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='user',
            name='is_deleted',
            field=models.BooleanField(default=False, help_text='Soft deletion flag; preserves historical orders and invoices.'),
        ),
        migrations.AddIndex(
            model_name='user',
            index=models.Index(fields=['is_deleted', 'is_active'], name='accounts_us_is_dele_c47f77_idx'),
        ),
    ]
