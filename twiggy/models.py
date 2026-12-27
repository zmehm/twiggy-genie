from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator
from .config import CITIES

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Allergen = Literal["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"]
ALIASES = {"peanuts": "peanut", "nuts": "tree_nut", "tree nuts": "tree_nut", "tree_nuts": "tree_nut", "milk": "dairy", "eggs": "egg", "soya": "soy"}

def normalize_diet(value):
    if value is None:
        return None
    value = value.strip().lower() if isinstance(value, str) else value
    return {"non-veg": "nonveg", "non_veg": "nonveg", "vegetarian": "veg"}.get(value, value)

def normalize_allergens(value):
    if not isinstance(value, list):
        raise ValueError("allergens must be a list")
    return sorted(set(ALIASES.get(str(x).lower().strip(), str(x).lower().strip()) for x in value))


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Address(Model):
    label: str = Field(min_length=3, max_length=500)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    is_demo: bool = False


class Profile(Model):
    diet: Diet = "veg"
    allergens: list[Allergen] = Field(default_factory=list, max_length=7)
    city: str
    budget: int | None = Field(default=None, ge=1, description="Optional user-chosen spending preference in rupees; null means no limit")
    address: Address | None = None

    @field_validator("diet", mode="before")
    @classmethod
    def normalize_diet(cls, value):
        return normalize_diet(value)

    @field_validator("allergens", mode="before")
    @classmethod
    def normalize_allergens(cls, value):
        return normalize_allergens(value)

    @field_validator("city")
    @classmethod
    def supported_city(cls, value):
        for city in CITIES:
            if value.lower().strip() == city.lower():
                return city
        raise ValueError(f"Supported cities: {', '.join(CITIES)}")


class Signup(Model):
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=12, max_length=128)
    profile: Profile


class Login(Model):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class Constraints(Model):
    _normalize_diet = field_validator("diet", mode="before")(normalize_diet)
    _normalize_allergens = field_validator("avoid_allergens", mode="before")(normalize_allergens)
    max_total: int | None = Field(default=None, ge=1, le=100000, description="Hard cart total cap in rupees")
    max_eta_minutes: int | None = Field(default=None, ge=1, le=240)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    avoid_allergens: list[Allergen] = Field(default_factory=list, max_length=7)
    diet: Diet | None = None

    @model_validator(mode="after")
    def valid_spice(self):
        if self.min_spice is not None and self.max_spice is not None and self.min_spice > self.max_spice:
            raise ValueError("min_spice cannot exceed max_spice")
        return self


class Search(Model):
    veg_only: bool = False
    query: str | None = Field(default=None, max_length=100)
    cuisine: str | None = Field(default=None, max_length=50)
    min_rating: float = Field(default=0, ge=0, le=5)
    max_price: int | None = Field(default=None, ge=1, le=100000, description="Maximum dish price in rupees")
    constraints: Constraints = Field(default_factory=Constraints)
    limit: int = Field(default=10, ge=1, le=50)


class MenuRequest(Model):
    restaurant_id: str = Field(pattern=r"^R\d{3}$")
    constraints: Constraints = Field(default_factory=Constraints)


class CartChange(Model):
    dish_id: str = Field(pattern=r"^D\d{4}$")
    quantity: int = Field(default=1, ge=0, le=100, description="Absolute quantity; zero removes item")
    replace_dish_id: str | None = Field(default=None, pattern=r"^D\d{4}$", description="Remove this item atomically when adding the replacement")
    constraints: Constraints | None = Field(default=None, description="Merge stricter request constraints into cart")


class Place(Model):
    confirmation_id: str = Field(min_length=20, max_length=128)
    confirmed: Literal[True] = Field(description="True only after user explicitly approves the current preview")
    high_value_acknowledged: bool = False
    budget_override_acknowledged: bool = False


class OrderRequest(Model):
    order_id: str = Field(min_length=20, max_length=128)


class DishView(Model):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: float
    prep_minutes: int
    rating: float
    eta_minutes: int | None


class RestaurantView(Model):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    price_band: int
    distance_km: float | None
    matching_dishes: list[DishView]


class SearchResult(Model):
    restaurants: list[RestaurantView]
    address_required_for_eta: bool


class MenuResult(Model):
    restaurant_id: str
    is_open: bool
    dishes: list[DishView]


class CartItem(Model):
    dish: DishView
    quantity: int
    line_total: float


class CartView(Model):
    version: int
    restaurant_id: str | None
    items: list[CartItem]
    subtotal: float
    delivery_fee: float
    total: float
    eta_minutes: int | None
    address: Address | None
    constraints: Constraints
    violations: list[str]


class PreviewView(Model):
    confirmation_id: str
    expires_at: float
    cart: CartView
    requires_high_value_acknowledgement: bool
    requires_budget_override: bool
    confirmation_prompt: str


class OrderEvent(Model):
    status: str
    occurred_at: float


class OrderView(Model):
    restaurant_name: str | None = None
    order_id: str
    status: str
    cart: CartView
    created_at: float
    events: list[OrderEvent]
