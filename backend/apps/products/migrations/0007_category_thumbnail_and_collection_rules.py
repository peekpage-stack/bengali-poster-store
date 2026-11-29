# Generated manually for category thumbnail and collection rules

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0006_poster_extended_fields'),
    ]

    operations = [
        migrations.AddField(
            model_name='category',
            name='thumbnail',
            field=models.ImageField(
                blank=True,
                help_text='Optional category thumbnail image.',
                null=True,
                upload_to='categories/',
            ),
        ),
        migrations.AddField(
            model_name='collection',
            name='rule_type',
            field=models.CharField(
                choices=[
                    ('MANUAL', 'Manual Selection'),
                    ('BEST_SELLERS', 'Best Sellers'),
                    ('NEW_ARRIVALS', 'New Arrivals'),
                    ('TRENDING', 'Trending'),
                    ('FESTIVAL_SPECIAL', 'Festival Special'),
                    ('LIMITED_EDITION', 'Limited Edition'),
                    ('TAG_MATCH', 'Tag Match'),
                ],
                default='MANUAL',
                help_text='Assignment method: manual or automated rule.',
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name='collection',
            name='rule_value',
            field=models.CharField(
                blank=True,
                default='',
                help_text='Optional rule value (e.g. specific tag name).',
                max_length=255,
            ),
        ),
    ]
