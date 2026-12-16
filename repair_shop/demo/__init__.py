from functools import partial

from repair_shop.pricing.quote import quote_from_catalog
from repair_shop.services.catalog import CatalogService
from repair_shop.services.devices import DeviceService
from repair_shop.services.estimates import EstimateService
from repair_shop.services.orders import OrderService
from repair_shop.services.users import UserService


class DemoServices:
    """Для ЛР 1 расчёт работает в той же сессии, без запуска gRPC."""

    def __init__(self, session):
        self.users = UserService(session)
        self.devices = DeviceService(session)
        self.catalog = CatalogService(session)
        self.estimates = EstimateService(session, partial(quote_from_catalog, session))
        self.orders = OrderService(session, self.estimates)
