from unittest.mock import Mock, patch
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory

from apps.inventory.serializers import (
    StockMovementSerializer,
    StockMovementCreateSerializer,
    InventoryProductSerializer,
)
from apps.inventory.views import (
    InventoryOverviewView,
    InventoryProductListView,
    StockMovementListView,
    InventoryCsvExportView,
)
from apps.products.models import Poster


class StockMovementSerializerTests(SimpleTestCase):
    def test_movement_create_validation_rules(self):
        fake_poster = Mock(pk=1)

        with patch('rest_framework.relations.PrimaryKeyRelatedField.to_internal_value', return_value=fake_poster):
            # Zero quantity rejected
            serializer = StockMovementCreateSerializer(data={
                'poster': fake_poster.pk,
                'movement_type': 'PURCHASE',
                'quantity_change': 0,
            })
            self.assertFalse(serializer.is_valid())
            self.assertIn('quantity_change', serializer.errors)

            # Purchase auto-corrects to positive
            attrs = serializer.validate({
                'poster': fake_poster,
                'movement_type': 'PURCHASE',
                'quantity_change': -10,
            })
            self.assertEqual(attrs['quantity_change'], 10)
            self.assertEqual(attrs['reason'], 'Restock / Purchase receipt')

            # Damaged auto-corrects to negative deduction
            attrs = serializer.validate({
                'poster': fake_poster,
                'movement_type': 'DAMAGED',
                'quantity_change': 5,
            })
            self.assertEqual(attrs['quantity_change'], -5)
            self.assertEqual(attrs['reason'], 'Damaged stock write-off')

            # Manual adjustment can be negative or positive
            attrs_pos = serializer.validate({
                'poster': fake_poster,
                'movement_type': 'ADJUSTMENT',
                'quantity_change': 3,
                'reason': 'Found extra in storeroom',
            })
            self.assertEqual(attrs_pos['quantity_change'], 3)

            attrs_neg = serializer.validate({
                'poster': fake_poster,
                'movement_type': 'ADJUSTMENT',
                'quantity_change': -2,
                'reason': 'Inventory write-down',
            })
            self.assertEqual(attrs_neg['quantity_change'], -2)


class InventoryProductSerializerTests(SimpleTestCase):
    def test_stock_status_mapping(self):
        in_stock = Mock(
            id=1,
            title='In Stock Poster',
            bengali_title='',
            sku='PST-001',
            category='Classic Cinema',
            category_fk=None,
            stock=20,
            low_stock_threshold=5,
            cost_price='100.00',
            base_price='200.00',
            image=None,
            is_active=True,
            is_archived=False,
            updated_at=None,
        )
        low_stock = Mock(
            id=2,
            title='Low Stock Poster',
            bengali_title='',
            sku='PST-002',
            category='Classic Cinema',
            category_fk=None,
            stock=3,
            low_stock_threshold=5,
            cost_price='100.00',
            base_price='200.00',
            image=None,
            is_active=True,
            is_archived=False,
            updated_at=None,
        )
        out_of_stock = Mock(
            id=3,
            title='Out Poster',
            bengali_title='',
            sku='PST-003',
            category='Classic Cinema',
            category_fk=None,
            stock=0,
            low_stock_threshold=5,
            cost_price='100.00',
            base_price='200.00',
            image=None,
            is_active=True,
            is_archived=False,
            updated_at=None,
        )

        s_in = InventoryProductSerializer(in_stock)
        self.assertEqual(s_in.data['stock_status'], 'IN_STOCK')
        self.assertEqual(s_in.data['stock_value'], 2000.0)

        in_stock.category_fk = Mock(name_en='Phase 6 QA Category')
        self.assertEqual(
            InventoryProductSerializer(in_stock).data['category_fk_name'],
            'Phase 6 QA Category',
        )

        s_low = InventoryProductSerializer(low_stock)
        self.assertEqual(s_low.data['stock_status'], 'LOW_STOCK')

        s_out = InventoryProductSerializer(out_of_stock)
        self.assertEqual(s_out.data['stock_status'], 'OUT_OF_STOCK')
        self.assertEqual(s_out.data['stock_value'], 0.0)


class InventoryApiViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = {'username': 'inventory-manager', 'role': 'admin'}
        self.perm_patcher = patch(
            'apps.admin_auth.permissions.IsMongoDBAdminAuthenticated.has_permission',
            return_value=True,
        )
        self.perm_patcher.start()
        self.addCleanup(self.perm_patcher.stop)

        self.rel_patcher = patch(
            'rest_framework.relations.PrimaryKeyRelatedField.to_internal_value',
            return_value=Mock(pk=1),
        )
        self.rel_patcher.start()
        self.addCleanup(self.rel_patcher.stop)

    def test_stock_adjustment_view_success_and_undo_registration(self):
        fake_poster = Mock(
            pk=1,
            id=1,
            title='Charulata',
            stock=10,
            save=Mock(),
        )
        fake_movement = Mock(
            id=42,
            poster=fake_poster,
            poster_title='Charulata',
            poster_bengali_title='',
            poster_sku='PST-CHA-001',
            movement_type='PURCHASE',
            movement_type_display='Purchase Receipt',
            quantity_change=5,
            running_balance=15,
            running_balance_display=15,
            reason='Restock delivery',
            admin='inventory-manager',
            note='',
            order=None,
            order_id=None,
            created_at='2026-11-29T18:00:00Z',
        )

        with patch('django.db.transaction.atomic'):
            with patch('apps.inventory.views.Poster.objects.select_for_update') as mock_sfu:
                mock_sfu.return_value.get.return_value = fake_poster
                with patch('apps.inventory.views.StockMovement.objects.create', return_value=fake_movement):
                    with patch('apps.undo.models.UndoAction.objects.create') as mock_undo:
                        with patch('apps.inventory.views._write_inventory_audit'):
                            request = self.factory.post('/api/admin-portal/inventory/adjust/', {
                                'poster': 1,
                                'movement_type': 'PURCHASE',
                                'quantity_change': 5,
                                'reason': 'Restock delivery',
                            }, format='json')
                            request.admin_user = self.admin_user

                            view = StockMovementListView.as_view()
                            response = view(request)

                            self.assertEqual(response.status_code, 201)
                            self.assertEqual(fake_poster.stock, 15)
                            fake_poster.save.assert_called_once_with(update_fields=['stock', 'updated_at'])
                            self.assertIn('undo', response.data)
                            self.assertEqual(response.data['undo']['expires_in_seconds'], 5)
                            mock_undo.assert_called_once()

    def test_stock_adjustment_insufficient_stock_rejected(self):
        fake_poster = Mock(
            pk=1,
            id=1,
            title='Devi',
            stock=2,
            save=Mock(),
        )

        with patch('django.db.transaction.atomic'):
            with patch('apps.inventory.views.Poster.objects.select_for_update') as mock_sfu:
                mock_sfu.return_value.get.return_value = fake_poster
                request = self.factory.post('/api/admin-portal/inventory/adjust/', {
                    'poster': 1,
                    'movement_type': 'DAMAGED',
                    'quantity_change': 5,  # Auto-corrects to -5; 2 - 5 = -3 (rejected)
                    'reason': 'Broken frame',
                }, format='json')
                request.admin_user = self.admin_user

                view = StockMovementListView.as_view()
                response = view(request)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data['code'], 'insufficient_stock')
                self.assertEqual(fake_poster.stock, 2)  # Unchanged!

    def test_inventory_csv_export(self):
        fake_poster = Mock(
            id=1,
            title='Nayak',
            bengali_title='নায়ক',
            sku='PST-NAY-001',
            category='Classic Cinema',
            stock=15,
            low_stock_threshold=5,
            cost_price='120.00',
            base_price='350.00',
            updated_at=Mock(strftime=Mock(return_value='2026-11-29 18:00:00')),
        )
        with patch('apps.inventory.views.Poster.objects.filter') as mock_filter:
            mock_filter.return_value.order_by.return_value = [fake_poster]
            request = self.factory.get('/api/admin-portal/inventory/export.csv?type=stock')
            request.admin_user = self.admin_user

            view = InventoryCsvExportView.as_view()
            response = view(request)

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
            content = response.content.decode('utf-8')
            self.assertIn('Nayak', content)
            self.assertIn('PST-NAY-001', content)
            self.assertIn('IN STOCK', content)
