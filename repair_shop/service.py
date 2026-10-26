from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import delete, exists, select, text
from sqlalchemy.orm import selectinload

from .errors import ConflictError, NotFoundError, PermissionDenied, ValidationError
from .models import (
    ACTIVE_STATUSES,
    Device,
    OrderService,
    OrderStatusHistory,
    RepairOrder,
    ServiceType,
    User,
)
from .security import hash_password, verify_password

TRANSITIONS = {
    "new": {"diagnostics", "cancelled"},
    "diagnostics": {"in_progress", "cancelled"},
    "in_progress": {"ready"},
    "ready": {"completed"},
    "completed": set(),
    "cancelled": set(),
}


def clean_text(value, label, minimum, maximum):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise ValidationError(f"{label}: требуется от {minimum} до {maximum} символов.")
    return value.strip()


def clean_email(value):
    value = clean_text(value, "Email", 3, 254).lower()
    if value.count("@") != 1 or not all(value.split("@")) or any(c.isspace() for c in value):
        raise ValidationError("Некорректный email.")
    return value


def money(value):
    if type(value) is not int or not 0 <= value <= 2**63 - 1:
        raise ValidationError(
            "Цена должна быть целым неотрицательным числом копеек в диапазоне BIGINT."
        )
    return value


@dataclass(frozen=True)
class EstimateLine:
    service_id: int
    price_kopecks: int
    version: int


@dataclass(frozen=True)
class Estimate:
    lines: tuple[EstimateLine, ...]

    @property
    def total_kopecks(self):
        return sum(line.price_kopecks for line in self.lines)


class Workshop:
    """Операции мастерской. Вызываются внутри Database.transaction()."""

    def __init__(self, session):
        self.session = session

    def _get(self, model, entity_id, *, lock=False):
        query = select(model).where(model.id == entity_id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        entity = self.session.scalar(query)
        if entity is None:
            raise NotFoundError(f"{model.__name__} #{entity_id} не найден.")
        return entity

    def _add(self, entity):
        self.session.add(entity)
        self.session.flush()
        return entity

    def _actor(self, actor_id, roles=None):
        actor = self._get(User, actor_id)
        if roles is not None and actor.role not in roles:
            raise PermissionDenied("У пользователя нет прав на эту операцию.")
        return actor

    def _owner(self, actor_id, device):
        actor = self._actor(actor_id, {"client"})
        if actor.id != device.owner_id:
            raise PermissionDenied("Устройство принадлежит другому клиенту.")
        return actor

    def _touch(self, order):
        order.updated_at = max(datetime.now(timezone.utc), order.created_at)

    def register_client(self, email, full_name, password):
        return self._add(
            User(
                email=clean_email(email),
                full_name=clean_text(full_name, "Имя", 2, 100),
                password_hash=hash_password(password),
                role="client",
            )
        )

    def bootstrap_admin(self, email, full_name, password):
        """Первичная настройка из локального CLI, не публичная регистрация.

        Блокировка таблицы исключает создание двух первых админов одновременно.
        """
        self.session.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
        if self.session.scalar(select(exists().where(User.role == "admin"))):
            raise ConflictError(
                "Администратор уже создан. Используйте существующую учётную запись."
            )
        return self._add(
            User(
                email=clean_email(email),
                full_name=clean_text(full_name, "Имя", 2, 100),
                password_hash=hash_password(password),
                role="admin",
            )
        )

    def authenticate(self, email, password):
        user = self.session.scalar(select(User).where(User.email == clean_email(email)))
        if user is None or not verify_password(password, user.password_hash):
            raise PermissionDenied("Неверный email или пароль.")
        return user

    def create_user(self, actor_id, email, full_name, password, role="technician"):
        self._actor(actor_id, {"admin"})
        if role not in {"client", "technician", "admin"}:
            raise ValidationError("Роль: client, technician или admin.")
        return self._add(
            User(
                email=clean_email(email),
                full_name=clean_text(full_name, "Имя", 2, 100),
                password_hash=hash_password(password),
                role=role,
            )
        )

    def set_user_role(self, actor_id, user_id, role):
        if role not in {"client", "technician", "admin"}:
            raise ValidationError("Роль: client, technician или admin.")
        self.session.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
        self._actor(actor_id, {"admin"})
        user = self._get(User, user_id, lock=True)
        if user.role == "admin" and role != "admin":
            another_admin = self.session.scalar(
                select(
                    exists().where(
                        User.role == "admin",
                        User.id != user_id,
                    )
                )
            )
            if not another_admin:
                raise ConflictError("Нельзя изменить роль последнего администратора.")
        user.role = role
        self.session.flush()
        return user

    def get_user(self, actor_id, user_id):
        actor = self._actor(actor_id)
        if actor.id != user_id and actor.role != "admin":
            raise PermissionDenied("Доступен только собственный профиль.")
        return self._get(User, user_id)

    def list_users(self, actor_id, *, limit=50, offset=0):
        self._actor(actor_id, {"admin"})
        self._page(limit, offset)
        return list(
            self.session.scalars(select(User).order_by(User.id).limit(limit).offset(offset))
        )

    def update_user(self, actor_id, user_id, *, email=None, full_name=None, password=None):
        self.get_user(actor_id, user_id)
        user = self._get(User, user_id, lock=True)
        if email is not None:
            user.email = clean_email(email)
        if full_name is not None:
            user.full_name = clean_text(full_name, "Имя", 2, 100)
        if password is not None:
            user.password_hash = hash_password(password)
        self.session.flush()
        return user

    def delete_user(self, actor_id, user_id):
        self.get_user(actor_id, user_id)
        user = self._get(User, user_id, lock=True)
        if user.role == "admin":
            raise ConflictError("Удаление администратора в первой версии не предусмотрено.")
        if self.session.scalar(
            select(exists().where(Device.owner_id == user_id))
        ) or self.session.scalar(select(exists().where(OrderStatusHistory.actor_id == user_id))):
            raise ConflictError("Пользователь связан с устройствами или историей заявок.")
        self.session.delete(user)
        self.session.flush()

    @staticmethod
    def _page(limit, offset):
        if type(limit) is not int or type(offset) is not int or not 1 <= limit <= 100 or offset < 0:
            raise ValidationError("limit: 1–100, offset: неотрицательное целое число.")

    def add_device(self, actor_id, device_type, manufacturer, model, serial_number=None):
        self._actor(actor_id, {"client"})
        if device_type not in {"phone", "tablet", "computer"}:
            raise ValidationError("Тип устройства: phone, tablet или computer.")
        return self._add(
            Device(
                owner_id=actor_id,
                device_type=device_type,
                manufacturer=clean_text(manufacturer, "Производитель", 1, 80),
                model=clean_text(model, "Модель", 1, 100),
                serial_number=None
                if serial_number is None
                else clean_text(serial_number, "Серийный номер", 1, 100),
            )
        )

    def get_device(self, actor_id, device_id):
        actor = self._actor(actor_id)
        device = self._get(Device, device_id)
        if actor.role == "client" and device.owner_id != actor.id:
            raise PermissionDenied("Устройство принадлежит другому клиенту.")
        return device

    def list_devices(self, actor_id, *, limit=50, offset=0):
        actor = self._actor(actor_id)
        self._page(limit, offset)
        query = select(Device).order_by(Device.id)
        if actor.role == "client":
            query = query.where(Device.owner_id == actor.id)
        return list(self.session.scalars(query.limit(limit).offset(offset)))

    def update_device(
        self, actor_id, device_id, *, manufacturer=None, model=None, serial_number=None
    ):
        device = self._get(Device, device_id, lock=True)
        self._owner(actor_id, device)
        if manufacturer is not None:
            device.manufacturer = clean_text(manufacturer, "Производитель", 1, 80)
        if model is not None:
            device.model = clean_text(model, "Модель", 1, 100)
        if serial_number is not None:
            device.serial_number = clean_text(serial_number, "Серийный номер", 1, 100)
        self.session.flush()
        return device

    def delete_device(self, actor_id, device_id):
        device = self._get(Device, device_id, lock=True)
        self._owner(actor_id, device)
        if self.session.scalar(select(exists().where(RepairOrder.device_id == device_id))):
            raise ConflictError("Устройство используется в заявках и не может быть удалено.")
        self.session.delete(device)
        self.session.flush()

    def add_service(self, actor_id, name, description, price_kopecks):
        self._actor(actor_id, {"technician", "admin"})
        return self._add(
            ServiceType(
                name=clean_text(name, "Название услуги", 3, 120),
                description=clean_text(description, "Описание услуги", 5, 2000),
                price_kopecks=money(price_kopecks),
            )
        )

    def get_service(self, actor_id, service_id):
        self._actor(actor_id)
        return self._get(ServiceType, service_id)

    def list_services(self, actor_id, *, include_inactive=False, limit=50, offset=0):
        actor = self._actor(actor_id)
        self._page(limit, offset)
        if include_inactive and actor.role == "client":
            raise PermissionDenied("Неактивные услуги доступны персоналу.")
        query = select(ServiceType).order_by(ServiceType.id)
        if not include_inactive:
            query = query.where(ServiceType.is_active.is_(True))
        return list(self.session.scalars(query.limit(limit).offset(offset)))

    def update_service(
        self,
        actor_id,
        service_id,
        *,
        name=None,
        description=None,
        price_kopecks=None,
        is_active=None,
    ):
        self._actor(actor_id, {"technician", "admin"})
        service = self._get(ServiceType, service_id, lock=True)
        changes = {}
        if name is not None:
            changes["name"] = clean_text(name, "Название услуги", 3, 120)
        if description is not None:
            changes["description"] = clean_text(description, "Описание услуги", 5, 2000)
        if price_kopecks is not None:
            changes["price_kopecks"] = money(price_kopecks)
        if is_active is not None:
            if type(is_active) is not bool:
                raise ValidationError("is_active должен быть булевым значением.")
            changes["is_active"] = is_active
        if any(getattr(service, field) != value for field, value in changes.items()):
            changes["version"] = service.version + 1
        for field, value in changes.items():
            setattr(service, field, value)
        self.session.flush()
        return service

    def delete_service(self, actor_id, service_id):
        """Логическое удаление: старые заявки сохраняют услугу и снимок цены."""
        return self.update_service(actor_id, service_id, is_active=False)

    def _services(self, service_ids, *, lock=False):
        ids = tuple(service_ids)
        if not ids or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
            raise ValidationError("Нужен непустой список уникальных положительных ID услуг.")
        query = select(ServiceType).where(ServiceType.id.in_(ids)).order_by(ServiceType.id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        services = list(self.session.scalars(query))
        if len(services) != len(ids):
            raise NotFoundError("Некоторые услуги не найдены.")
        if any(not item.is_active for item in services):
            raise ConflictError("Неактивные услуги нельзя добавлять в заявку.")
        return services

    def calculate_estimate(self, actor_id, service_ids):
        self._actor(actor_id)
        return Estimate(
            tuple(
                EstimateLine(item.id, item.price_kopecks, item.version)
                for item in self._services(service_ids)
            )
        )

    def _validate_estimate(self, estimate):
        if not isinstance(estimate, Estimate) or any(
            not isinstance(line, EstimateLine) for line in estimate.lines
        ):
            raise ValidationError("Требуется расчёт Estimate.")
        services = self._services((line.service_id for line in estimate.lines), lock=True)
        by_id = {line.service_id: line for line in estimate.lines}
        for item in services:
            line = by_id[item.id]
            if (
                type(line.version) is not int
                or type(line.price_kopecks) is not int
                or (line.version, line.price_kopecks) != (item.version, item.price_kopecks)
            ):
                raise ConflictError("Расчёт устарел или изменён. Повторите расчёт стоимости.")
        return services

    def create_order(self, actor_id, device_id, problem_description, estimate):
        device = self._get(Device, device_id, lock=True)
        self._owner(actor_id, device)
        description = clean_text(problem_description, "Неисправность", 10, 3000)
        if self.session.scalar(
            select(
                exists().where(
                    RepairOrder.device_id == device_id,
                    RepairOrder.status.in_(ACTIVE_STATUSES),
                )
            )
        ):
            raise ConflictError("Для устройства уже существует активная заявка.")
        services = self._validate_estimate(estimate)
        order = self._add(RepairOrder(device_id=device_id, problem_description=description))
        for item in services:
            self.session.add(
                OrderService(
                    order_id=order.id,
                    service_id=item.id,
                    price_kopecks_snapshot=item.price_kopecks,
                )
            )
        self.session.add(OrderStatusHistory(order_id=order.id, actor_id=actor_id, to_status="new"))
        self.session.flush()
        return self.get_order(actor_id, order.id)

    def get_order(self, actor_id, order_id, *, lock=False):
        actor = self._actor(actor_id)
        query = (
            select(RepairOrder)
            .where(RepairOrder.id == order_id)
            .options(
                selectinload(RepairOrder.device),
                selectinload(RepairOrder.services).selectinload(OrderService.service),
                selectinload(RepairOrder.history),
            )
            .execution_options(populate_existing=True)
        )
        if lock:
            query = query.with_for_update()
        order = self.session.scalar(query)
        if order is None:
            raise NotFoundError(f"Заявка #{order_id} не найдена.")
        if actor.role == "client" and order.device.owner_id != actor_id:
            raise PermissionDenied("Заявка принадлежит другому клиенту.")
        return order

    def list_orders(self, actor_id, *, status=None, limit=50, offset=0):
        actor = self._actor(actor_id)
        self._page(limit, offset)
        query = (
            select(RepairOrder)
            .join(Device)
            .options(selectinload(RepairOrder.services), selectinload(RepairOrder.device))
            .order_by(RepairOrder.created_at.desc(), RepairOrder.id.desc())
        )
        if actor.role == "client":
            query = query.where(Device.owner_id == actor.id)
        if status is not None:
            if status not in TRANSITIONS:
                raise ValidationError("Неизвестный статус.")
            query = query.where(RepairOrder.status == status)
        return list(self.session.scalars(query.limit(limit).offset(offset)))

    def update_order(self, actor_id, order_id, problem_description):
        order = self.get_order(actor_id, order_id, lock=True)
        self._owner(actor_id, order.device)
        if order.status != "new":
            raise ConflictError("Редактировать описание можно только у новой заявки.")
        order.problem_description = clean_text(problem_description, "Неисправность", 10, 3000)
        self._touch(order)
        self.session.flush()
        return order

    def replace_order_services(self, actor_id, order_id, estimate):
        self._actor(actor_id, {"technician"})
        order = self.get_order(actor_id, order_id, lock=True)
        if order.status != "diagnostics":
            raise ConflictError("Уточнять услуги можно только во время диагностики.")
        services = self._validate_estimate(estimate)
        self.session.execute(delete(OrderService).where(OrderService.order_id == order.id))
        # Сброс коллекции исключает конфликт ORM identity map при повторном ID.
        self.session.expire(order, ["services"])
        for item in services:
            self.session.add(
                OrderService(
                    order_id=order.id,
                    service_id=item.id,
                    price_kopecks_snapshot=item.price_kopecks,
                )
            )
        self._touch(order)
        self.session.flush()
        return self.get_order(actor_id, order_id)

    def change_status(self, actor_id, order_id, to_status, comment=None):
        actor = self._actor(actor_id)
        order = self.get_order(actor_id, order_id, lock=True)
        if actor.role == "client":
            if order.status != "new" or to_status != "cancelled":
                raise PermissionDenied("Клиент может только отменить свою новую заявку.")
        elif actor.role != "technician":
            raise PermissionDenied("Статусы ремонта меняет мастер.")
        if to_status not in TRANSITIONS[order.status]:
            raise ConflictError(f"Переход {order.status} → {to_status} запрещён.")
        if comment is not None:
            comment = clean_text(comment, "Комментарий", 0, 1000)
        previous = order.status
        order.status = to_status
        self._touch(order)
        self.session.add(
            OrderStatusHistory(
                order_id=order.id,
                actor_id=actor_id,
                from_status=previous,
                to_status=to_status,
                comment=comment,
            )
        )
        self.session.flush()
        return self.get_order(actor_id, order_id)

    def delete_order(self, actor_id, order_id, comment=None):
        """Логическое удаление заявки посредством разрешённой отмены."""
        return self.change_status(actor_id, order_id, "cancelled", comment)

    def get_history(self, actor_id, order_id):
        return self.get_order(actor_id, order_id).history
