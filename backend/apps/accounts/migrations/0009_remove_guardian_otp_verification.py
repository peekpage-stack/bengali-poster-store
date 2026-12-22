from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    """
    Reconciles Django schema and migration state after removing guardian OTP
    verification (`accounts_guardianverificationtoken` table and the
    `verification_status`, `verification_method`, and `verified_at` columns on
    `accounts_customerguardian`).

    Uses idempotent IF EXISTS SQL so this migration applies cleanly without
    --fake on both:
      1. The live PostgreSQL database where these objects were already dropped manually.
      2. Fresh databases (including CI / Django test databases) migrated from 0001.
    """

    dependencies = [
        ('accounts', '0008_customer_guardian_verification'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql="""
                        DROP TABLE IF EXISTS accounts_guardianverificationtoken;
                        DROP INDEX IF EXISTS accounts_cu_verific_a5c7f8_idx;
                        DROP INDEX IF EXISTS idx_customerguardian_status;
                        ALTER TABLE accounts_customerguardian
                            DROP COLUMN IF EXISTS verification_status,
                            DROP COLUMN IF EXISTS verification_method,
                            DROP COLUMN IF EXISTS verified_at;
                    """,
                    reverse_sql=migrations.RunSQL.noop,
                ),
            ],
            state_operations=[
                migrations.RemoveIndex(
                    model_name='customerguardian',
                    name='accounts_cu_verific_a5c7f8_idx',
                ),
                migrations.RemoveField(
                    model_name='customerguardian',
                    name='verification_status',
                ),
                migrations.RemoveField(
                    model_name='customerguardian',
                    name='verification_method',
                ),
                migrations.RemoveField(
                    model_name='customerguardian',
                    name='verified_at',
                ),
                migrations.DeleteModel(
                    name='GuardianVerificationToken',
                ),
                migrations.AlterField(
                    model_name='customerguardian',
                    name='relationship',
                    field=models.CharField(
                        choices=[
                            ('FATHER', 'Father'),
                            ('MOTHER', 'Mother'),
                            ('LEGAL_GUARDIAN', 'Legal Guardian'),
                            ('OTHER', 'Other'),
                        ],
                        default='LEGAL_GUARDIAN',
                        help_text='Relationship of the guardian to the customer.',
                        max_length=30,
                    ),
                ),
                migrations.AlterField(
                    model_name='customerguardian',
                    name='consent_version',
                    field=models.CharField(
                        default='DPDP-2023-V1',
                        help_text='Version identifier of the consent notice accepted.',
                        max_length=30,
                    ),
                ),
                migrations.AlterField(
                    model_name='customerguardian',
                    name='consent_ip_address',
                    field=models.GenericIPAddressField(
                        blank=True,
                        help_text='IP address from which guardian consent was submitted.',
                        null=True,
                    ),
                ),
                migrations.AlterField(
                    model_name='customerguardian',
                    name='notify_order_placed',
                    field=models.BooleanField(
                        default=True,
                        help_text='Send immediate order confirmation notification to guardian.',
                    ),
                ),
                migrations.AlterField(
                    model_name='customerguardian',
                    name='user',
                    field=models.OneToOneField(
                        help_text='Customer under 18 associated with this parent or legal guardian.',
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='guardian',
                        to='accounts.user',
                    ),
                ),
            ],
        ),
    ]
