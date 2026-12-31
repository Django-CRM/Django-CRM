"""
Tests for orders/models.py - Order and OrderLineItem models.

Covers what the models decide themselves: the org and total of a line, and what a
deleted parent does to them.

Run with: pytest orders/tests/test_models.py -v
"""

from decimal import Decimal

import pytest

from accounts.models import Account
from contacts.models import Contact
from opportunity.models import Opportunity
from orders.models import Order, OrderLineItem

# ---------------------------------------------------------------------------
# Order model tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestOrderModel:
    """Test Order model creation, fields, and behavior."""

    def test_order_account_cascade_delete(self, org_a):
        """Deleting an account should cascade-delete its orders."""
        account = Account.objects.create(name="To Delete", org=org_a)
        Order.objects.create(name="Order to Delete", account=account, org=org_a)
        assert Order.objects.count() == 1
        account.delete()
        assert Order.objects.count() == 0

    def test_order_contact_set_null_on_delete(self, org_a):
        """Deleting a contact should set order.contact to NULL."""
        account = Account.objects.create(name="Test Account", org=org_a)
        contact = Contact.objects.create(first_name="John", last_name="Doe", org=org_a)
        order = Order.objects.create(
            name="Contact Order",
            account=account,
            contact=contact,
            org=org_a,
        )
        contact.delete()
        order.refresh_from_db()
        assert order.contact is None

    def test_order_opportunity_set_null_on_delete(self, org_a):
        """Deleting an opportunity should set order.opportunity to NULL."""
        account = Account.objects.create(name="Test Account", org=org_a)
        opportunity = Opportunity.objects.create(name="Opp", account=account, org=org_a)
        order = Order.objects.create(
            name="Opp Order",
            account=account,
            opportunity=opportunity,
            org=org_a,
        )
        opportunity.delete()
        order.refresh_from_db()
        assert order.opportunity is None


# ---------------------------------------------------------------------------
# OrderLineItem model tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestOrderLineItemModel:
    """Test OrderLineItem model creation, fields, and behavior."""

    def _make_order(self, org):
        account = Account.objects.create(name="Line Item Account", org=org)
        return Order.objects.create(name="Line Item Order", account=account, org=org)

    def test_auto_populate_org_from_order(self, org_a):
        """OrderLineItem should inherit org from parent order if not set."""
        order = self._make_order(org_a)
        item = OrderLineItem(order=order, name="Auto Org Item")
        item.save()
        assert item.org_id == org_a.pk

    def test_cross_org_raises_error(self, org_a, org_b):
        """OrderLineItem with org different from order.org should raise ValueError."""
        order = self._make_order(org_a)
        item = OrderLineItem(order=order, name="Cross Org Item", org=org_b)
        with pytest.raises(ValueError, match="must match"):
            item.save()

    def test_line_item_all_fields(self, org_a):
        """OrderLineItem can be created with all fields populated."""
        order = self._make_order(org_a)
        item = OrderLineItem.objects.create(
            order=order,
            name="Full Item",
            description="A fully specified line item",
            quantity=Decimal("5.00"),
            unit_price=Decimal("25.50"),
            discount_amount=Decimal("10.00"),
            sort_order=1,
            org=org_a,
        )
        assert item.quantity == Decimal("5.00")
        assert item.unit_price == Decimal("25.50")
        assert item.discount_amount == Decimal("10.00")
        # total is computed: 5 * 25.50 - 10 = 117.50
        assert item.total == Decimal("117.50")
        assert item.sort_order == 1

    def test_line_item_cascade_delete_with_order(self, org_a):
        """Deleting an order should cascade-delete its line items."""
        order = self._make_order(org_a)
        OrderLineItem.objects.create(order=order, name="Item 1", org=org_a)
        OrderLineItem.objects.create(order=order, name="Item 2", org=org_a)
        assert OrderLineItem.objects.count() == 2
        order.delete()
        assert OrderLineItem.objects.count() == 0

    def test_line_item_product_set_null_on_delete(self, org_a):
        """Deleting a product should set line_item.product to NULL."""
        from invoices.models import Product

        order = self._make_order(org_a)
        product = Product.objects.create(name="Test Product", price=10, org=org_a)
        item = OrderLineItem.objects.create(
            order=order,
            name="Product Item",
            product=product,
            org=org_a,
        )
        product.delete()
        item.refresh_from_db()
        assert item.product is None
