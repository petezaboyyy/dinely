from __future__ import annotations

from app.enums import StaffRole, TableStatus, OrderStatus, KitchenStatus, PaymentMethod

from decimal import Decimal
from typing import List
from datetime import datetime, date
from pydantic import BaseModel, ConfigDict, Field, model_validator


class RestaurantSettingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    open_time: str | None = Field(default=None, max_length=10)
    close_time: str | None = Field(default=None, max_length=10)
    service_charge_pct: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    tax_pct: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    currency_symbol: str | None = Field(default=None, max_length=5)
    background_image_url: str | None = Field(default=None, max_length=500)


class RestaurantSettingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None = None
    open_time: str | None = None
    close_time: str | None = None
    service_charge_pct: Decimal | None = None
    tax_pct: Decimal | None = None
    currency_symbol: str | None = None
    background_image_url: str | None = None


class RestaurantSettingUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    open_time: str | None = Field(default=None, max_length=10)
    close_time: str | None = Field(default=None, max_length=10)
    service_charge_pct: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    tax_pct: Decimal | None = Field(default=None, max_digits=5, decimal_places=2)
    currency_symbol: str | None = Field(default=None, max_length=5)
    background_image_url: str | None = Field(default=None, max_length=500)


class StaffCreate(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    # bcrypt reads at most 72 bytes, so anything longer buys no strength
    # and only costs hashing time on every attempt.
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    role: StaffRole
    is_active: bool | None = True


class StaffResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    username: str
    display_name: str
    role: StaffRole
    is_active: bool | None


class StaffUpdate(BaseModel):
    username: str | None = Field(default=None, max_length=100)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=100)
    role: StaffRole | None = None
    is_active: bool | None = None


class MenuItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    price: Decimal = Field(..., max_digits=10, decimal_places=2, ge=0)
    category_id: int | None = Field(default=None, gt=0)
    image_url: str | None = Field(default=None, max_length=500)
    available: bool | None = True
    add_ons: dict[str, str] | None = Field(default_factory=dict)
    stock_enabled: bool | None = None
    stock_quantity: int | None = Field(default=None, gt=0)
    sort_order: int | None = None

    @model_validator(mode="after")
    def stock_logic(self) -> "MenuItemCreate":
        if self.stock_enabled is True:
            if self.stock_quantity is None:
                raise ValueError("need a stock_quantity when stock_enable is true")
            elif self.stock_quantity < 0:
                raise ValueError("stock_quantity cannot be negative")
            
        else:
            self.stock_quantity = None

        return self


class AddOnAvailabilityUpdate(BaseModel):
    """Body of PATCH /api/menu_item/{item_id}/addon_availability.

    This was a bare dict, so addon_name and enabled reached the route with no
    type, length or shape check, and addon_name was then used as a JSONB key.
    The bound matches the add-on names the menu item schema already accepts.
    """
    model_config = ConfigDict(extra="forbid")

    addon_name: str = Field(min_length=1, max_length=100)
    enabled: bool


class MenuItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    price: Decimal
    category_id: int | None = None
    image_url: str | None = None
    available: bool | None = None
    is_recommended: bool | None = None
    add_ons: dict[str, str] | None = None
    disabled_add_ons: dict[str, str] | None = None
    stock_enabled: bool | None = None
    stock_quantity: int | None = None
    sort_order: int | None = None


class MenuItemUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    price: Decimal | None = Field(default=0, max_digits=10, decimal_places=2, ge=0)
    category_id: int | None = Field(default=None, gt=0)
    image_url: str | None = Field(default=None, max_length=500)
    available: bool | None = True
    is_recommended: bool | None = None
    add_ons: dict[str, str] | None = Field(default_factory=dict)
    stock_enabled: bool | None = None
    stock_quantity: int | None = Field(default=None, gt=0)
    sort_order: int | None = None

    @model_validator(mode="after")
    def stock_logic(self) -> "MenuItemCreate":
        if self.stock_enabled is True:
            if self.stock_quantity is None:
                raise ValueError("need a stock_quantity when stock_enable is true")
            elif self.stock_quantity < 0:
                raise ValueError("stock_quantity cannot be negative")
            
        else:
            self.stock_quantity = None

        return self


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    sort_order: int | None = Field(default=None, gt=0)


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sort_order: int | None = None


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    sort_order: int | None = Field(default=None, gt=0)


class CartItemCreate(BaseModel):
    customer_id: int = Field(gt=0)
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(default=1, gt=0)
    add_ons: dict[str, str] | None = Field(default_factory=dict)
    notes: str | None = Field(default=None, max_length=500)


class CartItemQuickUpdate(BaseModel):
    customer_id: int = Field(gt=0)
    menu_item_id: int = Field(gt=0)


class CartItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    menu_item_id: int
    quantity: int | None
    add_ons: dict[str, str] | None = None
    notes: str | None = None


class CartItemUpdate(BaseModel):
    customer_id: int | None = Field(default=None, gt=0)
    menu_item_id: int | None = Field(default=None, gt=0)
    quantity: int | None = Field(default=None, gt=0)
    add_ons: dict[str, str] | None = Field(default_factory=dict)
    notes: str | None = Field(default=None, max_length=500)


class CustomerCreate(BaseModel):
    table_id: int = Field(gt=0)
    session_token: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    token: str = Field(min_length=1, max_length=64)
    is_active: bool | None = True


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int
    session_token: str
    name: str
    token: str
    is_active: bool | None
    updated_at: datetime | None


class CustomerUpdate(BaseModel):
    # No session_token and no token. Both are the values every customer-scoping
    # check compares against, so a staff caller who could rewrite them could
    # detach a diner from their own order or attach another party's order to a
    # live session. The session tokens are minted at QR login and cleared at
    # checkout, never set from a request body.
    model_config = ConfigDict(extra="forbid")

    table_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class TableCreate(BaseModel):
    number: int = Field(gt=0)
    status: TableStatus | None = TableStatus.FREE
    session_token: str | None = Field(default=None, max_length=64)
    session_started_at: datetime | None = None
    number_of_seats: int = Field(gt=0)
    location: str | None = Field(default=None, max_length=100)


class TableResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # No qr_token and no session_token. The QR image is rendered server-side
    # by table id (GET /api/table/{id}/qr.png), so no client needs the printed
    # token, and the session token is the seated party's credential. Returning
    # both handed them to every staff role's JavaScript on every table list.
    id: int
    number: int
    status: TableStatus | None
    session_started_at: datetime | None
    updated_at: datetime | None
    number_of_seats: int
    location: str | None


class TableUpdate(BaseModel):
    # No session_token. The table's token is what says which party is seated
    # here; rewriting it from a request body hands one party's order to
    # another. It is minted at QR login and cleared by the FREE transition in
    # the route itself.
    model_config = ConfigDict(extra="forbid")

    number: int | None = Field(default=None, gt=0)
    status: TableStatus | None = None
    session_started_at: datetime | None = None
    number_of_seats: int | None = Field(default=None, gt=0)
    location: str | None = Field(default=None, max_length=100)


class OrderCreate(BaseModel):
    table_id: int | None = Field(default=None, gt=0)
    session_token: str = Field(min_length=1, max_length=64)
    customer_id: int | None = Field(default=None, gt=0)
    customer_name: str | None = Field(default=None, max_length=100)
    status: OrderStatus | None = OrderStatus.PENDING
    is_paid: bool | None = False


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int | None
    session_token: str
    customer_id: int | None
    customer_name: str | None
    status: OrderStatus | None
    created_at: datetime | None
    updated_at: datetime | None
    is_paid: bool | None
    order_number: int | None = None
    # Null for an unpaid order, for one paid before 0016, and for one checked
    # out by a backend that did not send a method.
    payment_method: PaymentMethod | None = None


class OrderResponseWithOrderItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int | None
    session_token: str
    customer_id: int | None
    customer_name: str | None
    status: OrderStatus | None
    created_at: datetime | None
    updated_at: datetime | None
    is_paid: bool | None
    order_number: int | None = None
    # Null for an unpaid order, for one paid before 0016, and for one checked
    # out by a backend that did not send a method.
    payment_method: PaymentMethod | None = None

    order_items: List[OrderItemResponseNoOrderID] | None


class OrderUpdate(BaseModel):
    # No status or is_paid. Payment state transitions only through the
    # checkout_table and cancel_order functions, which also book the sale.
    # Set here, an order left every pending view without ever being recorded
    # as revenue.
    model_config = ConfigDict(extra="forbid")

    # No session_token either: orders.session_token is what scopes an order to
    # the party that placed it, and it is compared against on every customer
    # read path.
    table_id: int | None = Field(default=None, gt=0)
    customer_id: int | None = Field(default=None, gt=0)
    customer_name: str | None = Field(default=None, max_length=100)


class OrderItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: int = Field(gt=0)
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(default=1, gt=0)
    add_ons: dict[str, str] | None = Field(default_factory=dict)
    notes: str | None = Field(default=None, max_length=500)
    # No kitchen_status. Set here, a diner could create an item already marked
    # finished or cancelled, so it never reached the kitchen display while
    # still being billed in full. The kitchen sets it through
    # PATCH /api/order_item/status/{id}.


class OrderItemResponseNoOrderID(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_item_id: int
    name: str
    quantity: int | None
    unit_price: Decimal
    add_ons: dict[str, str] | None
    notes: str | None 
    kitchen_status: KitchenStatus | None
    created_at: datetime | None


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    menu_item_id: int
    name: str
    quantity: int | None
    unit_price: Decimal
    add_ons: dict[str, str] | None
    notes: str | None
    kitchen_status: KitchenStatus | None
    created_at: datetime | None


class OrderItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: int | None = Field(default=None, gt=0)
    menu_item_id: int | None = Field(default=None, gt=0)
    quantity: int | None = Field(default=None, gt=0)
    add_ons: dict[str, str] | None = Field(default_factory=dict)
    notes: str | None = Field(default=None, max_length=500)
    kitchen_status: KitchenStatus | None = None


class DailyItemPerformanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date | None
    quantity_sold: int | None
    gross_revenue: Decimal | None
    menu_item_id: int | None = None
    # The name the item was sold under that day, so a later rename does not
    # relabel past days. Null only for rows a backfill could not reach.
    item_name: str | None = None

    menu_item: MenuItemResponse | None


class DailyBusinessStatsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    total_revenue: Decimal | None
    total_orders: int | None
    completed_orders: int | None
    cancelled_orders: int | None
    total_customers: int | None
    average_order_value: Decimal | None
