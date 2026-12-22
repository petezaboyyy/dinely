import enum


class StaffRole(enum.Enum):
    ADMIN = "admin"
    KITCHEN = "kitchen"
    CASHIER = "cashier"


class TableStatus(enum.Enum):
    FREE = "free"
    OCCUPIED = "occupied"  # kept for backward compat
    PENDING = "pending"
    PREPARING = "preparing"
    WAITING_FOR_PAYMENT = "waiting_for_payment"


class OrderStatus(enum.Enum):
    PENDING = "pending"
    PAID = "paid"
    CANCELLED = "cancelled"


class KitchenStatus(enum.Enum):
    PENDING = "pending"  # backward compat
    PREPARING = "preparing"
    READY = "ready"  # backward compat
    SERVED = "served"  # backward compat
    FINISHED = "finished"
    CANCELLED = "cancelled"


class PaymentMethod(enum.Enum):
    CASH = "cash"
    CARD = "card"
    QR = "qr"
