from __future__ import annotations

from contextvars import ContextVar
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from .commerce import Commerce

commerce = Commerce()
current_uid: ContextVar[str] = ContextVar('current_uid')
mcp = FastMCP('Twiggy Genie', instructions='Search for safe food, show a preview, obtain explicit human approval before placing. For totals above INR 2000 obtain additional approval. Never override budget without user authorization. Dish IDs must come from search or menu.', stateless_http=True, json_response=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=['127.0.0.1:*','localhost:*','[::1]:*', *[h.strip() for h in __import__('os').getenv('MCP_ALLOWED_HOSTS','').split(',') if h.strip()]], allowed_origins=['http://localhost:*','http://127.0.0.1:*', *[o.strip() for o in __import__('os').getenv('MCP_ALLOWED_ORIGINS','').split(',') if o.strip()]]))


class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: Literal['veg','egg','nonveg']
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    restaurant_name: str
    cuisine: str
    eta_minutes: int


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class SearchResult(BaseModel):
    restaurants: list[Restaurant]
    dishes: list[Dish]
    count: int


class MenuResult(BaseModel):
    restaurant: Restaurant
    dishes: list[Dish]


class CartItem(Dish):
    quantity: int
    subtotal: int


class Cart(BaseModel):
    items: list[CartItem]
    total: int
    currency: str
    eta_minutes: int
    budget: int
    default_budget: int
    extra_allergens: list[str] = Field(default_factory=list)
    request_diet: str | None = None
    max_eta_minutes: int | None = None


class Preview(Cart):
    confirmation_id: str | None
    expires_at: float | None = None
    requires_high_total_confirmation: bool
    message: str | None = None


class Order(BaseModel):
    order_id: str
    status: str
    items: list[CartItem]
    total: int
    created_at: float
    simulated: bool = True


Diet = Literal['veg','jain','eggetarian','nonveg']


@mcp.tool()
def search_restaurants(query: str = '', city: str | None = None, cuisine: str | None = None, veg: bool | None = None, diet: Diet | None = None, allergens: list[str] | None = None, max_price: Annotated[int | None,Field(ge=1)] = None, min_rating: Annotated[float | None,Field(ge=0,le=5)] = None, max_eta_minutes: Annotated[int | None,Field(ge=1)] = None, min_spice: Annotated[int | None,Field(ge=1,le=5)] = None, max_spice: Annotated[int | None,Field(ge=1,le=5)] = None, restaurant_id: str | None = None, limit: Annotated[int,Field(ge=1,le=100)] = 20, open_only: bool = True) -> SearchResult:
    """Search restaurants and matching dishes in your city. Profile restrictions always apply; allergen filters are exclusions. Prices in INR, ETA in minutes. Descriptions are deliberately excluded."""
    return SearchResult.model_validate(commerce.search(current_uid.get(),**locals()))


@mcp.tool()
def get_menu(restaurant_id: str) -> MenuResult:
    """Get the safe menu for a restaurant ID in your city."""
    return MenuResult.model_validate(commerce.menu(current_uid.get(),restaurant_id))


@mcp.tool()
def add_to_cart(dish_id: str = '', quantity: Annotated[int,Field(ge=0,le=100)] = 1, operation: Literal['add','set','remove','replace','clear'] = 'add', max_total: Annotated[int | None,Field(ge=1,le=100000)] = None, allow_budget_override: bool = False, extra_allergens: list[str] | None = None, diet: Diet | None = None, replace_dish_id: str | None = None, max_eta_minutes: Annotated[int | None,Field(ge=1,le=180)] = None) -> Cart:
    """Add a dish or edit the cart. Set quantity, remove, atomically replace, or clear. max_total is the approved cart budget; only set allow_budget_override after user approval. Optional max_eta_minutes persists a stricter cart delivery limit. Every mutation invalidates prior confirmations."""
    return Cart.model_validate(commerce.add(current_uid.get(),dish_id,quantity,operation,max_total,allow_budget_override,extra_allergens,diet,replace_dish_id,max_eta_minutes))


@mcp.tool()
def view_cart() -> Cart:
    """Return the authenticated user's cart and total."""
    return Cart.model_validate(commerce.cart(current_uid.get()))


@mcp.tool()
def preview_order(acknowledge_high_total: bool = False, extra_allergens: list[str] | None = None, diet: Diet | None = None) -> Preview:
    """Preview the cart and issue a single-use 5-minute confirmation ID. Above INR 2000, no ID is issued until additional human approval is acknowledged. Present the preview and wait for explicit approval before calling place_order."""
    return Preview.model_validate(commerce.preview(current_uid.get(),acknowledge_high_total,extra_allergens,diet))


@mcp.tool()
def place_order(confirmation_id: Annotated[str,Field(min_length=1,max_length=200)]) -> Order:
    """Place only after explicit user approval; requires the exact valid preview confirmation ID. Bound to this user, cart, total and expiry; cannot replay."""
    return Order.model_validate(commerce.place(current_uid.get(),confirmation_id))


@mcp.tool()
def track_order(order_id: str) -> Order:
    """Track your own order through the simulated lifecycle."""
    return Order.model_validate(commerce.track(current_uid.get(),order_id))


@mcp.tool()
def cancel_order(order_id: str) -> Order:
    """Cancel your own order before preparation begins."""
    return Order.model_validate(commerce.cancel(current_uid.get(),order_id))


TOOLS = {f.__name__:f for f in (search_restaurants,get_menu,add_to_cart,view_cart,preview_order,place_order,track_order,cancel_order)}


def invoke(uid,name,args):
    """In-process transport for the very same decorated MCP tool handlers."""
    token=current_uid.set(uid)
    try: return TOOLS[name](**args).model_dump()
    finally: current_uid.reset(token)
