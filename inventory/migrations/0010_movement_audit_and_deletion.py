import django.db.models.deletion
import django.db.models.manager
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('inventory', '0009_stockmovement_price_precision'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AlterModelOptions(name='stockmovement', options={'base_manager_name': 'all_objects', 'default_manager_name': 'objects', 'ordering': ['-timestamp', '-pk']}),
        migrations.AlterModelManagers(name='stockmovement', managers=[('objects', django.db.models.manager.Manager()), ('all_objects', django.db.models.manager.Manager())]),
        migrations.AddField(model_name='stockmovement', name='is_deleted', field=models.BooleanField(db_index=True, default=False)),
        migrations.AddField(model_name='stockmovement', name='revision', field=models.PositiveIntegerField(default=0)),
        migrations.CreateModel(name='MovementAudit', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('kind', models.CharField(choices=[('created', 'Created'), ('corrected', 'Corrected'), ('deleted', 'Deleted')], max_length=12)),
            ('actor_name', models.CharField(max_length=255)), ('changed_at', models.DateTimeField(default=django.utils.timezone.now)),
            ('before', models.JSONField(default=dict)), ('after', models.JSONField(default=dict)), ('reason', models.TextField()),
            ('stock_before', models.BigIntegerField(null=True)), ('stock_after', models.BigIntegerField(null=True)),
            ('actor', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ('movement', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='audit_events', to='inventory.stockmovement')),
        ], options={'ordering': ['-changed_at', '-pk']}),
    ]
