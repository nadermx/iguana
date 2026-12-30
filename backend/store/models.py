import uuid

from django.db import models


def new_token():
    return uuid.uuid4().hex


class StoreOrder(models.Model):
    """One parcel's worth of merch, paid on Stripe and made by Printful. Separate from sales.Order on purpose: that one
    is seats at a show, and every count of seats, demand and attendance reads it."""

    NEW, PAID, SENT, SHIPPED, REFUNDED = 'new', 'paid', 'sent', 'shipped', 'refunded'
    STATUSES = [(NEW, 'Checkout opened'), (PAID, 'Paid'), (SENT, 'At Printful'), (SHIPPED, 'Shipped'), (REFUNDED, 'Refunded')]

    token = models.CharField(max_length=32, unique=True, default=new_token, editable=False)
    status = models.CharField(max_length=12, choices=STATUSES, default=NEW, db_index=True)
    # [{"product", "size", "quantity", "unit_cents", "shipped": how many have left}]
    lines = models.JSONField(default=list)
    currency = models.CharField(max_length=3)
    shipping_cents = models.PositiveIntegerField(default=0)
    total_cents = models.PositiveIntegerField(default=0)
    country = models.CharField(max_length=2)
    lang = models.CharField(max_length=2, default='en')
    stripe_session = models.CharField(max_length=120, blank=True, db_index=True)
    stripe_payment_intent = models.CharField(max_length=120, blank=True, db_index=True)
    email = models.CharField(max_length=254, blank=True)
    name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address1 = models.CharField(max_length=200, blank=True)
    address2 = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    zip_code = models.CharField(max_length=20, blank=True)
    PRINTFUL, CTP = 'printful', 'ctp'
    # Who makes it, chosen when the checkout opens because the shipping price depends on it. printful_id holds either's id.
    supplier = models.CharField(max_length=10, choices=[(PRINTFUL, 'Printful'), (CTP, 'Crea tu Playera')],
                                default=PRINTFUL, db_default=PRINTFUL)
    printful_id = models.CharField(max_length=30, blank=True)
    # In the currency our Printful store is billed in: pesos.
    printful_cost = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    tracking = models.JSONField(default=list, blank=True)  # [{"number", "url"}], one per parcel
    error = models.TextField(blank=True)
    alerted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def number(self):
        return 'iguana-' + self.token[:12]

    def __str__(self):
        return f'{self.number} {self.status}'
