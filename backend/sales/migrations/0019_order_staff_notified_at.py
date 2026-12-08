from django.db import migrations, models
from django.utils import timezone


def mark_existing(apps, schema_editor):
    """Every booking that already existed got its own alert, so the first digest must not repeat them."""
    Order = apps.get_model('sales', 'Order')
    Order.objects.filter(staff_notified_at__isnull=True).update(staff_notified_at=timezone.now())


class Migration(migrations.Migration):

    dependencies = [('sales', '0018_logintoken_ip')]

    operations = [
        migrations.AddField(model_name='order', name='staff_notified_at',
                            field=models.DateTimeField(blank=True, null=True)),
        migrations.RunPython(mark_existing, migrations.RunPython.noop),
    ]
