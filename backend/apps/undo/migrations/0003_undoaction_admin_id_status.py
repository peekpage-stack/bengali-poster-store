from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('undo', '0002_rename_undo_action_id_executed_idx_undo_action_action__e33ea1_idx_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='undoaction',
            name='admin_id',
            field=models.CharField(blank=True, default='', max_length=100),
        ),
        migrations.AddField(
            model_name='undoaction',
            name='status',
            field=models.CharField(
                choices=[
                    ('pending', 'Pending'),
                    ('undone', 'Undone'),
                    ('expired', 'Expired'),
                    ('conflicted', 'Conflicted'),
                ],
                default='pending',
                max_length=16,
            ),
        ),
    ]
