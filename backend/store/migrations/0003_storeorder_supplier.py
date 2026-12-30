from django.db import migrations, models


class Migration(migrations.Migration):
    # Merge note: depends on 0002_printful_cost from the Printful work, once that is committed.
    dependencies = [('store', '0002_printful_cost')]
    operations = [migrations.AddField('storeorder', 'supplier', models.CharField(
        max_length=10, choices=[('printful', 'Printful'), ('ctp', 'Crea tu Playera')], default='printful',
        db_default='printful'))]
