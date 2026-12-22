from .mongo import get_roles_collection


PERMISSIONS = (
    {'id': 'products', 'label': 'Products'},
    {'id': 'inventory', 'label': 'Inventory'},
    {'id': 'orders', 'label': 'Orders'},
    {'id': 'delivery', 'label': 'Delivery'},
    {'id': 'customers', 'label': 'Customers'},
    {'id': 'accounting', 'label': 'Payments and refunds'},
    {'id': 'reports', 'label': 'Reports'},
    {'id': 'promotions', 'label': 'Promotions'},
    {'id': 'content', 'label': 'Website content'},
    {'id': 'notifications', 'label': 'Notifications'},
    {'id': 'admin_users', 'label': 'Admin users'},
    {'id': 'activity_logs', 'label': 'Activity logs'},
    {'id': 'backups', 'label': 'Backups & recovery'},
)

ALL_PERMISSION_IDS = frozenset(permission['id'] for permission in PERMISSIONS)

DEFAULT_ROLES = (
    {'id': 'super_admin', 'name': 'Super Admin', 'permissions': sorted(ALL_PERMISSION_IDS), 'built_in': True},
    {'id': 'product_manager', 'name': 'Product Manager', 'permissions': ['products', 'inventory'], 'built_in': True},
    {'id': 'order_manager', 'name': 'Order Manager', 'permissions': ['orders', 'customers'], 'built_in': True},
    {'id': 'delivery_manager', 'name': 'Delivery Manager', 'permissions': ['delivery', 'orders'], 'built_in': True},
    {'id': 'content_manager', 'name': 'Content Manager', 'permissions': ['content'], 'built_in': True},
    {'id': 'support_manager', 'name': 'Support Manager', 'permissions': ['customers', 'notifications', 'orders'], 'built_in': True},
    {'id': 'accountant', 'name': 'Accountant', 'permissions': ['accounting', 'reports'], 'built_in': True},
)


def get_role(role_id):
    if role_id == 'super_admin':
        return DEFAULT_ROLES[0]
    stored = get_roles_collection().find_one({'id': role_id}, {'_id': 0})
    if stored:
        return stored
    return next((role for role in DEFAULT_ROLES if role['id'] == role_id), None)


def get_admin_role_id(admin):
    role_id = admin.get('admin_role')
    if role_id:
        return role_id
    if admin.get('role') == 'superadmin':
        return 'super_admin'
    # Existing MongoDB admin accounts predate role assignments and remain Super Admins.
    return 'super_admin'
