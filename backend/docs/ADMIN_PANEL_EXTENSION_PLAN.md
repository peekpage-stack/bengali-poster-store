# Admin Panel Extension Plan

## Overview

This document outlines the database models, APIs, validation, and authorization needed to extend the admin panel with the 16 modules defined in `ADMIN_PANEL_UPDATE_PLAN.md`.

---

## Current Architecture Summary

### PostgreSQL Models (Business Data)
- **`products.Poster`**: Product catalog with single image
- **`orders.Order`**: Customer orders with courier/ABW fields
- **`orders.OrderItem`**: Order line items
- **`accounts.User`**: Customer accounts
- **`orders.OrderStatusHistory`**: Order status change history

### MongoDB Collections (Admin Auth & Audit)
- **`admin_users`**: Administrator credentials and roles
- **`admin_audit_logs`**: Security audit trail

### URL Structure
```
/api/auth/              - Customer auth
/api/products/           - Public product catalog
/api/products/manage/    - Admin product management
/api/orders/             - Order endpoints
  /api/orders/my-orders/   (customer)
  /api/orders/admin/orders/ (admin)
  /api/orders/admin/update/ (admin)
/api/admin-portal/       - Admin auth and logs
/api/admin-portal/logs/  - MongoDB audit logs
```

---

## Models to Add (PostgreSQL)

### 1. Inventory (Stock Movement History)

```python
# apps/inventory/models.py
class StockMovement(models.Model):
    """
    Tracks inventory adjustments: stock addition, deductions, 
    damages, returns, and manual adjustments.
    """
    MOVEMENT_TYPES = [
        ('ADJUSTMENT', 'Manual Adjustment'),
        ('PURCHASE', 'Purchase Receipt'),
        ('SALE', 'Sale Deduction'),
        ('RETURN', 'Customer Return'),
        ('DAMAGED', 'Damaged Goods'),
        ('CORRECTION', 'Correction'),
    ]

    poster = models.ForeignKey(Posters, on_delete=models.CASCADE, related_name='stock_movements')
    movement_type = models.CharField(max_length=16, choices=MOVEMENT_TYPES)
    quantity_change = models.IntegerField(help_text="Positive for additions, negative for deductions")
    running_balance = models.PositiveIntegerField()
    reason = models.CharField(max_length=255, blank=True)
    admin = models.CharField(max_length=255, help_text="Username of admin making the adjustment")
    note = models.TextField(blank=True)
    order = models.ForeignKey('orders.Order', on_delete=models.SET_NULL, null=True, blank=True, related_name='stock_movements')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'inventory_stockmovement'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['poster', 'created_at']),
            models.Index(fields=['movement_type', 'created_at']),
        ]
```

### 2. Category (Categories & Collections)

```python
# apps/products/models.py (extend Poster)
class Category(models.Model):
    """Product categories with English and Bengali names."""
    name_en = models.CharField(max_length=100, unique=True)
    name_bn = models.CharField(max_length=100, blank=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    product_count = models.PositiveIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'products_category'
        ordering = ['display_order', 'name_en']


class Collection(models.Model):
    """Manual collections like 'Best Sellers', 'Festival Special'."""
    name_en = models.CharField(max_length=100)
    name_bn = models.CharField(max_length=100, blank=True)
    slug = models.SlugField(unique=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'products_collection'
        ordering = ['display_order', 'name_en']


class CollectionItem(models.Model):
    """Many-to-many: products in collections."""
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name='items')
    poster = models.ForeignKey('products.Poster', on_delete=models.CASCADE, related_name='collection_items')
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'products_collectionitem'
        unique_together = ['collection', 'poster']
        ordering = ['display_order']
```

### 3. Customer Ban History

```python
# apps/accounts/models.py (add to existing User model concept)
# Create new model for ban history
class CustomerBanHistory(models.Model):
    """
    Records temporary and permanent bans on customer accounts.
    """
    BAN_TYPES = [
        ('TEMPORARY', 'Temporary Ban'),
        ('PERMANENT', 'Permanent Ban'),
    ]

    user = models.ForeignKey('accounts.User', on_delete=models.CASCADE, related_name='ban_history')
    ban_type = models.CharField(max_length=10, choices=BAN_TYPES)
    reason = models.TextField()
    banned_by = models.CharField(max_length=255, help_text="Admin username who issued the ban")
    banned_at = models.DateTimeField()
    expires_at = models.DateTimeField(null=True, blank=True, help_text="For temporary bans")
    unbanned_at = models.DateTimeField(null=True, blank=True)
    unbanned_by = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'accounts_customerbanhistory'
        ordering = ['-banned_at']
        indexes = [
            models.Index(fields=['user', 'banned_at']),
            models.Index(fields=['ban_type', 'expires_at']),
        ]
```

### 4. Payment Transactions

```python
# apps/payments/models.py
class PaymentMethod(models.TextChoices):
    UPI = 'UPI', 'UPI'
    DEBIT_CARD = 'DEBIT_CARD', 'Debit Card'
    CREDIT_CARD = 'CREDIT_CARD', 'Credit Card'
    NET_BANKING = 'NET_BANKING', 'Net Banking'
    COD = 'COD', 'Cash on Delivery'

class PaymentTransaction(models.Model):
    """
    Records payment transactions. Separate from Order to allow
    multiple payments per order and refund records.
    """
    order = models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='payments')
    transaction_id = models.CharField(max_length=100, unique=True)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=[
        ('PENDING', 'Pending'),
        ('SUCCESS', 'Successful'),
        ('FAILED', 'Failed'),
        ('REFUNDED', 'Refunded'),
    ])
    paid_at = models.DateTimeField(null=True, blank=True)
    refunded_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    refund_reason = models.TextField(blank=True)
    gateway_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payments_paymenttransaction'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['order', 'status']),
            models.Index(fields=['payment_method', 'status']),
        ]


class RefundRequest(models.Model):
    """
    Records refund requests with status tracking.
    """
    payment = models.ForeignKey(PaymentTransaction, on_delete=models.CASCADE, related_name='refund_requests')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=[
        ('PENDING', 'Pending Approval'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('PROCESSING', 'Processing'),
        ('COMPLETED', 'Completed'),
    ], default='PENDING')
    requested_by = models.CharField(max_length=255)
    approved_by = models.CharField(max_length=255, blank=True)
    requested_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    refund_transaction_id = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'payments_refundrequest'
        ordering = ['-requested_at']
```

### 5. Coupon

```python
# apps/promotions/models.py
class Coupon(models.Model):
    """
    Discount coupons for orders.
    """
    DISCOUNT_TYPES = [
        ('PERCENTAGE', 'Percentage'),
        ('FIXED', 'Fixed Amount'),
        ('FREE_SHIPPING', 'Free Shipping'),
    ]

    code = models.CharField(max_length=32, unique=True)
    discount_type = models.CharField(max_length=15, choices=DISCOUNT_TYPES)
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    start_date = models.DateTimeField()
    expiry_date = models.DateTimeField()
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    per_customer_limit = models.PositiveIntegerField(default=1)
    usage_count = models.PositiveIntegerField(default=0)
    applicable_products = models.ManyToManyField('products.Poster', blank=True, related_name='coupons')
    applicable_categories = models.ManyToManyField('products.Category', blank=True)
    first_order_only = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'promotions_coupon'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['code'], name='coupon_code_idx'),
            models.Index(fields=['is_active', 'expiry_date']),
        ]

    @property
    def is_expired(self):
        from django.utils import timezone
        return timezone.now() > self.expiry_date

    @property
    def is_usage_limit_reached(self):
        if self.usage_limit is None:
            return False
        return self.usage_count >= self.usage_limit
```

### 6. Notification

```python
# apps/notifications/models.py
class NotificationType(models.TextChoices):
    NEW_ORDER = 'NEW_ORDER', 'New Order'
    ORDER_STATUS = 'ORDER_STATUS', 'Order Status Update'
    LOW_STOCK = 'LOW_STOCK', 'Low Stock Alert'
    OUT_OF_STOCK = 'OUT_OF_STOCK', 'Out of Stock Alert'
    CUSTOMER_BAN = 'CUSTOMER_BAN', 'Customer Ban'
    PAYMENT_REFUND = 'PAYMENT_REFUND', 'Payment Refund'
    SYSTEM_ERROR = 'SYSTEM_ERROR', 'System Error'

class Notification(models.Model):
    """
    Admin notifications for various events.
    """
    notification_type = models.CharField(max_length=30, choices=NotificationType.choices)
    title = models.CharField(max_length=255)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    actor = models.CharField(max_length=255, help_text="Username of admin")
    related_order = models.ForeignKey('orders.Order', null=True, blank=True, on_delete=models.SET_NULL)
    related_product = models.ForeignKey('products.Poster', null=True, blank=True, on_delete=models.SET_NULL)
    related_customer = models.ForeignKey('accounts.User', null=True, blank=True, on_delete=models.SET_NULL)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications_notification'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_read', 'created_at']),
            models.Index(fields=['notification_type', 'created_at']),
        ]
```

### 7. Activity Log (Enhanced)

The existing MongoDB `admin_audit_logs` collection needs enhancement for more granular tracking. We'll extend it via the API layer.

---

## MongoDB Collections to Extend

Add to `admin_users` collection:
```javascript
{
  "_id": ObjectId(...),
  "username": "admin",
  "password": "<bcrypt_hash>",
  "role": "admin",        // Authentication account type; preserve for existing admin accounts
  "admin_role": "product_manager",
  "is_active": true,
  "active": true,
  "token_version": 0,
  "email": "admin@example.com",
  "full_name": "Store Administrator",
  "created_at": ISODate(...),
  "updated_at": ISODate(...)
}
```

Role definitions and permission overrides are stored in the `admin_roles` collection. Existing admin documents without an `admin_role` remain Super Admins; management APIs cannot demote, deactivate, delete, or reset the password of a Super Admin. Admin passwords are bcrypt hashes, and password resets increment `token_version` to revoke existing sessions.

The admin portal exposes `/profile/`, `/profile/password/`, `/login-history/`, `/admin-users/`, `/roles/`, and `/permissions/` endpoints. Login history reads successful sign-in records from `admin_audit_logs`.

---

## API Endpoints

### Admin Portal API (`/api/admin-portal/`)

```
GET    /inventory/           - List stock movements
POST   /inventory/           - Create stock adjustment
GET    /inventory/<id>/      - Get movement details

GET    /categories/          - List categories
POST   /categories/          - Create category
GET    /categories/<slug>/   - Get category
PATCH  /categories/<slug>/   - Update category
DELETE /categories/<slug>/   - Delete category

GET    /collections/          - List collections
POST   /collections/          - Create collection
GET    /collections/<slug>/   - Get collection
PATCH  /collections/<slug>/   - Update collection
DELETE /collections/<slug>/   - Delete collection

GET    /customers/           - List customers
GET    /customers/<id>/      - Get customer
PATCH  /customers/<id>/ban   - Ban customer
PATCH  /customers/<id>/unban - Unban customer
GET    /customers/<id>/bans  - Get ban history

GET    /payments/            - List all payments
GET    /payments/<id>/       - Get payment details
POST   /payments/<id>/refund - Create refund request
GET    /refunds/             - List refund requests

GET    /coupons/             - List coupons
POST   /coupons/             - Create coupon
GET    /coupons/<code>/      - Get coupon
PATCH  /coupons/<code>/      - Update coupon
DELETE /coupons/<code>/     - Delete coupon

GET    /notifications/       - List notifications
PATCH  /notifications/<id>/read - Mark as read
PATCH  /notifications/read-all - Mark all as read
DELETE /notifications/<id>/  - Delete notification

GET    /admin/               - List admin users
POST   /admin/               - Create admin user
GET    /admin/<id>/          - Get admin details
PATCH  /admin/<id>/         - Update admin
DELETE /admin/<id>/         - Delete admin

GET    /settings/            - Get store settings
PUT    /settings/            - Update store settings

GET    /logs/                - Get activity logs (extended from existing)

POST   /undo/<action_id>/    - Execute undo operation
```

---

## Validation Rules

### Products (Existing - verified)
- Single image: JPG, JPEG, PNG, WebP
- Max 10MB file size
- Max 40M pixels
- One image mandatory

### Categories
- Name required, unique slug
- Bengali name optional
- Display order for sorting
- Products in category counted automatically

### Coupons
- Code unique, uppercase normalization
- Start date < Expiry date
- Usage limit optional
- Per-customer limit tracked
- Cannot exceed product/category permissions

### Orders (Existing - verified)
- Status transition validation enforced
- Cancellation only from PENDING/PROCESSING
- Inventory restoration on cancellation
- Courier details required before SHIPPED

### Payments
- Amount must match order total (minus discounts)
- Refund amount <= transaction amount
- Refund requires order status check

### Customers
- Phone validation: Indian mobile format
- Email validation
- Ban reason required
- Expiry required for temporary bans

---

## Authorization Model

### Roles (MongoDB `admin_users.admin_role`)

| Role | Permissions |
|------|-------------|
| `super_admin` | All modules, including user and role management |
| `product_manager` | Products, Inventory |
| `order_manager` | Orders, Customers |
| `delivery_manager` | Delivery, Orders |
| `content_manager` | Website content |
| `support_manager` | Customers, Orders, Notifications |
| `accountant` | Payments and refunds, Reports |

### Permission Scope
- The backend resolves each request's permission from its API path and the administrator's current MongoDB role; permissions are not trusted from the JWT or frontend.
- Admin-user management can be delegated through the `admin_users` permission. Role creation and permission changes remain Super Admin-only.
- Existing administrator records without an `admin_role` retain unrestricted Super Admin access.

---

## Data Migrations Required

### PostgreSQL Migrations
1. `0001_initial` - inventory app (StockMovement)
2. `0002_initial` - payments app (PaymentTransaction, RefundRequest)
3. `0003_initial` - promotions app (Coupon)
4. `0004_initial` - notifications app (Notification)
5. `0005_initial` - Category, Collection, CollectionItem
6. `0006_customerbanhistory` - accounts app extension

### MongoDB Migrations
1. Keep the existing administrator token and cookie authentication.
2. Resolve role permissions from `admin_roles` on protected API requests.
3. Keep the Super Admin role immutable through the management API.

---

## Undo System Design

### PostgreSQL Model
```python
# apps/undo/models.py
class UndoAction(models.Model):
    """
    Stores reversible actions for 5-second undo system.
    """
    ACTION_TYPES = [
        ('PRODUCT_DELETE', 'Product Deletion'),
        ('PRODUCT_ARCHIVE', 'Product Archive'),
        ('ORDER_CANCEL', 'Order Cancellation'),
        ('CUSTOMER_BAN', 'Customer Ban'),
        ('CUSTOMER_DELETE', 'Customer Deletion'),
        ('CATEGORY_DELETE', 'Category Deletion'),
        ('COLLECTION_DELETE', 'Collection Deletion'),
        ('COUPON_DELETE', 'Coupon Deletion'),
        ('COUPON_TOGGLE', 'Coupon Status Change'),
        ('STOCK_ADJUSTMENT', 'Stock Adjustment'),
    ]

    action_id = models.CharField(max_length=128, unique=True)
    action_type = models.CharField(max_length=30, choices=ACTION_TYPES)
    admin_username = models.CharField(max_length=255)
    admin_id = models.CharField(max_length=100, blank=True, default='')
    affected_record_id = models.CharField(max_length=100)
    previous_state = models.JSONField()
    restoration_data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    expiry_at = models.DateTimeField()
    executed = models.BooleanField(default=False)
    status = models.CharField(max_length=16, default='pending')

    class Meta:
        db_table = 'undo_action'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['action_id', 'executed']),
            models.Index(fields=['admin_username', 'created_at']),
            models.Index(fields=['expiry_at']),
        ]
```

### Workflow
1. Commit the eligible change and UndoAction record together; return the action ID only if both succeed.
2. The shared frontend response interceptor starts a five-second toast countdown after success and supports multiple concurrent actions.
3. Lock and validate ownership, status, expiry, and current record state before transactional restoration.
4. Record successful Undo operations in the admin activity log and mark the action as undone.
5. Refunds, transfers, courier pickups, delivered shipments, sent messages, and permanent personal-data erasure are not undoable.

---

## Implementation Order

1. **Database models** - Create apps and migrations
2. **Categories & Collections** - Independent, product-related
3. **Coupons** - Requires category/product relations
4. **Inventory** - Stock movement tracking
5. **Payments** - Transaction and refund tracking
6. **Notifications** - Event-driven system
7. **Customers** - Ban history and profile extensions
8. **Admin Users** - Role-based permissions
9. **Settings** - Store configuration
10. **Activity Logs** - Enhanced audit trail
11. **Undo System** - Database and API support
12. **Integration testing** - End-to-end flows

---

## Files to Create

```
backend/
├── apps/
│   ├── inventory/
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── views.py
│   │   ├── urls.py
│   │   └── migrations/0001_initial.py
│   ├── payments/
│   ├── promotions/
│   ├── notifications/
│   └── undo/
```

## Files to Modify

```
backend/
├── apps/products/
│   ├── models.py  (add Category, Collection)
│   └── serializers.py  (add category_display, collections)
├── apps/accounts/
│   └── models.py  (add CustomerBanHistory)
├── apps/admin_auth/
│   └── views.py  (enhance for role-based permissions)
└── config/
    └── urls.py  (add new app URLs)
```