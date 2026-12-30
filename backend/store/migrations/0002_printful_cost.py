from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [('store', '0001_initial')]
    operations = [migrations.RenameField('storeorder', 'printful_cost_usd', 'printful_cost')]
