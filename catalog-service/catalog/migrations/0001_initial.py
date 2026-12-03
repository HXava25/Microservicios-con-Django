from django.db import migrations, models


def add_demo_products(apps, schema_editor):
    product = apps.get_model("catalog", "Product")
    product.objects.using(schema_editor.connection.alias).bulk_create(
        [
            product(name="Cuaderno", description="Cuaderno de tapa dura", price="4.50"),
            product(name="Lapicero", description="Boligrafo de tinta azul", price="1.25"),
            product(name="Mochila", description="Mochila urbana", price="29.90"),
        ]
    )


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Product",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True)),
                ("description", models.TextField(blank=True)),
                ("price", models.DecimalField(decimal_places=2, max_digits=10)),
                ("available", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.RunPython(add_demo_products, migrations.RunPython.noop),
    ]
