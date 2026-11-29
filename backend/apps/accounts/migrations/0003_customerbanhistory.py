# -*- coding: utf-8 -*-
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_user_customer_created_idx'),
    ]

    operations = [
        migrations.CreateModel(
            name='CustomerBanHistory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('ban_type', models.CharField(choices=[('TEMPORARY', 'Temporary Ban'), ('PERMANENT', 'Permanent Ban')], max_length=10)),
                ('reason', models.TextField()),
                ('banned_by', models.CharField(help_text='Admin username who issued the ban', max_length=255)),
                ('banned_at', models.DateTimeField()),
                ('expires_at', models.DateTimeField(blank=True, help_text='For temporary bans', null=True)),
                ('unbanned_at', models.DateTimeField(blank=True, null=True)),
                ('unbanned_by', models.CharField(blank=True, max_length=255)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='ban_history', to='accounts.user')),
            ],
            options={
                'db_table': 'accounts_customerbanhistory',
                'ordering': ['-banned_at'],
            },
        ),
        migrations.AddIndex(
            model_name='customerbanhistory',
            index=models.Index(fields=['user', 'banned_at'], name='banhistory_user_banned_at_idx'),
        ),
        migrations.AddIndex(
            model_name='customerbanhistory',
            index=models.Index(fields=['ban_type', 'expires_at'], name='banhistory_type_expires_idx'),
        ),
    ]