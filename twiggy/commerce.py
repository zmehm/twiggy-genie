"""All business rules live here. REST and MCP are thin adapters."""
import json
import math
import secrets
import time

from .db import Database
from .errors import CommerceError
from .models import (Profile, Constraints, Search, MenuRequest, CartChange, Place,
                     SearchResult, MenuResult, CartView, PreviewView, OrderView)

STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def distance_km(lat1, lng1, lat2, lng2):
    a, b = math.radians(lat1), math.radians(lat2)
    delta = math.sin((b-a)/2)**2 + math.cos(a)*math.cos(b)*math.sin(math.radians(lng2-lng1)/2)**2
    return 6371 * 2 * math.asin(min(1, math.sqrt(delta)))


def travel(restaurant, profile):
    if not profile.address:
        return None, None
    km = distance_km(restaurant["lat"], restaurant["lng"], profile.address.lat, profile.address.lng)
    return round(km, 2), math.ceil(km / 20 * 60)  # deterministic demo speed: 20 km/h


def diet_ok(dish, diet):
    return {"veg": dish["veg_type"] == "veg",
            "jain": dish["veg_type"] == "veg" and bool(dish["jain_friendly"]),
            "eggetarian": dish["veg_type"] in ("veg", "egg"), "nonveg": True}[diet]


def dish_violations(dish, profile, constraints):
    violations = []
    if not diet_ok(dish, profile.diet) or (constraints.diet and not diet_ok(dish, constraints.diet)):
        violations.append("DIET_CONFLICT")
    if set(json.loads(dish["allergens_json"])) & (set(profile.allergens) | set(constraints.avoid_allergens)):
        violations.append("ALLERGEN_CONFLICT")
    if constraints.min_spice is not None and dish["spice_level"] < constraints.min_spice:
        violations.append("SPICE_CONFLICT")
    if constraints.max_spice is not None and dish["spice_level"] > constraints.max_spice:
        violations.append("SPICE_CONFLICT")
    return violations


def merge_constraints(old: Constraints, new: Constraints | None) -> Constraints:
    """Cart edits can tighten constraints, never silently relax earlier user instructions."""
    if new is None:
        return old
    values = old.model_dump()
    for key in ("max_total", "max_eta_minutes", "max_spice"):
        incoming = getattr(new, key)
        if incoming is not None:
            values[key] = min(values[key], incoming) if values[key] is not None else incoming
    if new.min_spice is not None:
        values["min_spice"] = max(old.min_spice or 0, new.min_spice)
    values["avoid_allergens"] = sorted(set(old.avoid_allergens) | set(new.avoid_allergens))
    if new.diet:
        rank = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}
        values["diet"] = max(filter(None, [old.diet, new.diet]), key=lambda d: rank[d])
    try:
        return Constraints(**values)
    except ValueError:
        raise CommerceError("CONSTRAINT_CONFLICT", "The new constraints conflict with the existing cart")


def dish_view(dish, restaurant, profile):
    _, minutes = travel(restaurant, profile)
    return {"id": dish["id"], "restaurant_id": dish["restaurant_id"], "name": dish["name"],
            "veg_type": dish["veg_type"], "jain_friendly": bool(dish["jain_friendly"]),
            "spice_level": dish["spice_level"], "allergens": json.loads(dish["allergens_json"]),
            "price": dish["price_paise"]/100, "prep_minutes": dish["prep_minutes"],
            "rating": dish["rating"], "eta_minutes": dish["prep_minutes"]+minutes if minutes is not None else None}


class Commerce:
    def __init__(self, db: Database):
        self.db = db

    def _user(self, conn, user_id):
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("UNAUTHORIZED", "Unknown user", 401)
        return user, Profile.model_validate_json(user["profile_json"])

    def search_restaurants(self, user_id: str, request: Search) -> SearchResult:
        from .matching import phrase_matches
        with self.db.connect() as conn:
            _, profile = self._user(conn, user_id)
            # Decide food vs venue intent before safety/location filtering. Otherwise an
            # unavailable food can turn into unrelated dishes at a similarly named venue.
            dish_query = bool(request.query) and any(
                phrase_matches(request.query, row["name"])
                for row in conn.execute("SELECT name FROM dishes").fetchall())
            restaurants = conn.execute("SELECT * FROM restaurants WHERE city=? AND is_open=1 AND rating>=? ORDER BY rating DESC,id", (profile.city,request.min_rating)).fetchall()
            output = []
            for restaurant in restaurants:
                if request.cuisine and request.cuisine.casefold() != restaurant["cuisine"].casefold():
                    continue
                dishes = conn.execute("SELECT * FROM dishes WHERE restaurant_id=? ORDER BY rating DESC,price_paise,id", (restaurant["id"],)).fetchall()
                eligible = []
                for dish in dishes:
                    if request.veg_only and dish["veg_type"] != "veg":
                        continue
                    if dish_violations(dish, profile, request.constraints):
                        continue
                    if request.max_price is not None and dish["price_paise"] > request.max_price*100:
                        continue
                    if request.constraints.max_total is not None and dish["price_paise"] > request.constraints.max_total*100:
                        continue
                    if request.query:
                        target = dish["name"] if dish_query else restaurant["name"]+" "+dish["name"]+" "+restaurant["cuisine"]
                        if not phrase_matches(request.query, target):
                            continue
                    view = dish_view(dish, restaurant, profile)
                    if request.constraints.max_eta_minutes is not None and (view["eta_minutes"] is None or view["eta_minutes"] > request.constraints.max_eta_minutes):
                        continue
                    eligible.append(view)
                if eligible:
                    # Raw description deliberately excluded: not needed for commerce decisions.
                    output.append({**{k: restaurant[k] for k in ("id","name","city","cuisine","rating","is_open","open_hours","price_band")},
                                   "distance_km": travel(restaurant,profile)[0], "matching_dishes": eligible[:5]})
                if len(output) >= request.limit:
                    break
            return SearchResult(restaurants=output, address_required_for_eta=profile.address is None)

    def get_menu(self, user_id: str, request: MenuRequest) -> MenuResult:
        with self.db.connect() as conn:
            _, profile = self._user(conn,user_id)
            restaurant = conn.execute("SELECT * FROM restaurants WHERE id=? AND city=?", (request.restaurant_id,profile.city)).fetchone()
            if not restaurant:
                raise CommerceError("RESTAURANT_NOT_FOUND", "No such restaurant in your city", 404)
            rows = conn.execute("SELECT * FROM dishes WHERE restaurant_id=? ORDER BY name,id", (request.restaurant_id,)).fetchall()
            views = [dish_view(d,restaurant,profile) for d in rows if not dish_violations(d,profile,request.constraints)]
            views = [d for d in views if (request.constraints.max_total is None or d["price"] <= request.constraints.max_total)
                     and (request.constraints.max_eta_minutes is None or (d["eta_minutes"] is not None and d["eta_minutes"] <= request.constraints.max_eta_minutes))]
            return MenuResult(restaurant_id=restaurant["id"], is_open=bool(restaurant["is_open"]), dishes=views)

    def _cart(self, conn, user_id) -> CartView:
        _, profile = self._user(conn,user_id)
        cart = conn.execute("SELECT * FROM carts WHERE user_id=?", (user_id,)).fetchone()
        constraints = Constraints.model_validate_json(cart["constraints_json"])
        rows = conn.execute("SELECT d.*,ci.quantity FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id WHERE ci.user_id=? ORDER BY d.id", (user_id,)).fetchall()
        violations, items, restaurant_ids, etas = [], [], set(), []
        subtotal_paise = 0
        for dish in rows:
            restaurant = conn.execute("SELECT * FROM restaurants WHERE id=?", (dish["restaurant_id"],)).fetchone()
            restaurant_ids.add(restaurant["id"])
            violations.extend(dish_violations(dish,profile,constraints))
            if not restaurant["is_open"]:
                violations.append("RESTAURANT_CLOSED")
            if restaurant["city"] != profile.city:
                violations.append("CITY_CONFLICT")
            view = dish_view(dish,restaurant,profile)
            subtotal_paise += dish["price_paise"]*dish["quantity"]
            items.append({"dish":view,"quantity":dish["quantity"],"line_total":dish["price_paise"]*dish["quantity"]/100})
            if view["eta_minutes"] is not None:
                etas.append(view["eta_minutes"])
        if len(restaurant_ids)>1:
            violations.append("MULTIPLE_RESTAURANTS")
        eta = max(etas) if etas else None
        if constraints.max_total is not None and subtotal_paise > constraints.max_total*100:
            violations.append("BUDGET_EXCEEDED")
        if rows and constraints.max_eta_minutes is not None and (eta is None or eta>constraints.max_eta_minutes):
            violations.append("ETA_EXCEEDED" if eta is not None else "ADDRESS_REQUIRED")
        return CartView(version=cart["version"],restaurant_id=next(iter(restaurant_ids),None),items=items,
                        subtotal=subtotal_paise/100,delivery_fee=0,total=subtotal_paise/100,
                        eta_minutes=eta,address=profile.address,constraints=constraints,violations=sorted(set(violations)))

    def view_cart(self, user_id: str) -> CartView:
        with self.db.connect() as conn:
            return self._cart(conn,user_id)

    def add_to_cart(self, user_id: str, request: CartChange) -> CartView:
        with self.db.connect(write=True) as conn:
            self._user(conn,user_id)
            cart = conn.execute("SELECT * FROM carts WHERE user_id=?", (user_id,)).fetchone()
            previous = Constraints.model_validate_json(cart["constraints_json"])
            # A replacement can explicitly change taste, while safety and spend caps persist.
            if request.replace_dish_id and request.constraints:
                if request.constraints.max_spice is not None:
                    previous = previous.model_copy(update={"min_spice": None, "max_spice": None})
                elif request.constraints.min_spice is not None:
                    previous = previous.model_copy(update={"min_spice": None, "max_spice": None})
            constraints = merge_constraints(previous,request.constraints)
            dish = conn.execute("SELECT * FROM dishes WHERE id=?", (request.dish_id,)).fetchone()
            if not dish:
                raise CommerceError("DISH_NOT_FOUND", "No such dish", 404)
            if request.replace_dish_id:
                deleted = conn.execute("DELETE FROM cart_items WHERE user_id=? AND dish_id=?", (user_id,request.replace_dish_id)).rowcount
                if not deleted:
                    raise CommerceError("ITEM_NOT_IN_CART", "The item to replace is not in your cart")
            if request.quantity == 0:
                conn.execute("DELETE FROM cart_items WHERE user_id=? AND dish_id=?", (user_id,request.dish_id))
            else:
                conn.execute("INSERT INTO cart_items VALUES(?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity", (user_id,request.dish_id,request.quantity))
            conn.execute("UPDATE carts SET version=version+1,constraints_json=? WHERE user_id=?", (constraints.model_dump_json(),user_id))
            result = self._cart(conn,user_id)
            if result.violations and request.quantity > 0:
                raise CommerceError(result.violations[0], "Cart rejected: " + ", ".join(result.violations))
            if not result.items:
                conn.execute("UPDATE carts SET constraints_json='{}' WHERE user_id=?", (user_id,))
                result = self._cart(conn,user_id)
            return result

    def preview_order(self, user_id: str) -> PreviewView:
        with self.db.connect(write=True) as conn:
            _, profile = self._user(conn,user_id)
            cart = self._cart(conn,user_id)
            self._validate_checkout(cart)
            user, _ = self._user(conn,user_id)
            confirmation_id, expiry = secrets.token_urlsafe(32), time.time()+300
            conn.execute("INSERT INTO previews(id,user_id,cart_version,profile_version,snapshot_json,expires_at) VALUES(?,?,?,?,?,?)", (confirmation_id,user_id,cart.version,user["profile_version"],cart.model_dump_json(),expiry))
            high = cart.total>2000
            override = profile.budget is not None and cart.total>profile.budget
            prompt = f"Confirm {len(cart.items)} item type(s) for ₹{cart.total:.2f} to {cart.address.label}?"
            if high:
                prompt += " This exceeds ₹2,000; explicitly approve the high-value purchase."
            if override:
                prompt += f" This exceeds your ₹{profile.budget} saved spending preference; explicitly approve that too."
            return PreviewView(confirmation_id=confirmation_id,expires_at=expiry,cart=cart,
                               requires_high_value_acknowledgement=high,requires_budget_override=override,confirmation_prompt=prompt)

    def _validate_checkout(self, cart):
        if not cart.items:
            raise CommerceError("EMPTY_CART", "Add an item before checkout")
        if not cart.address:
            raise CommerceError("ADDRESS_REQUIRED", "Save a delivery address with coordinates before checkout")
        if cart.violations:
            raise CommerceError(cart.violations[0], "Checkout rejected: " + ", ".join(cart.violations))

    def _checkout_quote(self, conn, user_id, request):
        user, profile = self._user(conn,user_id)
        preview = conn.execute("SELECT * FROM previews WHERE id=? AND user_id=?", (request.confirmation_id,user_id)).fetchone()
        if not preview:
            raise CommerceError("INVALID_CONFIRMATION", "Preview this user's cart first", 404)
        if preview["consumed"]:
            raise CommerceError("CONFIRMATION_USED", "This confirmation has already been used", 409)
        if preview["expires_at"] <= time.time():
            raise CommerceError("CONFIRMATION_EXPIRED", "Preview the cart again", 409)
        cart = self._cart(conn,user_id)
        if cart.version != preview["cart_version"] or user["profile_version"] != preview["profile_version"]:
            raise CommerceError("CART_CHANGED", "Cart or profile changed; preview again", 409)
        self._validate_checkout(cart)
        if cart.model_dump_json() != preview["snapshot_json"]:
            raise CommerceError("QUOTE_CHANGED", "Prices, eligibility or delivery estimate changed; preview again", 409)
        if cart.total>2000 and not request.high_value_acknowledged:
            raise CommerceError("HIGH_VALUE_CONFIRMATION_REQUIRED", "Ask explicitly for approval above ₹2,000")
        if profile.budget is not None and cart.total>profile.budget and not request.budget_override_acknowledged:
            raise CommerceError("BUDGET_CONFIRMATION_REQUIRED", "Ask explicitly before exceeding the user's saved spending preference")
        return cart

    def place_order(self, user_id: str, request: Place) -> OrderView:
        with self.db.connect(write=True) as conn:
            return self._place_order(conn, user_id, request)

    def place_mcp_order(self, user_id: str, request: Place) -> OrderView:
        """Eight-tool demo checkout: explicit preview approval completes placement.

        Genie web checkout retains its separate simulated-payment flow. This is
        server-side channel policy, not a model/tool argument that relaxes rules.
        All quote, ownership, expiry, consent and high-value checks are shared.
        """
        with self.db.connect(write=True) as conn:
            return self._place_order(conn, user_id, request, require_test_payment=False)

    def _place_order(self, conn, user_id, request, *, require_test_payment=True):
        from .payments import payment_mode
        cart = self._checkout_quote(conn, user_id, request)
        if payment_mode() == "test" and require_test_payment:
            payment = conn.execute("SELECT * FROM payments WHERE preview_id=? AND user_id=? AND status='PAID'", (request.confirmation_id,user_id)).fetchone()
            if not payment or payment["amount_paise"] != round(cart.total*100):
                raise CommerceError("PAYMENT_REQUIRED", "Complete the test payment before placing this order", 409)
        order_id, now = secrets.token_urlsafe(24), time.time()
        conn.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?)", (order_id,user_id,request.confirmation_id,"PLACED",cart.model_dump_json(),now,now))
        conn.execute("INSERT INTO order_events(order_id,status,occurred_at) VALUES(?,?,?)", (order_id,"PLACED",now))
        conn.execute("UPDATE previews SET consumed=1 WHERE id=?", (request.confirmation_id,))
        conn.execute("DELETE FROM cart_items WHERE user_id=?", (user_id,))
        conn.execute("UPDATE carts SET version=version+1,constraints_json='{}' WHERE user_id=?", (user_id,))
        return self._order(conn,user_id,order_id)


    def _order(self, conn, user_id, order_id):
        row = conn.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id,user_id)).fetchone()
        if not row:
            raise CommerceError("ORDER_NOT_FOUND", "No such order for this user", 404)
        events = conn.execute("SELECT status,occurred_at FROM order_events WHERE order_id=? ORDER BY occurred_at,id", (order_id,)).fetchall()
        cart = CartView.model_validate_json(row["snapshot_json"])
        restaurant = conn.execute("SELECT name FROM restaurants WHERE id=?", (cart.restaurant_id,)).fetchone()
        return OrderView(restaurant_name=restaurant["name"] if restaurant else None,order_id=row["id"],status=row["status"],cart=cart,created_at=row["created_at"],events=[dict(e) for e in events])

    def usual(self, user_id: str):
        """Only include delivered dishes still available to this profile."""
        with self.db.connect() as conn:
            _, profile = self._user(conn, user_id)
            orders = conn.execute(
                "SELECT snapshot_json,created_at FROM orders WHERE user_id=? AND status='DELIVERED' ORDER BY created_at DESC",
                (user_id,)).fetchall()
            counts, latest = {}, {}
            for order in orders:
                for item in json.loads(order["snapshot_json"])["items"]:
                    dish_id = item["dish"]["id"]
                    counts[dish_id] = counts.get(dish_id, 0) + 1
                    latest.setdefault(dish_id, order["created_at"])
            rows = []
            for dish_id in sorted(counts, key=lambda key: (-counts[key], -latest[key])):
                row = conn.execute(
                    "SELECT d.id,d.name,r.name AS restaurant FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=? AND r.city=? AND r.is_open=1",
                    (dish_id, profile.city)).fetchone()
                if row:
                    rows.append({**dict(row), "times_ordered": counts[dish_id]})
            result = []
            for row in rows:
                dish = conn.execute("SELECT * FROM dishes WHERE id=?", (row["id"],)).fetchone()
                if not dish_violations(dish, profile, Constraints()):
                    result.append(dict(row))
                if len(result)==5:
                    break
            return result

    def track_order(self, user_id: str, order_id: str) -> OrderView:
        with self.db.connect() as conn:
            return self._order(conn,user_id,order_id)

    def cancel_order(self, user_id: str, order_id: str) -> OrderView:
        with self.db.connect(write=True) as conn:
            order = self._order(conn,user_id,order_id)
            if order.status == "CANCELLED":
                return order
            if order.status not in ("PLACED", "ACCEPTED"):
                raise CommerceError("CANCELLATION_TOO_LATE", "Cancellation is allowed only before PREPARING", 409)
            now = time.time()
            conn.execute("UPDATE orders SET status='CANCELLED',updated_at=? WHERE id=?", (now,order_id))
            conn.execute("INSERT INTO order_events(order_id,status,occurred_at) VALUES(?,?,?)", (order_id,"CANCELLED",now))
            return self._order(conn,user_id,order_id)

    def advance_orders(self, interval: float = 15, now: float | None = None) -> int:
        if interval <= 0:
            raise ValueError("Simulator interval must be positive")
        now = time.time() if now is None else now
        count = 0
        with self.db.connect(write=True) as conn:
            orders = conn.execute("SELECT * FROM orders WHERE status NOT IN ('DELIVERED','CANCELLED')").fetchall()
            for order in orders:
                current = STATES.index(order["status"])
                target = min(4,max(current,int((now-order["created_at"])/interval)))
                for index in range(current+1,target+1):
                    occurred = order["created_at"]+index*interval
                    conn.execute("UPDATE orders SET status=?,updated_at=? WHERE id=?", (STATES[index],occurred,order["id"]))
                    conn.execute("INSERT INTO order_events(order_id,status,occurred_at) VALUES(?,?,?)", (order["id"],STATES[index],occurred))
                    count += 1
        return count
