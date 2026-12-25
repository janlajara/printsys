from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


def profiles(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Profile = apps.get_model('core', 'GroupProfile')
    Profile.objects.bulk_create([Profile(group_id=pk) for pk in Group.objects.values_list('pk', flat=True)])


class Migration(migrations.Migration):
    dependencies = [('core', '0001_initial'), ('auth', '0012_alter_user_first_name_max_length')]
    operations = [
        migrations.AlterModelOptions(name='role', options={'permissions': [
            ('view_stock_actions', 'Can view stock action information'),
            ('change_stock_actions', 'Can deposit and withdraw stock'),
            ('view_inventory_settings', 'Can view inventory settings'),
            ('change_inventory_settings', 'Can edit inventory settings')]}),
        migrations.CreateModel(name='GroupProfile', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('description', models.TextField(blank=True)),
            ('group', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='profile', to='auth.group')),
            ('roles', models.ManyToManyField(blank=True, related_name='group_profiles', to='core.role')),
        ]),
        migrations.CreateModel(name='AccessAudit', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('actor_name', models.CharField(max_length=150)), ('target', models.CharField(max_length=200)),
            ('action', models.CharField(max_length=30)), ('before', models.JSONField(default=dict)),
            ('after', models.JSONField(default=dict)), ('created_at', models.DateTimeField(auto_now_add=True)),
            ('actor', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.RunPython(profiles, migrations.RunPython.noop),
    ]
