from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('store', '0002_printful_cost')]
    operations = [migrations.AddField('storeorder', 'supplier', models.CharField(
        max_length=10, choices=[('printful', 'Printful'), ('ctp', 'Crea tu Playera')], default='printful',
        db_default='printful'))]
