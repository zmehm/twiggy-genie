PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT,
 profile_json TEXT NOT NULL CHECK(json_valid(profile_json)),
 profile_version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tokens (
 token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS tokens_user ON tokens(user_id);
CREATE TABLE IF NOT EXISTS restaurants (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL,
 description TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL,
 rating REAL NOT NULL, open_hours TEXT NOT NULL,
 is_open INTEGER NOT NULL CHECK(is_open IN (0,1)), price_band INTEGER NOT NULL CHECK(price_band BETWEEN 1 AND 4)
);
CREATE INDEX IF NOT EXISTS restaurants_city ON restaurants(city, is_open, cuisine);
CREATE TABLE IF NOT EXISTS dishes (
 id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id), name TEXT NOT NULL,
 veg_type TEXT NOT NULL CHECK(veg_type IN ('veg','egg','nonveg')),
 jain_friendly INTEGER NOT NULL CHECK(jain_friendly IN (0,1)),
 spice_level INTEGER NOT NULL CHECK(spice_level BETWEEN 0 AND 5),
 allergens_json TEXT NOT NULL CHECK(json_valid(allergens_json)),
 price_paise INTEGER NOT NULL CHECK(price_paise > 0),
 prep_minutes INTEGER NOT NULL CHECK(prep_minutes > 0), rating REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS dishes_restaurant ON dishes(restaurant_id, veg_type, price_paise);
CREATE TABLE IF NOT EXISTS carts (
 user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 version INTEGER NOT NULL DEFAULT 0,
 constraints_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(constraints_json))
);
CREATE TABLE IF NOT EXISTS cart_items (
 user_id TEXT NOT NULL REFERENCES carts(user_id) ON DELETE CASCADE,
 dish_id TEXT NOT NULL REFERENCES dishes(id), quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 100),
 PRIMARY KEY(user_id,dish_id)
);
CREATE TABLE IF NOT EXISTS previews (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), cart_version INTEGER NOT NULL,
 profile_version INTEGER NOT NULL, snapshot_json TEXT NOT NULL CHECK(json_valid(snapshot_json)),
 expires_at REAL NOT NULL, consumed INTEGER NOT NULL DEFAULT 0 CHECK(consumed IN (0,1))
);
CREATE INDEX IF NOT EXISTS previews_user ON previews(user_id);
CREATE TABLE IF NOT EXISTS orders (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
 preview_id TEXT NOT NULL UNIQUE REFERENCES previews(id),
 status TEXT NOT NULL CHECK(status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')),
 snapshot_json TEXT NOT NULL CHECK(json_valid(snapshot_json)),
 created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS orders_user ON orders(user_id,created_at);
CREATE TABLE IF NOT EXISTS order_events (
 id INTEGER PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
 status TEXT NOT NULL, occurred_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
 user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 history_json TEXT NOT NULL CHECK(json_valid(history_json))
);

CREATE TABLE IF NOT EXISTS payments (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
 preview_id TEXT NOT NULL UNIQUE REFERENCES previews(id),
 amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
 status TEXT NOT NULL CHECK(status IN ('PENDING','PAID')),
 public_token TEXT NOT NULL UNIQUE,
 approval_json TEXT NOT NULL,
 expires_at DOUBLE PRECISION NOT NULL,
 created_at DOUBLE PRECISION NOT NULL,
 order_id TEXT UNIQUE REFERENCES orders(id)
);
