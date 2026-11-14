CREATE DATABASE bengali_posters_db;

-- drop database bengali_posters_db

-- Step 2: Ensure UUID and standard extensions (optional utility)
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- -------------------------------------------------------------
-- Customer Accounts Table: accounts_user
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS accounts_user (
    id BIGSERIAL PRIMARY KEY,
    password VARCHAR(128) NOT NULL,
    last_login TIMESTAMPTZ NULL,
    is_superuser BOOLEAN NOT NULL DEFAULT FALSE,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(254) UNIQUE NULL,
    phone VARCHAR(20) UNIQUE NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_staff BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_customer_contact CHECK (email IS NOT NULL OR phone IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_accounts_user_email ON accounts_user(email);
CREATE INDEX IF NOT EXISTS idx_accounts_user_phone ON accounts_user(phone);

-- -------------------------------------------------------------
-- Poster Catalog Table: products_poster
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS products_poster (
    id BIGSERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    bengali_title VARCHAR(255) NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    category VARCHAR(100) NOT NULL DEFAULT 'Classic Cinema',
    image VARCHAR(100) NOT NULL,
    base_price NUMERIC(10, 2) NOT NULL CHECK (base_price > 0),
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_products_poster_category ON products_poster(category);
CREATE INDEX IF NOT EXISTS idx_products_poster_is_active ON products_poster(is_active);
CREATE INDEX IF NOT EXISTS idx_products_poster_created_at ON products_poster(created_at DESC);

-- -------------------------------------------------------------
-- Customer Orders Table: orders_order
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS orders_order (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES accounts_user(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED,
    full_name VARCHAR(200) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    address TEXT NOT NULL,
    city VARCHAR(100) NOT NULL,
    pincode VARCHAR(10) NOT NULL,
    total_amount NUMERIC(10, 2) NOT NULL CHECK (total_amount >= 0),
    status VARCHAR(30) NOT NULL DEFAULT 'PROCESSING',
    courier_name VARCHAR(100) NULL,
    tracking_number VARCHAR(100) NULL,
    delivery_notes TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_orders_order_user_id ON orders_order(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_order_status ON orders_order(status);
CREATE INDEX IF NOT EXISTS idx_orders_order_created_at ON orders_order(created_at DESC);

-- -------------------------------------------------------------
-- Order Line Items Table: orders_orderitem
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS orders_orderitem (
    id BIGSERIAL PRIMARY KEY,
    order_id BIGINT NOT NULL REFERENCES orders_order(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED,
    poster_id BIGINT NOT NULL REFERENCES products_poster(id) ON DELETE RESTRICT DEFERRABLE INITIALLY DEFERRED,
    size VARCHAR(10) NOT NULL DEFAULT 'A4',
    frame_type VARCHAR(50) NOT NULL DEFAULT 'None',
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0)
);

CREATE INDEX IF NOT EXISTS idx_orders_orderitem_order_id ON orders_orderitem(order_id);
CREATE INDEX IF NOT EXISTS idx_orders_orderitem_poster_id ON orders_orderitem(poster_id);



/* insert datas sample */

-- Insert a test customer account
-- Default password hash corresponds to: TestPass123! (Django PBKDF2)
INSERT INTO accounts_user (
    password,
    last_login,
    is_superuser,
    full_name,
    email,
    phone,
    is_active,
    is_staff,
    created_at,
    updated_at
)
VALUES (
    'pbkdf2_sha256$720000$hZkL9Yw3B7d1$5yI28Zt+X6pYm+e1i+vH9Yk7yLzO7tU8qR6sW3aP0mQ=',
    NULL,
    FALSE,
    'Priyamay Mondal',
    'priyamay@example.com',
    '9876543210',
    TRUE,
    FALSE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
)
ON CONFLICT (email) DO NOTHING;

-- Insert core catalog posters
INSERT INTO products_poster (
    title,
    bengali_title,
    description,
    category,
    image,
    base_price,
    stock,
    is_active,
    created_at,
    updated_at
)
VALUES
(
    'Apur Sansar (The World of Apu)',
    'অপুর সংসার',
    '1959 Satyajit Ray masterpiece cinema poster print on 300 GSM textured archival matte paper.',
    'Classic Cinema',
    'posters/placeholder.jpg',
    399.00,
    25,
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
),
(
    'Charulata - The Lonely Wife',
    'চারুলতা',
    'Minimalist Victorian Kolkata artistic wall print inspired by Rabindranath Tagore''s Nastanirh.',
    'Classic Cinema',
    'posters/placeholder.jpg',
    449.00,
    18,
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
),
(
    'Meghe Dhaka Tara (The Cloud-Capped Star)',
    'মেঘে ঢাকা তারা',
    'Ritwik Ghatak''s monumentally powerful Partition tragedy art print in high-contrast screenprint finish.',
    'Classic Cinema',
    'posters/placeholder.jpg',
    399.00,
    12,
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
),
(
    'Kolkata Tramway Nostalgia',
    'কলকাতা ট্রাম নস্টালজিয়া',
    'Heritage College Street tram artwork with sepia watercolor tones.',
    'Vintage Kolkata',
    'posters/placeholder.jpg',
    349.00,
    4, -- Triggers low-stock alert (< 5)
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
),
(
    'Bidrohi - Kazi Nazrul Islam',
    'বিদ্রোহী - কাজী নজরুল ইসলাম',
    'Bold typographic art featuring verses from the revolutionary poem Bidrohi on gold-foiled heavy stock.',
    'Literature & Poetry',
    'posters/placeholder.jpg',
    299.00,
    30,
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
),
(
    'Bhooter Raja Dilo Bor',
    'ভূতের রাজা দিল বর',
    'Classic Goopy Gyne Bagha Byne musical scene illustration in folk art styling.',
    'Classic Cinema',
    'posters/placeholder.jpg',
    349.00,
    2, -- Triggers low-stock alert (< 5)
    TRUE,
    CURRENT_TIMESTAMP,
    CURRENT_TIMESTAMP
)
ON CONFLICT DO NOTHING;

SELECT * FROM accounts_user;
select * from orders_order;
select * from orders_orderitem;
select * from products_poster;

-- select * from students

-- Check that Apur Sansar stock dropped from 25 to 23
SELECT id, title, stock FROM products_poster WHERE id = 1;

-- Check the newly created order and line items
SELECT * FROM orders_order;
SELECT * FROM orders_orderitem;