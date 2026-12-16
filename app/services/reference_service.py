from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from pathlib import Path
import re
from difflib import SequenceMatcher
from types import SimpleNamespace

from sqlalchemy import and_, bindparam, func, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.database import CounterpartyIdentifierGuard

UPLOADS_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
LOGOS_DIR = UPLOADS_DIR / "logos"
OBJECT_MEDIA_DIR = UPLOADS_DIR / "object_media"

from app.services.counterparty_quality import counterparty_quality
from app.models.counterparty_check import CounterpartyCheckDB
from app.models.reference import (
    BankAccountDB,
    ContractDB,
    CounterpartyAdditionalDB,
    CounterpartyDB,
    CounterpartyDetailsDraftDB,
    CounterpartyTaxSettingDB,
    DetailsIPDB,
    DetailsLLCDB,
    DetailsPhysDB,
    EmployeeDB,
    InternalEmployeeDB,
    ObjectLevelDB,
    ObjectDB,
    ObjectMediaDB,
    ObjectPositionDB,
    PersonDB,
    PositionDB,
    WorkTypeDB,
)
from app.schemas import (
    BankAccountCreate,
    BankAccountUpdate,
    ContractCreate,
    ContractUpdate,
    CounterpartyAdditionalCreate,
    CounterpartyAdditionalUpdate,
    CounterpartyCreate,
    DetailsIPUpdate,
    DetailsIPCreate,
    DetailsLLCCreate,
    DetailsLLCUpdate,
    DetailsPhysCreate,
    DetailsPhysUpdate,
    EmployeeCreate,
    EmployeeUpdate,
    ObjectLevelCreate,
    ObjectLevelUpdate,
    ObjectCreate,
    ObjectUpdate,
    ObjectPositionCreate,
    ObjectPositionUpdate,
    PersonCreate,
    PersonUpdate,
    PositionCreate,
    PositionUpdate,
    TaxSettingCreate,
    TaxSettingUpdate,
    WorkTypeUpdate,
    WorkTypeCreate,
)


TAX_SYSTEMS = {
    "OSN": "ОСН",
    "USN_INCOME": "УСН Доходы",
    "USN_INCOME_EXPENSE": "УСН Доходы - Расходы",
    "AUSN_INCOME": "АУСН Доходы",
    "AUSN_INCOME_EXPENSE": "АУСН Доходы - Расходы",
    "PSN": "ПСН",
    "NPD": "НПД",
    "ESHN": "ЕСХН",
}
VAT_RATES = {0, 5, 7, 10, 22}
IDENTIFIER_WHITESPACE = tuple(chr(code) for code in (
    *range(9, 14), *range(28, 33), 0x85, 0xA0, 0x1680,
    *range(0x2000, 0x200B), 0x2028, 0x2029, 0x202F, 0x205F, 0x3000,
))


class DuplicateCompanyError(ValueError):
    pass


def _full_name(person: PersonDB) -> str:
    parts = [person.last_naem, person.name, person.middle_name]
    return " ".join(part for part in parts if part)


class ReferenceService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _validate_manager_id(self, manager_id: str | None):
        if manager_id is None:
            return
        exists = self.db.query(EmployeeDB.id).filter(EmployeeDB.id == manager_id).first()
        if not exists:
            raise ValueError("manager_id не найден в таблице employees")

    def _validate_work_type_id(self, work_type_id: str | None):
        if work_type_id is None:
            return
        exists = self.db.query(WorkTypeDB.id).filter(WorkTypeDB.id == work_type_id).first()
        if not exists:
            raise ValueError("work_type_id не найден в таблице work_types")

    def _validate_customer_id(self, customer_id: str | None):
        if customer_id is None:
            return
        exists = self.db.query(CounterpartyDB.id).filter(CounterpartyDB.id == customer_id).first()
        if not exists:
            raise ValueError("customer_id не найден в таблице counterparties")

    def _person_contact(self, person: PersonDB | None):
        if not person:
            return None
        return {
            "id": person.id,
            "name": person.name,
            "last_name": person.last_naem,
            "middle_name": person.middle_name,
            "phone": person.phone_personal,
            "email": person.email_personal,
        }

    def _get_customer_info(self, customer_id: str | None):
        if not customer_id:
            return None
        counterparty = (
            self.db.query(CounterpartyDB).filter(CounterpartyDB.id == customer_id).first()
        )
        if not counterparty:
            return None

        info = {
            "id": counterparty.id,
            "type": counterparty.type,
            "name": counterparty.short_name or counterparty.full_name,
            "full_name": counterparty.full_name,
            "contact": None,
        }

        if counterparty.type == "IP":
            details = (
                self.db.query(DetailsIPDB)
                .filter(DetailsIPDB.counterparty_id == customer_id)
                .first()
            )
            if details:
                info["inn"] = details.inn
                person = (
                    self.db.query(PersonDB).filter(PersonDB.id == details.person_id).first()
                )
                info["contact"] = self._person_contact(person)
        elif counterparty.type == "LLC":
            details = (
                self.db.query(DetailsLLCDB)
                .filter(DetailsLLCDB.counterparties_id == customer_id)
                .first()
            )
            if details:
                info["inn"] = details.inn
                info["kpp"] = details.kpp
                person = (
                    self.db.query(PersonDB)
                    .filter(PersonDB.id == details.director_person_id)
                    .first()
                )
                info["contact"] = self._person_contact(person)
        elif counterparty.type == "PHYSIC":
            details = (
                self.db.query(DetailsPhysDB)
                .filter(DetailsPhysDB.counterparty_id == customer_id)
                .first()
            )
            if details:
                info["inn"] = details.inn
                person = (
                    self.db.query(PersonDB).filter(PersonDB.id == details.person_id).first()
                )
                info["contact"] = self._person_contact(person)

        return info

    def _validate_employee_refs(
        self,
        counterparty_id: str | None = None,
        person_id: str | None = None,
    ):
        if counterparty_id is not None:
            exists = (
                self.db.query(CounterpartyDB.id)
                .filter(CounterpartyDB.id == counterparty_id)
                .first()
            )
            if not exists:
                raise ValueError("counterparty_id не найден в таблице counterparties")

        if person_id is not None:
            exists = self.db.query(PersonDB.id).filter(PersonDB.id == person_id).first()
            if not exists:
                raise ValueError("person_id не найден в таблице persons")

    def _apply_patch_values(self, instance, data: dict, required_fields: set[str] | None = None):
        required_fields = required_fields or set()
        for field, value in data.items():
            if value is None and field in required_fields:
                continue
            setattr(instance, field, value)

    def _load_object_settings_templates(self, supply_db: Session):
        rows = supply_db.execute(
            text(
                """
                SELECT user_id, department_id, `role`
                FROM object_settings_template
                """
            )
        ).fetchall()
        return [
            {
                "user_id": row.user_id,
                "department_id": row.department_id,
                "role": row.role,
            }
            for row in rows
        ]

    def _create_object_settings(self, supply_db: Session, object_id: str):
        templates = self._load_object_settings_templates(supply_db)
        if not templates:
            return

        supply_db.execute(
            text(
                """
                INSERT INTO object_settings (object_id, user_id, department_id, `role`)
                VALUES (:object_id, :user_id, :department_id, :role)
                """
            ),
            [
                {
                    "object_id": object_id,
                    "user_id": row["user_id"],
                    "department_id": row["department_id"],
                    "role": row["role"],
                }
                for row in templates
            ],
        )

    def _load_object_settings(self, supply_db: Session, object_id: str):
        rows = supply_db.execute(
            text(
                """
                SELECT user_id, department_id, `role`
                FROM object_settings
                WHERE object_id = :object_id
                """
            ),
            {"object_id": object_id},
        ).mappings().all()
        return [dict(row) for row in rows]

    def _delete_object_settings(self, supply_db: Session, object_id: str):
        supply_db.execute(
            text(
                """
                DELETE FROM object_settings
                WHERE object_id = :object_id
                """
            ),
            {"object_id": object_id},
        )

    def _restore_object_settings(self, supply_db: Session, object_id: str, settings: list[dict]):
        if not settings:
            return

        supply_db.execute(
            text(
                """
                INSERT INTO object_settings (object_id, user_id, department_id, `role`)
                VALUES (:object_id, :user_id, :department_id, :role)
                """
            ),
            [
                {
                    "object_id": object_id,
                    "user_id": row["user_id"],
                    "department_id": row["department_id"],
                    "role": row["role"],
                }
                for row in settings
            ],
        )

    def _employee_payload(self, employee: EmployeeDB, person: PersonDB, counterparty: CounterpartyDB):
        return {
            "id": employee.id,
            "counterparty_id": counterparty.id,
            "counterparty_name": counterparty.short_name,
            "person_id": person.id,
            "name": person.name,
            "last_name": person.last_naem,
            "middle_name": person.middle_name,
            "full_name": _full_name(person),
            "phone_personal": person.phone_personal,
            "email_personal": person.email_personal,
            "position": employee.position,
            "role": employee.role_type,
            "phone_work": employee.phone_work,
            "phone_extra": employee.phone_extra,
            "email_work": employee.email_work,
            "email_extra": employee.email_extra,
            "comment": employee.comment,
        }

    def _normalize_text(self, value: str | None) -> str:
        if not value:
            return ""
        text_value = value.casefold().replace("ё", "е")
        text_value = re.sub(r"[^0-9a-zа-я]+", " ", text_value)
        return re.sub(r"\s+", " ", text_value).strip()

    def _normalize_phone_digits(self, value: str | None) -> str:
        if not value:
            return ""
        return re.sub(r"\D+", "", value)

    def _phone_aliases(self, digits: str) -> set[str]:
        aliases = {digits}
        if len(digits) == 11 and digits.startswith(("7", "8")):
            aliases.add(("8" if digits[0] == "7" else "7") + digits[1:])
            aliases.add(digits[-10:])
        elif len(digits) == 10:
            aliases.add("7" + digits)
            aliases.add("8" + digits)
        return {alias for alias in aliases if alias}

    def _token_matches(self, haystack_text: str, token: str) -> bool:
        if token in haystack_text:
            return True
        if len(token) < 4:
            return False
        haystack_words = haystack_text.split()
        return any(SequenceMatcher(None, token, word).ratio() >= 0.82 for word in haystack_words)

    def _employee_matches_search(self, employee_payload: dict, search: str | None) -> bool:
        if not search:
            return True

        normalized_search = self._normalize_text(search)
        search_tokens = [token for token in normalized_search.split() if token]
        search_digits = self._normalize_phone_digits(search)

        haystack_text = self._normalize_text(
            " ".join(
                str(value or "")
                for value in [
                    employee_payload.get("name"),
                    employee_payload.get("last_name"),
                    employee_payload.get("middle_name"),
                    employee_payload.get("full_name"),
                    employee_payload.get("position"),
                    employee_payload.get("role"),
                    employee_payload.get("phone_personal"),
                    employee_payload.get("phone_work"),
                    employee_payload.get("phone_extra"),
                    employee_payload.get("email_personal"),
                    employee_payload.get("email_work"),
                    employee_payload.get("email_extra"),
                    employee_payload.get("comment"),
                    employee_payload.get("counterparty_name"),
                ]
            )
        )

        if search_tokens and not all(self._token_matches(haystack_text, token) for token in search_tokens):
            return False

        if search_digits:
            haystack_digits = self._normalize_phone_digits(
                " ".join(
                    str(value or "")
                    for value in [
                        employee_payload.get("phone_personal"),
                        employee_payload.get("phone_work"),
                        employee_payload.get("phone_extra"),
                    ]
                )
            )
            search_aliases = self._phone_aliases(search_digits)
            haystack_aliases = self._phone_aliases(haystack_digits)
            if not any(alias in haystack_digits for alias in search_aliases) and not any(
                alias in search_digits for alias in haystack_aliases
            ):
                return False

        return True

    def list_objects(self):
        rows = (
            self.db.query(ObjectDB, EmployeeDB, PersonDB)
            .outerjoin(EmployeeDB, ObjectDB.manager_id == EmployeeDB.id)
            .outerjoin(PersonDB, EmployeeDB.person_id == PersonDB.id)
            .order_by(ObjectDB.created_at.desc())
            .all()
        )
        work_type_names = {wt.id: wt.name for wt in self.db.query(WorkTypeDB).all()}
        result = []
        for obj, employee, person in rows:
            manager = None
            if employee and person:
                manager = {
                    "id": employee.id,
                    "name": person.name,
                    "last_name": person.last_naem,
                    "position": employee.position,
                }
            result.append(
                {
                    "id": obj.id,
                    "short_name": obj.short_name,
                    "full_name": obj.full_name,
                    "address": obj.address,
                    "is_active": bool(obj.is_active),
                    "manager": manager,
                    "work_type_id": obj.work_type_id,
                    "work_type_name": work_type_names.get(obj.work_type_id),
                    "customer_id": obj.customer_id,
                    "customer": self._get_customer_info(obj.customer_id),
                    "created_at": obj.created_at,
                    "updated_at": obj.updated_at,
                }
            )
        return result

    def get_object(self, object_id: str):
        row = (
            self.db.query(ObjectDB, EmployeeDB, PersonDB)
            .outerjoin(EmployeeDB, ObjectDB.manager_id == EmployeeDB.id)
            .outerjoin(PersonDB, EmployeeDB.person_id == PersonDB.id)
            .filter(ObjectDB.id == object_id)
            .first()
        )
        if not row:
            return None
        obj, employee, person = row
        manager = None
        if employee and person:
            manager = {
                "id": employee.id,
                "name": person.name,
                "last_name": person.last_naem,
                "position": employee.position,
            }
        return {
            "id": obj.id,
            "short_name": obj.short_name,
            "full_name": obj.full_name,
            "address": obj.address,
            "is_active": bool(obj.is_active),
            "manager": manager,
            "work_type_id": obj.work_type_id,
            "work_type_name": self._work_type_name(obj.work_type_id),
            "customer_id": obj.customer_id,
            "customer": self._get_customer_info(obj.customer_id),
            "created_at": obj.created_at,
            "updated_at": obj.updated_at,
        }

    def list_object_levels(self, object_id: str):
        rows = (
            self.db.query(ObjectLevelDB, ContractDB, WorkTypeDB)
            .outerjoin(ContractDB, ObjectLevelDB.contract_id == ContractDB.id)
            .outerjoin(WorkTypeDB, ObjectLevelDB.work_type == WorkTypeDB.id)
            .filter(ObjectLevelDB.object_id == object_id)
            .order_by(ObjectLevelDB.level_number, ObjectLevelDB.created_at)
            .all()
        )
        return [
            {
                "id": level.id,
                "object_id": level.object_id,
                "name": level.name,
                "level_type": level.level_type,
                "level_number": level.level_number,
                "is_active": bool(level.is_active),
                "work_type_id": level.work_type,
                "work_type_name": work_type.name if work_type else None,
                "contract_id": level.contract_id,
                "contract_name": contract.name if contract else None,
                "parent_id": level.parent_id,
                "created_at": level.created_at,
            }
            for level, contract, work_type in rows
        ]

    def get_object_structure(self, object_id: str):
        obj = self.get_object(object_id)
        if not obj:
            return None

        levels = self.list_object_levels(object_id)
        nodes = {}
        for item in levels:
            node = dict(item)
            node["children"] = []
            nodes[item["id"]] = node

        roots = []
        for node in nodes.values():
            parent_id = node.get("parent_id")
            parent = nodes.get(parent_id) if parent_id else None
            if parent:
                parent["children"].append(node)
            else:
                roots.append(node)

        return {
            "id": obj["id"],
            "short_name": obj["short_name"],
            "full_name": obj["full_name"],
            "address": obj["address"],
            "is_active": obj["is_active"],
            "manager": obj["manager"],
            "created_at": obj["created_at"],
            "updated_at": obj["updated_at"],
            "children": roots,
        }

    def get_object_level(self, level_id: str):
        ParentLevel = aliased(ObjectLevelDB)
        row = (
            self.db.query(ObjectLevelDB, ObjectDB, ContractDB, WorkTypeDB, ParentLevel)
            .join(ObjectDB, ObjectLevelDB.object_id == ObjectDB.id)
            .outerjoin(ContractDB, ObjectLevelDB.contract_id == ContractDB.id)
            .outerjoin(WorkTypeDB, ObjectLevelDB.work_type == WorkTypeDB.id)
            .outerjoin(ParentLevel, ObjectLevelDB.parent_id == ParentLevel.id)
            .filter(ObjectLevelDB.id == level_id)
            .first()
        )
        if not row:
            return None

        level, obj, contract, work_type, parent = row
        children_rows = (
            self.db.query(ObjectLevelDB, ContractDB, WorkTypeDB)
            .outerjoin(ContractDB, ObjectLevelDB.contract_id == ContractDB.id)
            .outerjoin(WorkTypeDB, ObjectLevelDB.work_type == WorkTypeDB.id)
            .filter(ObjectLevelDB.parent_id == level.id)
            .order_by(ObjectLevelDB.level_number, ObjectLevelDB.created_at)
            .all()
        )

        return {
            "id": level.id,
            "object": {
                "id": obj.id,
                "short_name": obj.short_name,
                "full_name": obj.full_name,
                "address": obj.address,
                "is_active": bool(obj.is_active),
                "created_at": obj.created_at,
                "updated_at": obj.updated_at,
            },
            "level": {
                "object_id": level.object_id,
                "name": level.name,
                "level_type": level.level_type,
                "level_number": level.level_number,
                "is_active": bool(level.is_active),
                "work_type_id": level.work_type,
                "work_type_name": work_type.name if work_type else None,
                "contract_id": level.contract_id,
                "contract_name": contract.name if contract else None,
                "parent_id": level.parent_id,
                "parent_name": parent.name if parent else None,
                "created_at": level.created_at,
            },
            "children": [
                {
                    "id": child.id,
                    "object_id": child.object_id,
                    "name": child.name,
                    "level_type": child.level_type,
                    "level_number": child.level_number,
                    "is_active": bool(child.is_active),
                    "work_type_id": child.work_type,
                    "work_type_name": child_work_type.name if child_work_type else None,
                    "contract_id": child.contract_id,
                    "contract_name": child_contract.name if child_contract else None,
                    "parent_id": child.parent_id,
                    "created_at": child.created_at,
                }
                for child, child_contract, child_work_type in children_rows
            ],
        }

    def _latest_risk(self, counterparty_ids: list[str]) -> dict[str, tuple[str | None, datetime]]:
        """Уровень риска из последней успешной проверки: id -> (risk_level, checked_at)."""
        if not counterparty_ids:
            return {}
        rows = (
            self.db.query(CounterpartyCheckDB)
            .filter(
                CounterpartyCheckDB.counterparty_id.in_(counterparty_ids),
                CounterpartyCheckDB.status != "error",
            )
            .order_by(CounterpartyCheckDB.checked_at.asc())
            .all()
        )
        return {row.counterparty_id: (row.risk_level, row.checked_at) for row in rows}

    def _risk_fields(self, counterparty_id: str) -> dict:
        level, checked_at = self._latest_risk([counterparty_id]).get(counterparty_id, (None, None))
        return {"risk_level": level, "risk_checked_at": checked_at}

    def _draft_details(self, counterparty_id: str, kind: str, model):
        draft = self.db.get(CounterpartyDetailsDraftDB, (counterparty_id, kind))
        if not draft:
            return None
        values = {column.name: None for column in model.__table__.columns}
        values.update(draft.data or {})
        return SimpleNamespace(**values)

    def list_counterparties(self, counterparty_type: str | None, is_internal: bool | None):
        query = self.db.query(CounterpartyDB)
        if counterparty_type:
            query = query.filter(CounterpartyDB.type == counterparty_type)
        if is_internal is not None:
            query = query.filter(CounterpartyDB.is_internal == is_internal)
        counterparties = query.all()
        risk_by_id = self._latest_risk([cp.id for cp in counterparties])
        quality_by_id = counterparty_quality(self.db) if counterparties else {}
        inn_by_id: dict[str, str | None] = {}
        if counterparties:
            ids = [cp.id for cp in counterparties]
            types_by_id = {cp.id: cp.type for cp in counterparties}
            for kind, model, id_column in (
                ("LLC", DetailsLLCDB, DetailsLLCDB.counterparties_id),
                ("IP", DetailsIPDB, DetailsIPDB.counterparty_id),
                ("PHYSIC", DetailsPhysDB, DetailsPhysDB.counterparty_id),
            ):
                for counterparty_id, inn in (
                    self.db.query(id_column, model.inn).filter(id_column.in_(ids)).all()
                ):
                    if types_by_id[counterparty_id] == kind:
                        inn_by_id.setdefault(counterparty_id, inn)
            for draft in self.db.query(CounterpartyDetailsDraftDB).filter(
                CounterpartyDetailsDraftDB.counterparty_id.in_(ids)
            ).all():
                if types_by_id[draft.counterparty_id] == draft.type:
                    inn_by_id.setdefault(draft.counterparty_id, (draft.data or {}).get("inn"))
        return [
            {
                "id": cp.id,
                **quality_by_id[cp.id],
                "type": cp.type,
                "short_name": cp.short_name,
                "full_name": cp.full_name,
                "inn": inn_by_id.get(cp.id),
                "is_internal": bool(cp.is_internal),
                "contract_prefix": cp.contract_prefix,
                "logo_url": cp.logo_url,
                "risk_level": risk_by_id.get(cp.id, (None, None))[0],
                "risk_checked_at": risk_by_id.get(cp.id, (None, None))[1],
                "created_at": cp.created_at,
            }
            for cp in counterparties
        ]

    def get_counterparty_llc(self, counterparty_id: str):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id, CounterpartyDB.type == "LLC")
            .first()
        )
        if not counterparty:
            return None

        details = (
            self.db.query(DetailsLLCDB)
            .filter(DetailsLLCDB.counterparties_id == counterparty_id)
            .first()
        )
        if not details:
            details = self._draft_details(counterparty_id, "LLC", DetailsLLCDB)
            if not details:
                return None

        additional = (
            self.db.query(CounterpartyAdditionalDB.additional_okved)
            .filter(CounterpartyAdditionalDB.counterparty_id == counterparty_id)
            .all()
        )
        additional_okved = [row[0] for row in additional]

        director_person = (
            self.db.query(PersonDB)
            .filter(PersonDB.id == details.director_person_id)
            .first()
        )
        director_employee = (
            self.db.query(EmployeeDB)
            .filter(
                EmployeeDB.person_id == details.director_person_id,
                EmployeeDB.counterparty_id == counterparty_id,
            )
            .first()
        )

        director = None
        if director_person:
            director = {
                "id": director_person.id,
                "name": director_person.name,
                "last_name": director_person.last_naem,
                "middle_name": director_person.middle_name,
                "position": director_employee.position if director_employee else None,
                "phone": director_employee.phone_work if director_employee else director_person.phone_personal,
                "email": director_employee.email_work if director_employee else director_person.email_personal,
            }

        bank_accounts = (
            self.db.query(BankAccountDB)
            .filter(BankAccountDB.counterparty_id == counterparty_id)
            .all()
        )

        return {
            "id": counterparty.id,
            "basic_info": {
                "short_name": counterparty.short_name,
                "full_name": counterparty.full_name,
                "is_internal": bool(counterparty.is_internal),
                "contract_prefix": counterparty.contract_prefix,
                "logo_url": counterparty.logo_url,
                **self._risk_fields(counterparty.id),
            },
            "details": {
                "inn": details.inn,
                "kpp": details.kpp,
                "ogrn": details.ogrn,
                "okpo": details.okpo,
                "okogu": details.okogu,
                "okato": details.okato,
                "oktmo": details.oktmo,
                "okfs": details.okfs,
                "okopf": details.okopf,
                "okved": details.okved,
                "tax_system": details.tax_system,
                "legal_address": details.legal_address,
                "actual_address": details.actual_address,
                "postal_address": details.postal_address,
                "date_register": details.date_register,
            },
            "additional_okved": additional_okved,
            "director": director,
            "bank_accounts": [
                {
                    "id": ba.id,
                    "bank_name": ba.bank_name,
                    "bik": ba.bik,
                    "account_number": ba.account_number,
                    "account_name": ba.account_name,
                    "is_main": bool(ba.is_main),
                    "is_treasury": bool(ba.is_treasury),
                    "correspondent_account": ba.correspondent_account,
                }
                for ba in bank_accounts
            ],
        }

    def get_counterparty_ip(self, counterparty_id: str):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id, CounterpartyDB.type == "IP")
            .first()
        )
        if not counterparty:
            return None

        details = (
            self.db.query(DetailsIPDB)
            .filter(DetailsIPDB.counterparty_id == counterparty_id)
            .first()
        )
        if not details:
            details = self._draft_details(counterparty_id, "IP", DetailsIPDB)
            if not details:
                return None

        additional = (
            self.db.query(CounterpartyAdditionalDB.additional_okved)
            .filter(CounterpartyAdditionalDB.counterparty_id == counterparty_id)
            .all()
        )
        additional_okved = [row[0] for row in additional]

        owner_person = (
            self.db.query(PersonDB).filter(PersonDB.id == details.person_id).first()
        )

        owner = None
        if owner_person:
            owner = {
                "id": owner_person.id,
                "name": owner_person.name,
                "last_name": owner_person.last_naem,
                "middle_name": owner_person.middle_name,
                "birth_date": owner_person.birth_date,
                "phone": owner_person.phone_personal,
                "email": owner_person.email_personal,
            }

        return {
            "id": counterparty.id,
            "basic_info": {
                "short_name": counterparty.short_name,
                "full_name": counterparty.full_name,
                "is_internal": bool(counterparty.is_internal),
                "contract_prefix": counterparty.contract_prefix,
                "logo_url": counterparty.logo_url,
                **self._risk_fields(counterparty.id),
            },
            "details": {
                "inn": details.inn,
                "ogrnip": details.ogrnip,
                "okpo": details.okpo,
                "okved": details.okved,
                "okopf": details.okopf,
                "okfs": details.okfs,
                "okogu": details.okogu,
                "okato": details.okato,
                "oktmo": details.oktmo,
                "date_register": details.date_register,
                "legal_address": details.legal_address,
                "actual_address": details.actual_address,
                "postal_address": details.postal_address,
            },
            "additional_okved": additional_okved,
            "owner": owner,
        }

    def get_counterparty_phys(self, counterparty_id: str):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id, CounterpartyDB.type == "PHYSIC")
            .first()
        )
        if not counterparty:
            return None

        details = (
            self.db.query(DetailsPhysDB)
            .filter(DetailsPhysDB.counterparty_id == counterparty_id)
            .first()
        )
        if not details:
            details = self._draft_details(counterparty_id, "PHYSIC", DetailsPhysDB)
            if not details:
                return None

        person = self.db.query(PersonDB).filter(PersonDB.id == details.person_id).first()

        employee = (
            self.db.query(EmployeeDB)
            .filter(
                EmployeeDB.counterparty_id == counterparty_id,
                EmployeeDB.person_id == details.person_id,
            )
            .first()
        )

        return {
            "id": counterparty.id,
            "basic_info": {
                "short_name": counterparty.short_name,
                "full_name": counterparty.full_name,
                "is_internal": bool(counterparty.is_internal),
                "logo_url": counterparty.logo_url,
            },
            "personal_data": {
                "name": person.name if person else None,
                "last_name": person.last_naem if person else None,
                "middle_name": person.middle_name if person else None,
                "birth_date": person.birth_date if person else None,
                "phone": details.phone or (person.phone_personal if person else None),
                "email": details.email or (person.email_personal if person else None),
            },
            "passport": {
                "series": details.passport_series,
                "number": details.passport_number,
                "issued_by": details.passport_issued_by,
                "date_issued": details.passport_date_issued,
                "department_code": details.department_code,
            },
            "addresses": {
                "registration": details.address_registration,
                "living": details.address_living,
            },
            "employment": {
                "position": employee.position if employee else None,
                "phone_work": employee.phone_work if employee else None,
                "email_work": employee.email_work if employee else None,
            },
        }

    def list_persons(self, search: str | None):
        query = self.db.query(PersonDB)
        if search:
            pattern = f"%{search}%"
            query = query.filter(
                or_(
                    PersonDB.name.ilike(pattern),
                    PersonDB.last_naem.ilike(pattern),
                    PersonDB.middle_name.ilike(pattern),
                    PersonDB.phone_personal.ilike(pattern),
                    PersonDB.email_personal.ilike(pattern),
                )
            )
        persons = query.all()
        if not persons:
            return []

        person_ids = [person.id for person in persons]
        employees = (
            self.db.query(EmployeeDB, CounterpartyDB)
            .join(CounterpartyDB, EmployeeDB.counterparty_id == CounterpartyDB.id)
            .filter(EmployeeDB.person_id.in_(person_ids))
            .all()
        )
        employees_by_person: dict[str, list[dict]] = {pid: [] for pid in person_ids}
        for employee, counterparty in employees:
            employees_by_person[employee.person_id].append(
                {
                    "company_id": counterparty.id,
                    "company_name": counterparty.short_name,
                    "role": employee.role_type,
                    "position": employee.position,
                    "phone_work": employee.phone_work,
                    "phone_extra": employee.phone_extra,
                    "email_work": employee.email_work,
                    "email_extra": employee.email_extra,
                    "comment": employee.comment,
                }
            )

        result = []
        for person in persons:
            result.append(
                {
                    "id": person.id,
                    "user_id": person.user_id,
                    "name": person.name,
                    "last_name": person.last_naem,
                    "middle_name": person.middle_name,
                    "full_name": _full_name(person),
                    "phone": person.phone_personal,
                    "email": person.email_personal,
                    "birth_date": person.birth_date,
                    "companies": employees_by_person.get(person.id, []),
                }
            )
        return result

    def get_person(self, person_id: str):
        person = self.db.query(PersonDB).filter(PersonDB.id == person_id).first()
        if not person:
            return None

        employees = (
            self.db.query(EmployeeDB, CounterpartyDB)
            .join(CounterpartyDB, EmployeeDB.counterparty_id == CounterpartyDB.id)
            .filter(EmployeeDB.person_id == person_id)
            .all()
        )
        companies = [
            {
                "company_id": counterparty.id,
                "company_name": counterparty.short_name,
                "role": employee.role_type,
                "position": employee.position,
                "phone_work": employee.phone_work,
                "phone_extra": employee.phone_extra,
                "email_work": employee.email_work,
                "email_extra": employee.email_extra,
                "comment": employee.comment,
            }
            for employee, counterparty in employees
        ]

        return {
            "id": person.id,
            "user_id": person.user_id,
            "name": person.name,
            "last_name": person.last_naem,
            "middle_name": person.middle_name,
            "full_name": _full_name(person),
            "phone": person.phone_personal,
            "email": person.email_personal,
            "birth_date": person.birth_date,
            "companies": companies,
        }

    def list_bank_accounts(self, counterparty_id: str):
        accounts = (
            self.db.query(BankAccountDB)
            .filter(BankAccountDB.counterparty_id == counterparty_id)
            .all()
        )
        return [
            {
                "id": account.id,
                "bank_name": account.bank_name,
                "bik": account.bik,
                "correspondent_account": account.correspondent_account,
                "account_number": account.account_number,
                "account_name": account.account_name,
                "is_treasury": bool(account.is_treasury),
                "is_main": bool(account.is_main),
            }
            for account in accounts
        ]

    def search_counterparties(self, query_text: str):
        pattern = f"%{query_text}%"
        counterparties = (
            self.db.query(CounterpartyDB)
            .outerjoin(DetailsLLCDB, and_(CounterpartyDB.type == "LLC", DetailsLLCDB.counterparties_id == CounterpartyDB.id))
            .outerjoin(DetailsIPDB, and_(CounterpartyDB.type == "IP", DetailsIPDB.counterparty_id == CounterpartyDB.id))
            .outerjoin(DetailsPhysDB, and_(CounterpartyDB.type == "PHYSIC", DetailsPhysDB.counterparty_id == CounterpartyDB.id))
            .filter(
                or_(
                    CounterpartyDB.short_name.ilike(pattern),
                    CounterpartyDB.full_name.ilike(pattern),
                    DetailsLLCDB.inn.ilike(pattern),
                    DetailsLLCDB.ogrn.ilike(pattern),
                    DetailsIPDB.inn.ilike(pattern),
                    DetailsIPDB.ogrnip.ilike(pattern),
                    DetailsPhysDB.inn.ilike(pattern),
                )
            )
            .distinct()
            .all()
        )
        quality_by_id = counterparty_quality(self.db) if counterparties else {}
        return [
            {
                "id": cp.id,
                **quality_by_id[cp.id],
                "type": cp.type,
                "short_name": cp.short_name,
                "full_name": cp.full_name,
                "is_internal": bool(cp.is_internal),
                "contract_prefix": cp.contract_prefix,
                "logo_url": cp.logo_url,
                "created_at": cp.created_at,
            }
            for cp in counterparties
        ]

    def list_counterparty_employees(self, counterparty_id: str):
        rows = (
            self.db.query(EmployeeDB, PersonDB, CounterpartyDB)
            .join(PersonDB, EmployeeDB.person_id == PersonDB.id)
            .join(CounterpartyDB, EmployeeDB.counterparty_id == CounterpartyDB.id)
            .filter(EmployeeDB.counterparty_id == counterparty_id)
            .all()
        )
        return [self._employee_payload(employee, person, counterparty) for employee, person, counterparty in rows]

    def list_employees(self, search: str | None = None):
        rows = (
            self.db.query(EmployeeDB, PersonDB, CounterpartyDB)
            .join(PersonDB, EmployeeDB.person_id == PersonDB.id)
            .join(CounterpartyDB, EmployeeDB.counterparty_id == CounterpartyDB.id)
            .all()
        )
        employees = [self._employee_payload(employee, person, counterparty) for employee, person, counterparty in rows]
        return [employee for employee in employees if self._employee_matches_search(employee, search)]

    def list_employees_by_counterparty(self, counterparty_id: str, search: str | None = None):
        rows = (
            self.db.query(EmployeeDB, PersonDB, CounterpartyDB)
            .join(PersonDB, EmployeeDB.person_id == PersonDB.id)
            .join(CounterpartyDB, EmployeeDB.counterparty_id == CounterpartyDB.id)
            .filter(EmployeeDB.counterparty_id == counterparty_id)
            .all()
        )
        employees = [self._employee_payload(employee, person, counterparty) for employee, person, counterparty in rows]
        return [employee for employee in employees if self._employee_matches_search(employee, search)]

    def _work_type_name(self, work_type_id):
        if not work_type_id:
            return None
        wt = self.db.query(WorkTypeDB).filter(WorkTypeDB.id == work_type_id).first()
        return wt.name if wt else None

    def list_objects_by_employee(self, employee_id: str):
        objects = self.db.query(ObjectDB).filter(ObjectDB.manager_id == employee_id).all()
        return [
            {
                "id": obj.id,
                "short_name": obj.short_name,
                "full_name": obj.full_name,
                "address": obj.address,
                "is_active": bool(obj.is_active),
                "work_type_id": obj.work_type_id,
                "work_type_name": self._work_type_name(obj.work_type_id),
                "customer_id": obj.customer_id,
                "customer": self._get_customer_info(obj.customer_id),
                "created_at": obj.created_at,
                "updated_at": obj.updated_at,
            }
            for obj in objects
        ]

    def get_full_profile(self, counterparty_id: str):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id)
            .first()
        )
        if not counterparty:
            return None

        if counterparty.type == "LLC":
            return self.get_counterparty_llc(counterparty_id)
        if counterparty.type == "IP":
            return self.get_counterparty_ip(counterparty_id)
        if counterparty.type == "PHYSIC":
            return self.get_counterparty_phys(counterparty_id)
        return None

    def list_counterparty_summaries(self):
        counterparties = self.db.query(CounterpartyDB).all()
        if not counterparties:
            return []

        quality_by_id = counterparty_quality(self.db, counterparties)
        counterparty_ids = [cp.id for cp in counterparties]
        risk_by_id = self._latest_risk(counterparty_ids)

        llc_rows = (
            self.db.query(DetailsLLCDB)
            .filter(DetailsLLCDB.counterparties_id.in_(counterparty_ids))
            .all()
        )
        ip_rows = (
            self.db.query(DetailsIPDB)
            .filter(DetailsIPDB.counterparty_id.in_(counterparty_ids))
            .all()
        )
        phys_rows = (
            self.db.query(DetailsPhysDB)
            .filter(DetailsPhysDB.counterparty_id.in_(counterparty_ids))
            .all()
        )

        llc_by_id = {row.counterparties_id: row for row in llc_rows}
        ip_by_id = {row.counterparty_id: row for row in ip_rows}
        phys_by_id = {row.counterparty_id: row for row in phys_rows}

        for draft in self.db.query(CounterpartyDetailsDraftDB).filter(
            CounterpartyDetailsDraftDB.counterparty_id.in_(counterparty_ids)
        ).all():
            model, target = {
                "LLC": (DetailsLLCDB, llc_by_id), "IP": (DetailsIPDB, ip_by_id),
                "PHYSIC": (DetailsPhysDB, phys_by_id),
            }[draft.type]
            values = {column.name: None for column in model.__table__.columns}
            values.update(draft.data or {})
            target.setdefault(draft.counterparty_id, SimpleNamespace(**values))

        person_ids = set()
        for row in llc_rows:
            person_ids.add(row.director_person_id)
        for row in ip_rows:
            person_ids.add(row.person_id)
        for row in phys_rows:
            person_ids.add(row.person_id)

        persons = (
            self.db.query(PersonDB).filter(PersonDB.id.in_(person_ids)).all()
            if person_ids
            else []
        )
        persons_by_id = {person.id: person for person in persons}

        employees = (
            self.db.query(EmployeeDB)
            .filter(EmployeeDB.counterparty_id.in_(counterparty_ids))
            .all()
        )
        employees_by_counterparty: dict[str, list[EmployeeDB]] = {}
        for employee in employees:
            employees_by_counterparty.setdefault(employee.counterparty_id, []).append(employee)

        def pick_contact(counterparty_id: str, person_id: str | None):
            if not person_id:
                return None, None
            employee_list = employees_by_counterparty.get(counterparty_id, [])
            preferred = next(
                (emp for emp in employee_list if emp.person_id == person_id),
                None,
            )
            person = persons_by_id.get(person_id)
            phone = (
                preferred.phone_work
                if preferred and preferred.phone_work
                else person.phone_personal if person else None
            )
            email = (
                preferred.email_work
                if preferred and preferred.email_work
                else person.email_personal if person else None
            )
            return phone, email

        result = []
        for cp in counterparties:
            opf = {"LLC": "ООО", "IP": "ИП", "PHYSIC": "Физлицо"}.get(cp.type, cp.type)

            address = None
            inn = None
            ogrn = None
            kpp = None
            person_id = None

            if cp.type == "LLC":
                details = llc_by_id.get(cp.id)
                if details:
                    address = details.legal_address
                    inn = details.inn
                    ogrn = details.ogrn
                    kpp = details.kpp
                    person_id = details.director_person_id
            elif cp.type == "IP":
                details = ip_by_id.get(cp.id)
                if details:
                    address = details.legal_address
                    inn = details.inn
                    ogrn = details.ogrnip
                    person_id = details.person_id
            elif cp.type == "PHYSIC":
                details = phys_by_id.get(cp.id)
                if details:
                    address = details.address_registration
                    inn = details.inn
                    person_id = details.person_id

            phone, email = pick_contact(cp.id, person_id)
            if cp.type == "PHYSIC":
                details = phys_by_id.get(cp.id)
                if details:
                    phone = details.phone or phone
                    email = details.email or email
            inn_ogrn_kpp = "/".join(
                [inn or "-", ogrn or "-", kpp or "-"]
            )

            result.append(
                {
                    "id": cp.id,
                    **quality_by_id[cp.id],
                    "short_name": cp.short_name,
                    "full_name": cp.full_name,
                    "opf": opf,
                    "address": address,
                    "phone": phone,
                    "email": email,
                    "inn_ogrn_kpp": inn_ogrn_kpp,
                    "logo_url": cp.logo_url,
                    "risk_level": risk_by_id.get(cp.id, (None, None))[0],
                    "risk_checked_at": risk_by_id.get(cp.id, (None, None))[1],
                }
            )

        return result

    def create_object(self, payload: ObjectCreate, supply_db: Session):
        data = payload.model_dump(exclude_none=True)
        data.setdefault("id", str(uuid.uuid4()))
        data.setdefault("created_at", datetime.utcnow())
        self._validate_manager_id(data.get("manager_id"))
        self._validate_work_type_id(data.get("work_type_id"))
        self._validate_customer_id(data.get("customer_id"))
        obj = ObjectDB(**data)
        self.db.add(obj)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Некорректные данные объекта (проверьте внешние ключи)")

        try:
            self._create_object_settings(supply_db, obj.id)
            supply_db.commit()
        except IntegrityError:
            supply_db.rollback()
            self.db.delete(obj)
            self.db.commit()
            raise ValueError("Не удалось создать настройки объекта")

        self.db.refresh(obj)
        return self.get_object(obj.id)

    def update_object(self, object_id: str, payload: ObjectUpdate):
        obj = self.db.query(ObjectDB).filter(ObjectDB.id == object_id).first()
        if not obj:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return self.get_object(object_id)

        if "updated_at" not in data:
            data["updated_at"] = datetime.utcnow()

        self._validate_manager_id(data.get("manager_id"))
        self._validate_work_type_id(data.get("work_type_id"))
        self._validate_customer_id(data.get("customer_id"))

        for field, value in data.items():
            setattr(obj, field, value)

        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Некорректные данные объекта (проверьте внешние ключи)")
        self.db.refresh(obj)
        return self.get_object(object_id)

    def delete_object(self, object_id: str, supply_db: Session):
        obj = self.db.query(ObjectDB).filter(ObjectDB.id == object_id).first()
        if not obj:
            return None

        saved_settings = self._load_object_settings(supply_db, object_id)

        try:
            self._delete_object_settings(supply_db, object_id)
            supply_db.commit()
        except IntegrityError:
            supply_db.rollback()
            raise ValueError("Не удалось удалить настройки объекта")

        self.db.delete(obj)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            try:
                self._restore_object_settings(supply_db, object_id, saved_settings)
                supply_db.commit()
            except IntegrityError:
                supply_db.rollback()
            raise ValueError("Не удалось удалить объект")

        return {"deleted": True, "id": object_id}

    def create_counterparty(self, payload: CounterpartyCreate):
        data = payload.model_dump(exclude_none=True)
        data.setdefault("id", str(uuid.uuid4()))
        data.setdefault("created_at", datetime.utcnow())
        counterparty = CounterpartyDB(**data)
        self.db.add(counterparty)
        self.db.commit()
        self.db.refresh(counterparty)
        return {
            "id": counterparty.id,
            "type": counterparty.type,
            "short_name": counterparty.short_name,
            "full_name": counterparty.full_name,
            "is_internal": bool(counterparty.is_internal),
            "contract_prefix": counterparty.contract_prefix,
            "logo_url": counterparty.logo_url,
            "created_at": counterparty.created_at,
        }

    def change_counterparty_type(self, counterparty_id: str, payload):
        # Acquire the guard before the counterparty row to preserve lock ordering
        # with other paths that validate company identifiers.
        locked = self.db.query(CounterpartyIdentifierGuard).filter_by(id=1).update(
            {CounterpartyIdentifierGuard.id: 1}, synchronize_session=False
        )
        if locked != 1:
            raise RuntimeError("Блокировка проверки ИНН и КПП не инициализирована")
        counterparty = (self.db.query(CounterpartyDB)
                        .filter(CounterpartyDB.id == counterparty_id)
                        .with_for_update().first())
        if not counterparty:
            return None
        if counterparty.type == payload.type:
            if payload.details is not None and payload.details.model_dump(exclude_unset=True):
                raise ValueError("Тип не изменился; используйте редактирование реквизитов")
            return {"id": counterparty.id, "type": counterparty.type, "details_reused": True}

        model, id_column, id_field = {
            "LLC": (DetailsLLCDB, DetailsLLCDB.counterparties_id, "counterparties_id"),
            "IP": (DetailsIPDB, DetailsIPDB.counterparty_id, "counterparty_id"),
            "PHYSIC": (DetailsPhysDB, DetailsPhysDB.counterparty_id, "counterparty_id"),
        }[payload.type]
        existing = self.db.query(model).filter(id_column == counterparty_id).first()
        draft = self.db.get(CounterpartyDetailsDraftDB, (counterparty_id, payload.type))
        supplied = payload.details.model_dump(exclude_unset=True, mode="json") if payload.details else {}
        if (existing or draft) and supplied:
            raise ValueError("Реквизиты этого типа уже существуют; верните тип без поля details и отредактируйте их")
        if not existing and not draft:
            data = supplied
            provided_id = data.pop(id_field, None)
            if provided_id is not None and provided_id != counterparty_id:
                raise ValueError(f"{id_field} не совпадает с идентификатором контрагента")
            for key in ("short_name", "full_name", "is_internal", "contract_prefix"):
                if key in data:
                    self._apply_patch_values(counterparty, {key: data.pop(key)}, {"short_name", "full_name", "is_internal"})
            self._save_details_draft(counterparty_id, payload.type, data)
        counterparty.type = payload.type
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Не удалось сохранить реквизиты нового типа")
        return {"id": counterparty.id, "type": counterparty.type, "details_reused": bool(existing or draft)}

    def _save_details_draft(self, counterparty_id: str, kind: str, data: dict):
        model, create_schema, id_field, required = {
            "LLC": (DetailsLLCDB, DetailsLLCCreate, "counterparties_id", ("inn", "kpp", "ogrn", "legal_address", "actual_address", "postal_address", "director_person_id")),
            "IP": (DetailsIPDB, DetailsIPCreate, "counterparty_id", ("inn", "person_id")),
            "PHYSIC": (DetailsPhysDB, DetailsPhysCreate, "counterparty_id", ("person_id",)),
        }[kind]
        draft = self.db.get(CounterpartyDetailsDraftDB, (counterparty_id, kind))
        merged = {**((draft.data or {}) if draft else {}), **data}
        if kind == "LLC" and merged.get("inn") and merged.get("kpp"):
            merged["inn"], merged["kpp"] = self._check_company_identifiers(
                merged["inn"], merged["kpp"], exclude_draft_id=counterparty_id
            )
        if all(merged.get(field) and str(merged[field]).strip() for field in required):
            values = create_schema.model_validate({**merged, id_field: counterparty_id}).model_dump(exclude_none=True)
            self.db.add(model(**values))
            if draft:
                self.db.delete(draft)
        elif draft:
            draft.data = merged
        else:
            self.db.add(CounterpartyDetailsDraftDB(counterparty_id=counterparty_id, type=kind, data=merged))

    def _check_company_identifiers(self, inn: str, kpp: str, exclude_id: int | None = None, exclude_draft_id: str | None = None):
        inn = "".join(inn.split()) if inn else ""
        kpp = "".join(kpp.split()) if kpp else ""
        if not inn or not kpp:
            raise ValueError("ИНН и КПП должны быть заполнены")

        # Serialize identifier changes until commit, including across worker processes.
        # A locking read below sees the latest committed data even under MySQL's
        # default REPEATABLE READ isolation level.
        locked = self.db.query(CounterpartyIdentifierGuard).filter_by(id=1).update(
            {CounterpartyIdentifierGuard.id: 1}, synchronize_session=False
        )
        if locked != 1:
            raise RuntimeError("Блокировка проверки ИНН и КПП не инициализирована")

        def normalized(column):
            for char in IDENTIFIER_WHITESPACE:
                column = func.replace(column, char, "")
            return column

        query = self.db.query(DetailsLLCDB).filter(
            normalized(DetailsLLCDB.inn) == inn,
            normalized(DetailsLLCDB.kpp) == kpp,
        )
        if exclude_id is not None:
            query = query.filter(DetailsLLCDB.id != exclude_id)
        duplicate = query.with_for_update().first()
        if duplicate:
            raise DuplicateCompanyError(
                f"Организация с такими ИНН и КПП уже существует: {duplicate.counterparties_id}"
            )
        for draft in self.db.query(CounterpartyDetailsDraftDB).filter_by(type="LLC").all():
            if draft.counterparty_id == exclude_draft_id:
                continue
            data = draft.data or {}
            if "".join((data.get("inn") or "").split()) == inn and "".join((data.get("kpp") or "").split()) == kpp:
                raise DuplicateCompanyError(
                    f"Организация с такими ИНН и КПП уже существует: {draft.counterparty_id}"
                )
        return inn, kpp

    def create_details_llc(self, payload: DetailsLLCCreate):
        data = payload.model_dump(exclude_none=True)
        data["inn"], data["kpp"] = self._check_company_identifiers(data["inn"], data["kpp"])
        details = DetailsLLCDB(**data)
        self.db.add(details)
        self.db.commit()
        self.db.refresh(details)
        return {
            "id": details.id,
            "counterparties_id": details.counterparties_id,
        }

    def create_details_ip(self, payload: DetailsIPCreate):
        data = payload.model_dump(exclude_none=True)
        details = DetailsIPDB(**data)
        self.db.add(details)
        self.db.commit()
        self.db.refresh(details)
        return {
            "id": details.id,
            "counterparty_id": details.counterparty_id,
        }

    def create_details_phys(self, payload: DetailsPhysCreate):
        data = payload.model_dump(exclude_none=True)
        details = DetailsPhysDB(**data)
        self.db.add(details)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Некорректные данные физлица")
        self.db.refresh(details)
        return {
            "counterparty_id": details.counterparty_id,
            "person_id": details.person_id,
            "phone": details.phone,
            "email": details.email,
        }

    def _update_draft(self, counterparty, payload, kind):
        draft = self.db.get(CounterpartyDetailsDraftDB, (counterparty.id, kind))
        if not draft:
            return None
        data = payload.model_dump(exclude_unset=True, mode="json")
        id_field = "counterparties_id" if kind == "LLC" else "counterparty_id"
        if data.get(id_field) and data[id_field] != counterparty.id:
            raise ValueError(f"{id_field} не совпадает с идентификатором контрагента")
        data.pop(id_field, None)
        for key in ("short_name", "full_name", "is_internal", "contract_prefix"):
            if key in data:
                self._apply_patch_values(counterparty, {key: data.pop(key)}, {"short_name", "full_name", "is_internal"})
        self._save_details_draft(counterparty.id, kind, data)
        self.db.commit()
        return {"LLC": self.get_counterparty_llc, "IP": self.get_counterparty_ip,
                "PHYSIC": self.get_counterparty_phys}[kind](counterparty.id)

    def update_details_llc(self, counterparty_id: str, payload: DetailsLLCUpdate):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id, CounterpartyDB.type == "LLC")
            .first()
        )
        details = (
            self.db.query(DetailsLLCDB)
            .filter(DetailsLLCDB.counterparties_id == counterparty_id)
            .first()
        )
        if counterparty and not details:
            return self._update_draft(counterparty, payload, "LLC")
        if not counterparty or not details:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return self.get_counterparty_llc(counterparty_id)

        if "inn" in data or "kpp" in data:
            inn = data.get("inn", details.inn)
            kpp = data.get("kpp", details.kpp)
            if ("".join((inn or "").split()), "".join((kpp or "").split())) != (
                "".join((details.inn or "").split()), "".join((details.kpp or "").split())
            ):
                inn, kpp = self._check_company_identifiers(inn, kpp, details.id)
                if "inn" in data:
                    data["inn"] = inn
                if "kpp" in data:
                    data["kpp"] = kpp

        counterparty_fields = {"short_name", "full_name", "is_internal", "contract_prefix"}
        detail_required_fields = {
            "inn",
            "kpp",
            "ogrn",
            "legal_address",
            "actual_address",
            "postal_address",
            "director_person_id",
        }

        if "counterparties_id" in data and data["counterparties_id"] and data["counterparties_id"] != counterparty_id:
            raise ValueError("counterparties_id не совпадает")

        self._apply_patch_values(
            counterparty,
            {key: value for key, value in data.items() if key in counterparty_fields},
            required_fields={"short_name", "full_name", "is_internal"},
        )
        self._apply_patch_values(
            details,
            {
                key: value
                for key, value in data.items()
                if key not in counterparty_fields and key != "counterparties_id"
            },
            required_fields=detail_required_fields,
        )

        self.db.commit()
        self.db.refresh(counterparty)
        self.db.refresh(details)
        return self.get_counterparty_llc(counterparty_id)

    def update_details_ip(self, counterparty_id: str, payload: DetailsIPUpdate):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id, CounterpartyDB.type == "IP")
            .first()
        )
        details = (
            self.db.query(DetailsIPDB)
            .filter(DetailsIPDB.counterparty_id == counterparty_id)
            .first()
        )
        if counterparty and not details:
            return self._update_draft(counterparty, payload, "IP")
        if not counterparty or not details:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return self.get_counterparty_ip(counterparty_id)

        counterparty_fields = {"short_name", "full_name", "is_internal", "contract_prefix"}
        detail_required_fields = {"inn", "person_id"}

        if "counterparty_id" in data and data["counterparty_id"] and data["counterparty_id"] != counterparty_id:
            raise ValueError("counterparty_id не совпадает")

        self._apply_patch_values(
            counterparty,
            {key: value for key, value in data.items() if key in counterparty_fields},
            required_fields={"short_name", "full_name", "is_internal"},
        )
        self._apply_patch_values(
            details,
            {
                key: value
                for key, value in data.items()
                if key not in counterparty_fields and key != "counterparty_id"
            },
            required_fields=detail_required_fields,
        )

        self.db.commit()
        self.db.refresh(counterparty)
        self.db.refresh(details)
        return self.get_counterparty_ip(counterparty_id)

    def update_details_phys(self, counterparty_id: str, payload: DetailsPhysUpdate):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id, CounterpartyDB.type == "PHYSIC")
            .first()
        )
        details = (
            self.db.query(DetailsPhysDB)
            .filter(DetailsPhysDB.counterparty_id == counterparty_id)
            .first()
        )
        if counterparty and not details:
            return self._update_draft(counterparty, payload, "PHYSIC")
        if not counterparty or not details:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return self.get_counterparty_phys(counterparty_id)

        counterparty_fields = {"short_name", "full_name", "is_internal"}
        detail_required_fields = {
            "counterparty_id",
            "person_id",
            "passport_series",
            "passport_number",
            "passport_issued_by",
            "passport_date_issued",
            "passport_date",
            "department_code",
            "address_registration",
            "address_living",
        }

        if "counterparty_id" in data and data["counterparty_id"] and data["counterparty_id"] != counterparty_id:
            raise ValueError("counterparty_id не совпадает")

        self._apply_patch_values(
            counterparty,
            {key: value for key, value in data.items() if key in counterparty_fields},
            required_fields={"short_name", "full_name", "is_internal"},
        )
        self._apply_patch_values(
            details,
            {
                key: value
                for key, value in data.items()
                if key not in counterparty_fields and key != "short_name" and key != "full_name" and key != "is_internal"
            },
            required_fields=detail_required_fields,
        )

        self.db.commit()
        self.db.refresh(counterparty)
        self.db.refresh(details)
        return self.get_counterparty_phys(counterparty_id)

    def create_counterparty_additional(self, payload: CounterpartyAdditionalCreate):
        additional = CounterpartyAdditionalDB(**payload.model_dump())
        self.db.add(additional)
        self.db.commit()
        return {
            "counterparty_id": additional.counterparty_id,
            "additional_okved": additional.additional_okved,
        }

    def update_counterparty_additional(
        self,
        counterparty_id: str,
        additional_okved: str,
        payload: CounterpartyAdditionalUpdate,
    ):
        additional = (
            self.db.query(CounterpartyAdditionalDB)
            .filter(
                CounterpartyAdditionalDB.counterparty_id == counterparty_id,
                CounterpartyAdditionalDB.additional_okved == additional_okved,
            )
            .first()
        )
        if not additional:
            return None

        data = payload.model_dump(exclude_unset=True)
        new_okved = data.get("additional_okved")
        if not new_okved or new_okved == additional_okved:
            return {
                "counterparty_id": additional.counterparty_id,
                "additional_okved": additional.additional_okved,
            }

        duplicate = (
            self.db.query(CounterpartyAdditionalDB)
            .filter(
                CounterpartyAdditionalDB.counterparty_id == counterparty_id,
                CounterpartyAdditionalDB.additional_okved == new_okved,
            )
            .first()
        )
        if duplicate:
            raise ValueError("Такой дополнительный ОКВЭД уже существует")

        additional.additional_okved = new_okved
        self.db.commit()
        return {
            "counterparty_id": additional.counterparty_id,
            "additional_okved": additional.additional_okved,
        }

    def create_person(self, payload: PersonCreate):
        data = payload.model_dump(exclude_none=True)
        data.setdefault("id", str(uuid.uuid4()))
        person = PersonDB(**data)
        self.db.add(person)
        self.db.commit()
        self.db.refresh(person)
        return self.get_person(person.id)

    def update_person(self, person_id: str, payload: PersonUpdate):
        person = self.db.query(PersonDB).filter(PersonDB.id == person_id).first()
        if not person:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return self.get_person(person_id)

        self._apply_patch_values(person, data, required_fields={"name", "last_naem"})
        self.db.commit()
        self.db.refresh(person)
        return self.get_person(person_id)

    def create_employee(self, payload: EmployeeCreate):
        data = payload.model_dump(exclude_none=True)
        data.setdefault("id", str(uuid.uuid4()))
        self._validate_employee_refs(
            counterparty_id=data.get("counterparty_id"),
            person_id=data.get("person_id"),
        )
        employee = EmployeeDB(**data)
        self.db.add(employee)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Некорректные данные сотрудника")
        self.db.refresh(employee)
        return {
            "id": employee.id,
            "counterparty_id": employee.counterparty_id,
            "person_id": employee.person_id,
            "position": employee.position,
            "phone_work": employee.phone_work,
            "email_work": employee.email_work,
            "role": employee.role_type,
        }

    def update_employee(self, employee_id: str, payload: EmployeeUpdate):
        employee = self.db.query(EmployeeDB).filter(EmployeeDB.id == employee_id).first()
        if not employee:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            person = self.db.query(PersonDB).filter(PersonDB.id == employee.person_id).first()
            counterparty = (
                self.db.query(CounterpartyDB)
                .filter(CounterpartyDB.id == employee.counterparty_id)
                .first()
            )
            return self._employee_payload(employee, person, counterparty)

        self._validate_employee_refs(
            counterparty_id=data.get("counterparty_id"),
            person_id=data.get("person_id"),
        )

        for field, value in data.items():
            setattr(employee, field, value)

        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ValueError("Некорректные данные сотрудника")

        self.db.refresh(employee)
        person = self.db.query(PersonDB).filter(PersonDB.id == employee.person_id).first()
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == employee.counterparty_id)
            .first()
        )
        return self._employee_payload(employee, person, counterparty)

    def create_bank_account(self, payload: BankAccountCreate):
        data = payload.model_dump(exclude_none=True)
        data.setdefault("id", str(uuid.uuid4()))
        data.setdefault("is_treasury", False)
        account = BankAccountDB(**data)
        self.db.add(account)
        self.db.commit()
        self.db.refresh(account)
        return {
            "id": account.id,
            "counterparty_id": account.counterparty_id,
            "bank_name": account.bank_name,
            "bik": account.bik,
            "correspondent_account": account.correspondent_account,
            "account_number": account.account_number,
            "account_name": account.account_name,
            "is_treasury": bool(account.is_treasury),
            "is_main": bool(account.is_main),
        }

    def update_bank_account(self, counterparty_id: str, bank_account_id: str, payload: BankAccountUpdate):
        account = (
            self.db.query(BankAccountDB)
            .filter(
                BankAccountDB.id == bank_account_id,
                BankAccountDB.counterparty_id == counterparty_id,
            )
            .first()
        )
        if not account:
            return None

        data = payload.model_dump(exclude_unset=True)
        if "counterparty_id" in data and data["counterparty_id"] and data["counterparty_id"] != counterparty_id:
            raise ValueError("counterparty_id не совпадает")

        required_fields = {
            "bank_name",
            "bik",
            "correspondent_account",
            "account_number",
            "account_name",
            "is_main",
        }
        self._apply_patch_values(
            account,
            {key: value for key, value in data.items() if key != "counterparty_id"},
            required_fields=required_fields,
        )
        if account.is_treasury is None:
            account.is_treasury = False

        self.db.commit()
        self.db.refresh(account)
        return {
            "id": account.id,
            "counterparty_id": account.counterparty_id,
            "bank_name": account.bank_name,
            "bik": account.bik,
            "correspondent_account": account.correspondent_account,
            "account_number": account.account_number,
            "account_name": account.account_name,
            "is_treasury": bool(account.is_treasury),
            "is_main": bool(account.is_main),
        }

    def list_contracts(self):
        return [
            {"id": contract.id, "contract_id": contract.contract_id, "name": contract.name}
            for contract in self.db.query(ContractDB).all()
        ]

    def get_contract(self, contract_id: str):
        contract = self.db.query(ContractDB).filter(ContractDB.id == contract_id).first()
        if not contract:
            return None
        return {"id": contract.id, "contract_id": contract.contract_id, "name": contract.name}

    def create_contract(self, payload: ContractCreate):
        data = payload.model_dump(exclude_none=True)
        data.setdefault("id", str(uuid.uuid4()))
        contract = ContractDB(**data)
        self.db.add(contract)
        self.db.commit()
        self.db.refresh(contract)
        return {"id": contract.id, "contract_id": contract.contract_id, "name": contract.name}

    def update_contract(self, contract_id: str, payload: ContractUpdate):
        contract = self.db.query(ContractDB).filter(ContractDB.id == contract_id).first()
        if not contract:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return {"id": contract.id, "contract_id": contract.contract_id, "name": contract.name}

        self._apply_patch_values(
            contract,
            data,
            required_fields={"name"},
        )
        self.db.commit()
        self.db.refresh(contract)
        return {"id": contract.id, "contract_id": contract.contract_id, "name": contract.name}

    def list_work_types(self):
        return [
            {"id": work_type.id, "name": work_type.name}
            for work_type in self.db.query(WorkTypeDB).all()
        ]

    def get_work_type(self, work_type_id: str):
        work_type = self.db.query(WorkTypeDB).filter(WorkTypeDB.id == work_type_id).first()
        if not work_type:
            return None
        return {"id": work_type.id, "name": work_type.name}

    def create_work_type(self, payload: WorkTypeCreate):
        data = payload.model_dump(exclude_none=True)
        data.setdefault("id", str(uuid.uuid4()))
        work_type = WorkTypeDB(**data)
        self.db.add(work_type)
        self.db.commit()
        self.db.refresh(work_type)
        return {"id": work_type.id, "name": work_type.name}

    def update_work_type(self, work_type_id: str, payload: WorkTypeUpdate):
        work_type = self.db.query(WorkTypeDB).filter(WorkTypeDB.id == work_type_id).first()
        if not work_type:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return {"id": work_type.id, "name": work_type.name}

        self._apply_patch_values(work_type, data, required_fields={"name"})
        self.db.commit()
        self.db.refresh(work_type)
        return {"id": work_type.id, "name": work_type.name}

    def create_object_level(self, object_id: str, payload: ObjectLevelCreate):
        data = payload.model_dump(exclude_none=True)
        payload_object_id = data.get("object_id")
        if payload_object_id and payload_object_id != object_id:
            raise ValueError("object_id не совпадает")
        data["object_id"] = object_id
        data.setdefault("id", str(uuid.uuid4()))
        data.setdefault("created_at", datetime.utcnow())

        level = ObjectLevelDB(**data)
        self.db.add(level)
        self.db.commit()
        self.db.refresh(level)
        return {
            "id": level.id,
            "object_id": level.object_id,
            "name": level.name,
            "level_type": level.level_type,
            "level_number": level.level_number,
            "is_active": bool(level.is_active),
            "work_type": level.work_type,
            "contract_id": level.contract_id,
            "parent_id": level.parent_id,
            "created_at": level.created_at,
        }

    def update_object_level(self, level_id: str, payload: ObjectLevelUpdate):
        level = self.db.query(ObjectLevelDB).filter(ObjectLevelDB.id == level_id).first()
        if not level:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return {
                "id": level.id,
                "object_id": level.object_id,
                "name": level.name,
                "level_type": level.level_type,
                "level_number": level.level_number,
                "is_active": bool(level.is_active),
                "work_type": level.work_type,
                "contract_id": level.contract_id,
                "parent_id": level.parent_id,
                "created_at": level.created_at,
            }

        if "object_id" in data and data["object_id"] and data["object_id"] != level.object_id:
            raise ValueError("object_id не совпадает")

        self._apply_patch_values(
            level,
            data,
            required_fields={"object_id", "level_type", "level_number"},
        )
        self.db.commit()
        self.db.refresh(level)
        return {
            "id": level.id,
            "object_id": level.object_id,
            "name": level.name,
            "level_type": level.level_type,
            "level_number": level.level_number,
            "is_active": bool(level.is_active),
            "work_type": level.work_type,
            "contract_id": level.contract_id,
            "parent_id": level.parent_id,
            "created_at": level.created_at,
        }

    def list_internal_employees(self, auth_db: Session):
        rows = (
            self.db.query(InternalEmployeeDB, CounterpartyDB)
            .join(CounterpartyDB, InternalEmployeeDB.counterparty_id == CounterpartyDB.id)
            .all()
        )
        if not rows:
            return []

        counterparty_ids = {internal_employee.counterparty_id for internal_employee, _ in rows}

        user_ids = {internal_employee.user_id for internal_employee, _ in rows}
        if user_ids:
            query = text(
                """
                SELECT id, name, surname, patronymic
                FROM users
                WHERE id IN :ids
                """
            ).bindparams(bindparam("ids", expanding=True))
            user_rows = auth_db.execute(query, {"ids": list(user_ids)}).fetchall()
        else:
            user_rows = []

        users_by_id = {row[0]: row for row in user_rows}

        llc_details = (
            self.db.query(DetailsLLCDB)
            .filter(DetailsLLCDB.counterparties_id.in_(counterparty_ids))
            .all()
        )
        llc_by_counterparty = {item.counterparties_id: item for item in llc_details}

        director_person_ids = {
            item.director_person_id for item in llc_details if item.director_person_id
        }
        director_persons = (
            self.db.query(PersonDB).filter(PersonDB.id.in_(director_person_ids)).all()
            if director_person_ids
            else []
        )
        director_persons_by_id = {person.id: person for person in director_persons}

        director_employees = (
            self.db.query(EmployeeDB)
            .filter(EmployeeDB.counterparty_id.in_(counterparty_ids))
            .filter(EmployeeDB.person_id.in_(director_person_ids))
            .all()
            if director_person_ids
            else []
        )
        director_positions = {
            (employee.counterparty_id, employee.person_id): employee.position
            for employee in director_employees
        }

        grouped: dict[str, list[dict]] = {}
        for internal_employee, counterparty in rows:
            user = users_by_id.get(internal_employee.user_id)
            full_name = None
            if user:
                _, name, surname, patronymic = user
                parts = [surname, name, patronymic]
                full_name = " ".join(part for part in parts if part)

            director = None
            director_position = None
            llc = llc_by_counterparty.get(counterparty.id)
            if llc and llc.director_person_id:
                director_person = director_persons_by_id.get(llc.director_person_id)
                if director_person:
                    director = _full_name(director_person)
                director_position = director_positions.get(
                    (counterparty.id, llc.director_person_id)
                ) or llc.director_basis

            department = internal_employee.department or "Без отдела"
            grouped.setdefault(department, []).append(
                {
                    "user_id": internal_employee.user_id,
                    "full_name": full_name,
                    "company": counterparty.short_name,
                    "position": internal_employee.position,
                    "department": internal_employee.department,
                    "director": director,
                    "director_position": director_position,
                }
            )

        return [
            {"department": department, "employees": employees}
            for department, employees in grouped.items()
        ]

    def list_internal_departments(self):
        rows = (
            self.db.query(InternalEmployeeDB.department)
            .distinct()
            .order_by(InternalEmployeeDB.department)
            .all()
        )
        return [row[0] or "Без отдела" for row in rows]

    def upload_counterparty_logo(self, counterparty_id: str, filename: str, file_bytes: bytes):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id)
            .first()
        )
        if not counterparty:
            return None

        LOGOS_DIR.mkdir(parents=True, exist_ok=True)

        if counterparty.logo_url:
            old_path = Path(__file__).resolve().parent.parent.parent / counterparty.logo_url.lstrip("/")
            if old_path.is_file():
                old_path.unlink()

        ext = Path(filename).suffix.lower()
        safe_name = f"{counterparty_id}{ext}"
        file_path = LOGOS_DIR / safe_name
        file_path.write_bytes(file_bytes)

        counterparty.logo_url = f"/uploads/logos/{safe_name}"
        self.db.commit()
        self.db.refresh(counterparty)

        return {
            "id": counterparty.id,
            "logo_url": counterparty.logo_url,
        }

    def delete_counterparty_logo(self, counterparty_id: str):
        counterparty = (
            self.db.query(CounterpartyDB)
            .filter(CounterpartyDB.id == counterparty_id)
            .first()
        )
        if not counterparty:
            return None

        if counterparty.logo_url:
            file_path = Path(__file__).resolve().parent.parent.parent / counterparty.logo_url.lstrip("/")
            if file_path.is_file():
                file_path.unlink()
            counterparty.logo_url = None
            self.db.commit()
            self.db.refresh(counterparty)

        return {
            "id": counterparty.id,
            "logo_url": None,
        }

    # ------------------------------------------------------------------
    # Позиции (справочник должностей на объекте)
    # ------------------------------------------------------------------

    def list_positions(self):
        return [
            {"id": position.id, "name": position.name}
            for position in self.db.query(PositionDB).order_by(PositionDB.name).all()
        ]

    def get_position(self, position_id: int):
        position = self.db.query(PositionDB).filter(PositionDB.id == position_id).first()
        if not position:
            return None
        return {"id": position.id, "name": position.name}

    def create_position(self, payload: PositionCreate):
        data = payload.model_dump(exclude_none=True)
        position = PositionDB(**data)
        self.db.add(position)
        self.db.commit()
        self.db.refresh(position)
        return {"id": position.id, "name": position.name}

    def update_position(self, position_id: int, payload: PositionUpdate):
        position = self.db.query(PositionDB).filter(PositionDB.id == position_id).first()
        if not position:
            return None
        data = payload.model_dump(exclude_unset=True)
        if not data:
            return {"id": position.id, "name": position.name}
        self._apply_patch_values(position, data, required_fields={"name"})
        self.db.commit()
        self.db.refresh(position)
        return {"id": position.id, "name": position.name}

    def delete_position(self, position_id: int):
        position = self.db.query(PositionDB).filter(PositionDB.id == position_id).first()
        if not position:
            return None
        self.db.delete(position)
        self.db.commit()
        return {"deleted": True, "id": position_id}

    # ------------------------------------------------------------------
    # Позиции пользователей на объекте
    # ------------------------------------------------------------------

    def _get_users_info(self, auth_db: Session, user_ids: set[str]) -> dict:
        if not user_ids:
            return {}
        query = text(
            """
            SELECT id, name, surname, patronymic, username, phone
            FROM users
            WHERE id IN :ids
            """
        ).bindparams(bindparam("ids", expanding=True))
        rows = auth_db.execute(query, {"ids": list(user_ids)}).fetchall()
        result = {}
        for row in rows:
            full_name = " ".join(
                part for part in [row.surname, row.name, row.patronymic] if part
            )
            result[row.id] = {
                "id": row.id,
                "full_name": full_name,
                "name": row.name,
                "surname": row.surname,
                "patronymic": row.patronymic,
                "email": row.username,
                "phone": row.phone,
            }
        return result

    def _validate_position_id(self, position_id: int | None):
        if position_id is None:
            return
        exists = self.db.query(PositionDB.id).filter(PositionDB.id == position_id).first()
        if not exists:
            raise ValueError("position_id не найден в таблице positions")

    def list_object_positions(self, object_id: str, auth_db: Session):
        rows = (
            self.db.query(ObjectPositionDB, PositionDB)
            .outerjoin(PositionDB, ObjectPositionDB.position_id == PositionDB.id)
            .filter(ObjectPositionDB.object_id == object_id)
            .all()
        )
        users_by_id = self._get_users_info(
            auth_db, {object_position.user_id for object_position, _ in rows}
        )
        return [
            {
                "id": object_position.id,
                "object_id": object_position.object_id,
                "position_id": object_position.position_id,
                "position_name": position.name if position else None,
                "user_id": object_position.user_id,
                "user": users_by_id.get(object_position.user_id),
            }
            for object_position, position in rows
        ]

    def get_object_position(self, object_position_id: str, auth_db: Session):
        row = (
            self.db.query(ObjectPositionDB, PositionDB)
            .outerjoin(PositionDB, ObjectPositionDB.position_id == PositionDB.id)
            .filter(ObjectPositionDB.id == object_position_id)
            .first()
        )
        if not row:
            return None
        object_position, position = row
        users_by_id = self._get_users_info(auth_db, {object_position.user_id})
        return {
            "id": object_position.id,
            "object_id": object_position.object_id,
            "position_id": object_position.position_id,
            "position_name": position.name if position else None,
            "user_id": object_position.user_id,
            "user": users_by_id.get(object_position.user_id),
        }

    def create_object_position(
        self, object_id: str, payload: ObjectPositionCreate, auth_db: Session
    ):
        data = payload.model_dump(exclude_none=True)
        payload_object_id = data.get("object_id")
        if payload_object_id and payload_object_id != object_id:
            raise ValueError("object_id не совпадает")
        data["object_id"] = object_id
        data.setdefault("id", str(uuid.uuid4()))

        obj = self.db.query(ObjectDB.id).filter(ObjectDB.id == object_id).first()
        if not obj:
            raise ValueError("Объект не найден")
        self._validate_position_id(data.get("position_id"))

        object_position = ObjectPositionDB(**data)
        self.db.add(object_position)
        self.db.commit()
        self.db.refresh(object_position)
        return self.get_object_position(object_position.id, auth_db)

    def update_object_position(
        self, object_position_id: str, payload: ObjectPositionUpdate, auth_db: Session
    ):
        object_position = (
            self.db.query(ObjectPositionDB)
            .filter(ObjectPositionDB.id == object_position_id)
            .first()
        )
        if not object_position:
            return None

        data = payload.model_dump(exclude_unset=True)
        if not data:
            return self.get_object_position(object_position_id, auth_db)

        self._validate_position_id(data.get("position_id"))
        self._apply_patch_values(object_position, data)
        self.db.commit()
        self.db.refresh(object_position)
        return self.get_object_position(object_position_id, auth_db)

    def delete_object_position(self, object_position_id: str):
        object_position = (
            self.db.query(ObjectPositionDB)
            .filter(ObjectPositionDB.id == object_position_id)
            .first()
        )
        if not object_position:
            return None
        self.db.delete(object_position)
        self.db.commit()
        return {"deleted": True, "id": object_position_id}

    # ------------------------------------------------------------------
    # Медиафайлы объекта (визуализация / ход работ)
    # ------------------------------------------------------------------

    OBJECT_MEDIA_CATEGORIES = {"visualization", "progress"}

    def _object_media_payload(self, media: ObjectMediaDB):
        return {
            "id": media.id,
            "object_id": media.object_id,
            "category": media.category,
            "media_type": media.media_type,
            "file_url": media.file_url,
            "file_name": media.file_name,
            "created_at": media.created_at,
        }

    def list_object_media(self, object_id: str, category: str | None = None):
        query = self.db.query(ObjectMediaDB).filter(ObjectMediaDB.object_id == object_id)
        if category:
            query = query.filter(ObjectMediaDB.category == category)
        rows = query.order_by(ObjectMediaDB.created_at.desc()).all()
        return [self._object_media_payload(media) for media in rows]

    def upload_object_media(
        self,
        object_id: str,
        category: str,
        media_type: str,
        filename: str,
        file_bytes: bytes,
    ):
        obj = self.db.query(ObjectDB.id).filter(ObjectDB.id == object_id).first()
        if not obj:
            return None

        if category not in self.OBJECT_MEDIA_CATEGORIES:
            raise ValueError("Недопустимая категория медиафайла")

        OBJECT_MEDIA_DIR.mkdir(parents=True, exist_ok=True)

        media_id = str(uuid.uuid4())
        ext = Path(filename).suffix.lower()
        safe_name = f"{media_id}{ext}"
        file_path = OBJECT_MEDIA_DIR / safe_name
        file_path.write_bytes(file_bytes)

        media = ObjectMediaDB(
            id=media_id,
            object_id=object_id,
            category=category,
            media_type=media_type,
            file_url=f"/uploads/object_media/{safe_name}",
            file_name=filename,
            created_at=datetime.utcnow(),
        )
        self.db.add(media)
        self.db.commit()
        self.db.refresh(media)
        return self._object_media_payload(media)

    def delete_object_media(self, media_id: str):
        media = self.db.query(ObjectMediaDB).filter(ObjectMediaDB.id == media_id).first()
        if not media:
            return None

        if media.file_url:
            file_path = Path(__file__).resolve().parent.parent.parent / media.file_url.lstrip("/")
            if file_path.is_file():
                file_path.unlink()

        self.db.delete(media)
        self.db.commit()
        return {"deleted": True, "id": media_id}

    # ------------------------------------------------------------------
    # Налогообложение контрагентов
    # ------------------------------------------------------------------

    def list_tax_systems(self):
        return [{"code": code, "name": name} for code, name in TAX_SYSTEMS.items()]

    def _tax_setting_payload(self, item: CounterpartyTaxSettingDB):
        return {
            "id": item.id,
            "counterparty_id": item.counterparty_id,
            "tax_system": item.tax_system,
            "tax_system_name": TAX_SYSTEMS.get(item.tax_system),
            "tax_rate": float(item.tax_rate) if item.tax_rate is not None else None,
            "is_vat_payer": bool(item.is_vat_payer),
            "vat_rate": item.vat_rate,
            "vat_exemption_basis": item.vat_exemption_basis,
            "valid_from": item.valid_from,
            "valid_to": item.valid_to,
            "comment": item.comment,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
        }

    def _validate_tax_setting(self, data: dict):
        if data.get("tax_system") not in TAX_SYSTEMS:
            raise ValueError("Недопустимая система налогообложения")
        if data.get("is_vat_payer"):
            if data.get("vat_rate") not in VAT_RATES:
                raise ValueError("Ставка НДС должна быть одной из: 0, 5, 7, 10, 22")
            data["vat_exemption_basis"] = None
        else:
            if data.get("vat_rate") is not None:
                raise ValueError("Ставка НДС указывается только для плательщика НДС")
        valid_to = data.get("valid_to")
        if valid_to and valid_to < data["valid_from"]:
            raise ValueError("valid_to не может быть раньше valid_from")

    def list_tax_settings(self, counterparty_id: str):
        rows = (
            self.db.query(CounterpartyTaxSettingDB)
            .filter(CounterpartyTaxSettingDB.counterparty_id == counterparty_id)
            .order_by(CounterpartyTaxSettingDB.valid_from.desc())
            .all()
        )
        return [self._tax_setting_payload(item) for item in rows]

    def get_current_tax_setting(self, counterparty_id: str):
        today = datetime.utcnow().date()
        item = (
            self.db.query(CounterpartyTaxSettingDB)
            .filter(
                CounterpartyTaxSettingDB.counterparty_id == counterparty_id,
                CounterpartyTaxSettingDB.valid_from <= today,
                or_(
                    CounterpartyTaxSettingDB.valid_to.is_(None),
                    CounterpartyTaxSettingDB.valid_to >= today,
                ),
            )
            .order_by(CounterpartyTaxSettingDB.valid_from.desc())
            .first()
        )
        return self._tax_setting_payload(item) if item else None

    def create_tax_setting(self, counterparty_id: str, payload: TaxSettingCreate):
        exists = self.db.query(CounterpartyDB.id).filter(CounterpartyDB.id == counterparty_id).first()
        if not exists:
            return None

        data = payload.model_dump(exclude_none=True)
        data.setdefault("is_vat_payer", False)
        self._validate_tax_setting(data)

        open_item = (
            self.db.query(CounterpartyTaxSettingDB)
            .filter(
                CounterpartyTaxSettingDB.counterparty_id == counterparty_id,
                CounterpartyTaxSettingDB.valid_to.is_(None),
            )
            .first()
        )
        if open_item and not data.get("valid_to"):
            if data["valid_from"] <= open_item.valid_from:
                raise ValueError("valid_from должен быть позже начала действующей записи")
            open_item.valid_to = data["valid_from"] - timedelta(days=1)

        data["id"] = data.get("id") or str(uuid.uuid4())
        data["counterparty_id"] = counterparty_id
        data["created_at"] = datetime.utcnow()
        item = CounterpartyTaxSettingDB(**data)
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return self._tax_setting_payload(item)

    def update_tax_setting(self, tax_setting_id: str, payload: TaxSettingUpdate):
        item = (
            self.db.query(CounterpartyTaxSettingDB)
            .filter(CounterpartyTaxSettingDB.id == tax_setting_id)
            .first()
        )
        if not item:
            return None

        patch = payload.model_dump(exclude_unset=True)
        if not patch:
            return self._tax_setting_payload(item)

        merged = {
            "tax_system": item.tax_system,
            "tax_rate": item.tax_rate,
            "is_vat_payer": bool(item.is_vat_payer),
            "vat_rate": item.vat_rate,
            "vat_exemption_basis": item.vat_exemption_basis,
            "valid_from": item.valid_from,
            "valid_to": item.valid_to,
            "comment": item.comment,
        }
        merged.update(patch)
        if patch.get("is_vat_payer") is False and "vat_rate" not in patch:
            merged["vat_rate"] = None
        self._validate_tax_setting(merged)

        for field, value in merged.items():
            setattr(item, field, value)
        item.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(item)
        return self._tax_setting_payload(item)

    def delete_tax_setting(self, tax_setting_id: str):
        item = (
            self.db.query(CounterpartyTaxSettingDB)
            .filter(CounterpartyTaxSettingDB.id == tax_setting_id)
            .first()
        )
        if not item:
            return None
        self.db.delete(item)
        self.db.commit()
        return {"deleted": True, "id": tax_setting_id}
