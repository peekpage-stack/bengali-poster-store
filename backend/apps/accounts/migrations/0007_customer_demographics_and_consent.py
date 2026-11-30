from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_customersecurityevent_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='consent_email_transactional',
            field=models.BooleanField(default=True, help_text='Consent to receive transactional shopping & order updates via Email.'),
        ),
        migrations.AddField(
            model_name='user',
            name='consent_marketing',
            field=models.BooleanField(default=False, help_text='Optional marketing updates and newsletter consent.'),
        ),
        migrations.AddField(
            model_name='user',
            name='consent_whatsapp_transactional',
            field=models.BooleanField(default=True, help_text='Consent to receive transactional shopping & order updates via WhatsApp.'),
        ),
        migrations.AddField(
            model_name='user',
            name='date_of_birth',
            field=models.DateField(blank=True, help_text="Customer's date of birth (used to calculate age server-side).", null=True),
        ),
        migrations.AddField(
            model_name='user',
            name='gender',
            field=models.CharField(blank=True, choices=[('MALE', 'Male'), ('FEMALE', 'Female'), ('NON_BINARY', 'Non-binary'), ('PREFER_NOT_TO_SAY', 'Prefer not to say')], default='', help_text='Optional customer gender.', max_length=20),
        ),
        migrations.AddField(
            model_name='user',
            name='whatsapp_country_code',
            field=models.CharField(blank=True, default='+91', help_text='Country code for WhatsApp number.', max_length=10),
        ),
        migrations.AddField(
            model_name='user',
            name='whatsapp_number',
            field=models.CharField(blank=True, default='', help_text="Customer's WhatsApp contact number.", max_length=20),
        ),
        migrations.CreateModel(
            name='CustomerCommunicationConsent',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('purpose', models.CharField(choices=[('TRANSACTIONAL_WHATSAPP', 'Transactional WhatsApp updates'), ('TRANSACTIONAL_EMAIL', 'Transactional Email updates'), ('MARKETING_EMAIL', 'Marketing newsletters & promotions'), ('MARKETING_WHATSAPP', 'Marketing WhatsApp offers')], max_length=50)),
                ('status', models.CharField(choices=[('GRANTED', 'Consent Granted'), ('WITHDRAWN', 'Consent Withdrawn')], default='GRANTED', max_length=20)),
                ('source', models.CharField(default='REGISTRATION_FORM', help_text='Registration form, profile settings, checkout, etc.', max_length=100)),
                ('ip_address', models.GenericIPAddressField(blank=True, null=True)),
                ('user_agent', models.CharField(blank=True, default='', max_length=500)),
                ('granted_at', models.DateTimeField(auto_now_add=True)),
                ('withdrawn_at', models.DateTimeField(blank=True, null=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='consents', to='accounts.user')),
            ],
            options={
                'db_table': 'accounts_customercommunicationconsent',
                'ordering': ['-granted_at'],
                'indexes': [
                    models.Index(fields=['user', 'purpose', 'status'], name='accounts_cu_user_id_44f141_idx'),
                    models.Index(fields=['granted_at'], name='accounts_cu_granted_d7b87c_idx'),
                ],
            },
        ),
    ]
