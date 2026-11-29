# ADMIN PANEL UPDATE PLAN
## Bengali Poster E-Commerce Website

**Purpose:** Extend the existing admin panel with the new features described below.

**Critical instruction:** This is an update to an existing admin panel, NOT a request to redesign or rebuild it.

---

# 1. CRITICAL DESIGN PRESERVATION RULE

The existing admin panel theme and visual design MUST remain unchanged.

Cursor must follow these rules throughout implementation:

1. Do not redesign the existing admin panel.
2. Do not change the existing color palette, theme, typography, fonts, font sizes, spacing, border radius, shadows or visual identity.
3. Do not replace the existing sidebar, header, navigation design, dashboard layout or existing components.
4. Do not introduce a new UI framework or a different design system.
5. Reuse existing buttons, cards, tables, forms, modals, badges, dropdowns, notifications and layout components.
6. Follow the existing responsive design.
7. New pages and features must look like they were originally part of the existing admin panel.
8. Modify existing components only when necessary.
9. Do not remove working features unless explicitly requested in this document.
10. Do not perform unrelated refactoring.

**Before implementing anything, inspect the existing source code and identify how the current theme and components are implemented.**

If a new component is required, build it using the existing design patterns.

---

# 2. FEATURES TO REMOVE

Completely remove the following modules from the admin panel:

- Reviews & Ratings Management
- SEO Management

Remove their sidebar entries, routes, pages, navigation links and related UI.

Do not introduce SEO features such as:
- SEO settings
- Meta title and description management
- Sitemap management
- Robots.txt management
- SEO reports

Do not introduce product review or rating management.

Remove only the related features. Do not damage unrelated functionality.

---

# 3. COMPLETE ADMIN PANEL MODULES

The updated admin panel will contain these 16 modules:

1. Dashboard
2. Product Management
3. Inventory Management
4. Order Management
5. Customer Management
6. Payment Management
7. Categories & Collections
8. Coupons & Discounts
9. Shipping & Delivery
10. Website Content Management
11. Reports & Analytics
12. Notifications & Alerts
13. Admin Users & Roles
14. Store Settings
15. Activity Logs & System Monitoring
16. Global Confirmation & Undo System

---

# 4. MODULE REQUIREMENTS

## 4.1 Dashboard

Display:
- Total revenue
- Today's revenue
- Total orders
- Today's orders
- Pending orders
- Processing orders
- Shipped orders
- Delivered orders
- Cancelled orders
- Total customers
- Total products
- Active products
- Low-stock products
- Out-of-stock products
- Total refunds
- Average order value

Charts:
- Revenue trends
- Order trends
- Order status distribution
- Payment method distribution
- Best-selling products
- Category sales
- Cancellation statistics

Other features:
- Recent orders
- Recent activities
- Low-stock alerts
- Out-of-stock alerts
- Date filters
- Custom date range
- Quick navigation to relevant modules

Date filters:
- Today
- Yesterday
- Last 7 days
- Last 30 days
- This month
- Last month
- This year
- Custom range

Use Asia/Kolkata timezone.

## 4.2 Product Management

Product listing fields:
- Product image
- Product name
- Product ID
- SKU
- Category
- Regular price
- Selling price
- Stock quantity
- Status
- Created date
- Actions

Product creation/editing fields:
- English product name
- Bengali product name
- English description
- Bengali description
- SKU
- Category
- Tags
- Regular price
- Selling price
- MRP
- Cost price
- Stock quantity
- Low-stock threshold
- Product status
- Featured product
- New arrival
- Best seller

### VERY IMPORTANT: ONE IMAGE PER POSTER

Each product must have exactly ONE image.

Supported functionality:
- Upload one image
- Preview image
- Replace image
- Remove image
- JPG, JPEG, PNG and WebP
- Image size validation
- Dimension validation
- Image compression
- Thumbnail generation
- Image alternative text

Do not implement:
- Multiple product images
- Product image gallery
- Image carousel
- Multiple image upload

Additional product features:
- Automatic discount percentage
- Cost and profit calculation
- Scheduled sale price
- Product activation/deactivation
- Product archive
- Product duplication
- Product preview
- Search and filters
- Bulk product updates
- CSV import/export

## 4.3 Inventory Management

Display:
- Total stock
- Available products
- Low-stock products
- Out-of-stock products
- Estimated stock value

Features:
- Add stock
- Remove stock
- Manual stock adjustment
- Damaged stock records
- Returned stock records
- Automatic stock deduction according to the order policy
- Stock movement history
- Stock adjustment reason
- Admin information
- Low-stock notifications
- Inventory export

## 4.4 Order Management

Order listing:
- Order ID
- Customer name
- Phone number
- Order date
- Order amount
- Payment method
- Payment status
- Order status
- Delivery status

Search and filters:
- Order ID
- Customer name
- Phone number
- Order status
- Payment status
- Delivery status
- Date range

Order details:
- Customer information
- Billing address
- Shipping address
- Product details
- Product image
- SKU
- Quantity
- Unit price
- Subtotal
- Discounts
- Shipping charge
- Tax, if applicable
- Final amount
- Payment information
- Courier information
- Order history

Order statuses:
- Pending
- Confirmed
- Processing
- Packed
- Shipped
- Out for Delivery
- Delivered
- Cancelled
- Failed Delivery
- Returned
- Refunded

Additional actions:
- Confirm order
- Cancel order
- Update order status
- Add internal notes
- View order history
- Generate invoice
- Print invoice
- Generate packing slip
- Export orders
- Manage return requests

Keep order status separate from payment status.

## 4.5 Customer Management

Customer listing:
- Customer ID
- Name
- Email
- Phone
- Registration date
- Total orders
- Total spending
- Last order date
- Account status

Customer profile:
- Personal information
- Shipping addresses
- Billing addresses
- Order history
- Payment history
- Total spending
- Cancelled orders
- Returned orders
- Registration date
- Last login
- Admin notes

Customer actions:
- View
- Edit
- Add internal notes
- Delete
- Restore
- Temporarily ban
- Permanently ban
- Unban
- View ban history

### Temporary Ban

Duration options:
- 24 hours
- 3 days
- 7 days
- 30 days
- Custom expiry date and time

Requirements:
- Mandatory ban reason
- Automatic unban after expiry
- Manual early unban
- Ban history
- Confirmation dialog

### Permanent Ban

Requirements:
- Mandatory reason
- Block login
- Block new orders
- Manual unban
- Ban history
- Confirmation dialog

The backend must enforce restrictions. Hiding buttons in the frontend is not sufficient.

### Customer Deletion

Requirements:
- Confirmation dialog
- Optional deletion reason
- Prefer soft deletion
- Preserve historical orders
- Preserve payment records and invoices
- Restore during the 5-second Undo period

Permanent personal-data erasure must be a separate controlled process.

## 4.6 Payment Management

Dashboard:
- Successful payments
- Pending payments
- Failed payments
- Refunded amount
- COD payments
- Online payments

Transaction listing:
- Transaction ID
- Order ID
- Customer
- Payment method
- Amount
- Date
- Status

Payment methods:
- UPI
- Debit card
- Credit card
- Net banking
- Cash on Delivery

Refund functionality:
- View refund requests
- Approve or reject requests
- Full refund
- Partial refund
- Refund reason
- Refund transaction ID
- Refund history

Verify actual refunds through the payment provider.

Completed external refunds must not be automatically undone.

## 4.7 Categories & Collections

Category functionality:
- Create category
- Edit category
- Delete category
- English name
- Bengali name
- Description
- Slug
- Optional category thumbnail
- Display order
- Active/inactive status
- Product count

Collections:
- Best Sellers
- New Arrivals
- Trending Posters
- Festival Special
- Limited Edition
- Bengali Quotes
- Rabindra Sangeet
- Motivational Posters

Allow manual or rule-based product assignment.

## 4.8 Coupons & Discounts

Coupon creation:
- Coupon code
- Discount type
- Discount value
- Minimum order amount
- Maximum discount
- Start date
- Expiry date
- Usage limit
- Per-customer usage limit

Discount types:
- Percentage
- Fixed amount
- Free shipping

Restrictions:
- Specific products
- Specific categories
- First-order customers
- Festival offers

Actions:
- Create
- Edit
- Delete
- Activate/deactivate
- View usage history
- View performance

## 4.9 Shipping & Delivery Management

**IMPORTANT: Shipping and delivery will be managed manually by the admin.**

Do not implement automatic courier integration or automatic AWB generation.

### Order List

Display:
- Order ID
- Customer name
- Customer phone
- Order date
- Order amount
- Payment status
- Current order status
- Courier company
- AWB number
- Actions

Search:
- Order ID
- Customer name
- Phone number
- AWB number

Filters:
- Date
- Order status
- Delivery status
- Courier company

### Manual Order Status Update

Allow the admin to manually update:
- Pending
- Confirmed
- Processing
- Packed
- Shipped
- Out for Delivery
- Delivered
- Cancelled
- Failed Delivery
- Returned

Requirements:
- Status dropdown
- Update button
- Confirmation for important changes
- Update timestamp
- Admin identity
- Status history
- Optional delivery notes

### Manual Courier Details

Admin must manually enter:

- Courier company name
- AWB number / Tracking number
- Tracking URL (optional)
- Dispatch date
- Delivery notes (optional)

Features:
- Add courier information
- Edit courier information
- Update AWB
- Update courier company
- Copy AWB
- View saved courier information
- Maintain change history

### Customer Notification

After adding or updating courier details, allow the admin to notify the customer.

Notification content:
- Customer name
- Order ID
- Courier company
- AWB number
- Tracking URL
- Current delivery status

Do not require courier API integration.

## 4.10 Website Content Management

Homepage:
- Hero banners
- Promotional banners
- Featured products
- Best sellers
- New arrivals
- Trending products
- Festival collections
- Category sections

Banner management:
- Create
- Edit
- Delete
- One banner image
- Title
- Bengali subtitle
- English subtitle
- Button text
- Button URL
- Start and end dates
- Display order
- Active/inactive status

Static pages:
- About Us
- Contact Us
- Privacy Policy
- Terms & Conditions
- Shipping Policy
- Return & Refund Policy
- FAQ

Other:
- Announcement bar
- Footer content
- Social links
- WhatsApp contact

No SEO management.

## 4.11 Reports & Analytics

Sales reports:
- Daily
- Weekly
- Monthly
- Yearly
- Revenue
- Orders
- Average order value

Product reports:
- Best-selling products
- Lowest-selling products
- Most viewed products, only if tracking exists
- Low-stock products
- Out-of-stock products
- Product-wise revenue

Order reports:
- Completed
- Cancelled
- Returned
- Pending
- COD

Financial reports:
- Revenue
- Discounts
- Refunds
- Shipping charges
- Cost of goods sold
- Estimated gross profit
- Estimated net profit

Exports:
- CSV
- Excel
- PDF
- Print

## 4.12 Notifications & Alerts

Admin notifications:
- New orders
- New customers
- Successful payments
- Failed payments
- Low stock
- Out of stock
- Refund requests
- Order cancellations
- Failed deliveries

Notification center:
- Read/unread
- Mark all as read
- Delete
- Filter
- Unread count

Customer notification channels, depending on configured services:
- Email
- SMS
- WhatsApp
- Browser push

## 4.13 Admin Users & Roles

Admin user management:
- Create
- Edit
- Delete
- Activate/deactivate
- Reset password
- View profile
- Login history

Suggested roles:
- Super Admin
- Product Manager
- Order Manager
- Delivery Manager
- Content Manager
- Support Manager
- Accountant

Permissions:
- Dashboard
- Products
- Inventory
- Orders
- Customers
- Payments
- Refunds
- Shipping
- Reports
- Admin management
- Store settings

Enforce role permissions on the backend.

## 4.14 Store Settings

General:
- Store name
- Logo
- Description
- Email
- Phone
- WhatsApp
- Address
- Business hours

Regional:
- INR currency
- Asia/Kolkata timezone
- Date format
- Bengali language
- English language

Tax and invoice:
- GST settings, if applicable
- Tax percentage
- Tax-inclusive/exclusive
- Invoice number format
- Business details

Order:
- Order ID format
- COD availability
- Minimum order
- Cancellation settings
- Return settings

Shipping:
- Default shipping charge
- Free shipping threshold
- Estimated delivery time
- Serviceable PIN codes

Email:
- Email configuration
- Sender name
- Sender email
- Templates

## 4.15 Activity Logs & System Monitoring

Log:
- Admin login/logout
- Failed login
- Product creation/update/deletion
- Stock adjustments
- Order status changes
- Courier updates
- Customer deletion
- Customer ban/unban
- Payment changes
- Refund activities
- Store setting changes
- Undo operations

Each log should contain:
- Admin ID
- Action
- Affected record
- Previous value
- New value
- Timestamp

System monitoring:
- API errors
- Failed background jobs
- Payment webhook failures
- Image upload failures
- Database connection status
- Server health
- Backup status

## 4.16 Global Confirmation & 5-Second Undo

### Confirmation Dialogs

Show confirmation dialogs for sensitive actions:
- Product deletion
- Customer deletion
- Temporary ban
- Permanent ban
- Unban
- Category deletion
- Coupon deletion
- Banner deletion
- Order cancellation
- Admin deletion

Require reasons where appropriate.

### Undo Notification

After an eligible action succeeds, show:
- Success icon
- Action message
- Undo button
- 5-second countdown
- Progress indicator

The countdown starts only after backend confirmation.

### Backend Requirements

Store:
- Unique action ID
- Admin ID
- Affected record ID
- Action type
- Previous state or restoration data
- Action timestamp
- Expiry timestamp
- Undo status

Requirements:
- Backend validates every Undo request.
- Reject expired requests.
- Prevent duplicate Undo.
- Restore data transactionally.
- Record Undo in activity logs.
- Support multiple independent Undo actions.

### Undo-Eligible Actions

- Product deletion
- Product archive/deactivation
- Eligible product updates
- Eligible stock adjustments
- Eligible order status updates
- Eligible order cancellation
- Customer deletion
- Temporary customer ban
- Permanent customer ban
- Customer unban
- Category deletion/deactivation
- Coupon deletion/deactivation
- Banner deletion/update
- Eligible admin account deactivation

### Excluded from Automatic Undo

- Completed payment refunds
- Money transfers
- Completed courier pickups
- Delivered shipments
- Already sent emails or WhatsApp messages
- Permanent personal-data erasure

These require separate reversal procedures.

---

# 5. UPDATED SIDEBAR NAVIGATION

The existing sidebar design must be preserved.

Update only the navigation entries needed for the new modules.

Recommended navigation:

1. Dashboard
2. Products
3. Inventory Management
4. Categories & Collections
5. Orders
6. Customers
7. Payments & Refunds
8. Shipping & Delivery
9. Coupons & Discounts
10. Website Content
11. Reports & Analytics
12. Notifications

Administration:
- Admin Users & Roles
- Activity Logs & Monitoring
- Store Settings

Global Undo should work throughout the panel. It does not need a separate page unless the existing architecture makes one useful.

Do not include:
- Reviews & Ratings
- SEO Management

---

# 6. GLOBAL TECHNICAL REQUIREMENTS

1. Inspect the current architecture before coding.
2. Reuse the existing backend and database architecture.
3. Reuse existing API patterns.
4. Reuse existing authentication and authorization.
5. Do not break existing login or logout.
6. Preserve current routes unless changes are necessary.
7. Validate data on both frontend and backend.
8. Handle loading, empty, success and error states.
9. Add appropriate confirmation dialogs.
10. Keep audit logs for sensitive operations.
11. Protect customer and payment information.
12. Use database transactions for operations that require atomicity.
13. Do not trust frontend-only security checks.
14. Do not use mock data as a substitute for real backend functionality.
15. Do not claim a feature is complete until it has been tested.

---

# 7. IMPLEMENTATION STRATEGY

Implement the project in small, controlled phases.

1. Existing project inspection and theme analysis.
2. Sidebar and route updates.
3. Database and backend architecture planning.
4. Product management improvements.
5. Inventory management.
6. Customer management and ban system.
7. Order management improvements.
8. Manual shipping and AWB management.
9. Payment management.
10. Categories and collections.
11. Coupons and discounts.
12. Website content management.
13. Dashboard analytics.
14. Reports and analytics.
15. Notifications.
16. Admin roles and permissions.
17. Store settings.
18. Activity logs.
19. Global confirmation and Undo system.
20. Full integration testing.

Do not implement all modules in one large change.

Complete and test one phase before starting the next.

---

# FINAL NON-NEGOTIABLE REQUIREMENT

**PRESERVE THE EXISTING ADMIN PANEL THEME.**

The goal is to add functionality to the existing project, not create a new-looking admin panel.

Every new feature must visually match the existing interface.
