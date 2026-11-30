from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0007_customer_demographics_and_consent'),
    ]

    operations = [
        migrations.CreateModel(
            name='CustomerGuardian',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('guardian_name', models.CharField(help_text='Full legal name of parent or lawful guardian.', max_length=150)),
                ('guardian_email', models.EmailField(help_text='Email address of parent or lawful guardian.', max_length=254)),
                ('guardian_phone', models.CharField(help_text='Direct mobile / WhatsApp contact of parent or lawful guardian.', max_length=20)),
                ('relationship', models.CharField(choices=[('FATHER', 'Father'), ('MOTHER', 'Mother'), ('LEGAL_GUARDIAN', 'Legal Guardian')], default='LEGAL_GUARDIAN', help_text='Lawful relationship of the guardian to the minor.', max_length=30)),
                ('verification_status', models.CharField(choices=[('PENDING', 'Pending Verification'), ('VERIFIED', 'Verified'), ('WITHDRAWN', 'Consent Withdrawn'), ('REJECTED', 'Rejected')], db_index=True, default='PENDING', help_text='Parental consent verification status under DPDP Act 2023.', max_length=20)),
                ('verification_method', models.CharField(default='VERIFIABLE_PARENTAL_CONSENT', help_text='Statutory method used (e.g. SECURE_LINK_OTP_DECLARATION).', max_length=50)),
                ('verified_at', models.DateTimeField(blank=True, help_text='Timestamp when guardian verification was formally completed.', null=True)),
                ('consent_version', models.CharField(default='DPDP-2023-V1', help_text='Version identifier of statutory consent notice accepted.', max_length=30)),
                ('consent_ip_address', models.GenericIPAddressField(blank=True, help_text='IP address from which guardian verification was submitted.', null=True)),
                ('consent_user_agent', models.CharField(blank=True, default='', help_text='Browser user-agent string during consent submission.', max_length=500)),
                ('withdrawn_at', models.DateTimeField(blank=True, help_text='Timestamp when consent was revoked/withdrawn by guardian.', null=True)),
                ('withdrawal_reason', models.TextField(blank=True, default='', help_text='Reason for consent withdrawal if stated.')),
                ('notify_order_placed', models.BooleanField(default=True, help_text='Send immediate order confirmation notification to guardian.')),
                ('notify_order_status', models.BooleanField(default=True, help_text='Send shipping, dispatch, and delivery notifications to guardian.')),
                ('notify_payment', models.BooleanField(default=True, help_text='Send payment receipt and invoice alerts to guardian.')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.OneToOneField(help_text='Customer under 18 associated with this lawful guardian.', on_delete=django.db.models.deletion.CASCADE, related_name='guardian', to='accounts.user')),
            ],
            options={
                'verbose_name': 'Customer Guardian',
                'verbose_name_plural': 'Customer Guardians',
                'db_table': 'accounts_customerguardian',
            },
        ),
        migrations.CreateModel(
            name='GuardianVerificationToken',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('token', models.CharField(db_index=True, max_length=64, unique=True)),
                ('otp_code', models.CharField(max_length=6)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('expires_at', models.DateTimeField(help_text='Verification link expiration (default: 24 hours).')),
                ('otp_expires_at', models.DateTimeField(help_text='OTP code expiration (default: 15 minutes).')),
                ('attempt_count', models.PositiveIntegerField(default=0, help_text='Failed verification/OTP attempts (locks after 5).')),
                ('is_used', models.BooleanField(default=False)),
                ('used_at', models.DateTimeField(blank=True, null=True)),
                ('ip_address', models.GenericIPAddressField(blank=True, null=True)),
                ('guardian', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='verification_tokens', to='accounts.customerguardian')),
            ],
            options={
                'db_table': 'accounts_guardianverificationtoken',
            },
        ),
        migrations.AddIndex(
            model_name='customerguardian',
            index=models.Index(fields=['verification_status'], name='accounts_cu_verific_a5c7f8_idx'),
        ),
        migrations.AddIndex(
            model_name='customerguardian',
            index=models.Index(fields=['guardian_email'], name='accounts_cu_guardia_c37d6e_idx'),
        ),
        migrations.AddIndex(
            model_name='customerguardian',
            index=models.Index(fields=['guardian_phone'], name='accounts_cu_guardia_431e77_idx'),
        ),
        migrations.AddIndex(
            model_name='guardianverificationtoken',
            index=models.Index(fields=['token'], name='accounts_gu_token_53c9e6_idx'),
        ),
        migrations.AddIndex(
            model_name='guardianverificationtoken',
            index=models.Index(fields=['expires_at'], name='accounts_gu_expires_393165_idx'),
        ),
    ]
