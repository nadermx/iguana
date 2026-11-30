"""The "what are we missing on the menu?" form on /menu/ (owner, 2026-11-30). Its alert goes to Andrew and John
(settings.FORM_NOTIFY_EMAILS), and the email field is optional (settings.OPTIONAL_EMAIL_FORMS)."""

from django.db import migrations


def add(apps, schema_editor):
    apps.get_model('catalog', 'FormEndpoint').objects.get_or_create(
        slug='menu-feedback',
        defaults={'intent': 'custom', 'title': 'Menu suggestion', 'success_message': 'Thanks! We read every one.'})


class Migration(migrations.Migration):
    dependencies = [('catalog', '0020_event_demand_note_pct')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
