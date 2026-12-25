"""Join the independent access-control and timekeeping schema branches."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0002_group_access'),
        ('core', '0002_timekeeping_participation'),
    ]
    operations = []
