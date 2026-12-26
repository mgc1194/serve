from django.db import migrations, models
from django.utils import timezone


def seed_fnbo_amtrak(apps, schema_editor):
    Bank = apps.get_model('banking', 'Bank')
    AccountType = apps.get_model('banking', 'AccountType')

    now = timezone.now()

    bank, _ = Bank.objects.update_or_create(
        name='First National Bank of Omaha (FNBO)',
        defaults={'updated_at': now},
    )

    AccountType.objects.update_or_create(
        handler_key='fnbo-amtrak',
        defaults={
            'name': 'Amtrak Card',
            'bank': bank,
            'updated_at': now,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ('banking', '0003_seed_citi_costco'),
    ]

    operations = [
        migrations.AlterField(
            model_name='accounttype',
            name='handler_key',
            field=models.CharField(
                choices=[
                    ('sofi-savings', 'SoFi Savings'),
                    ('sofi-checking', 'SoFi Checking'),
                    ('co-checking', '360 Checking'),
                    ('co-savings', '360 Performance Savings'),
                    ('co-quicksilver', 'Quicksilver Credit Card'),
                    ('wf-checking', 'Checking'),
                    ('wf-savings', 'Savings'),
                    ('chase', 'Chase Card'),
                    ('discover', 'Discover Card'),
                    ('amex-delta', 'Delta SkyMiles Card'),
                    ('citi-costco', 'Costco Anywhere Visa Card'),
                    ('fnbo-amtrak', 'Amtrak Card'),
                ],
                max_length=255,
                unique=True,
            ),
        ),
        migrations.RunPython(seed_fnbo_amtrak, migrations.RunPython.noop),
    ]
