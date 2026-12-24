from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('inventory', '0008_stockmovement_pack_quantity')]
    operations = [migrations.AlterField(
        model_name='stockmovement', name='unit_price',
        field=models.DecimalField(blank=True, decimal_places=10, max_digits=20, null=True),
    )]
