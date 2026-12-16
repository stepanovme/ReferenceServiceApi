from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile

from app.database import AuthDbSession, DbSession, SupplyDbSession
from app.middleware.auth_middleware import get_session
from app.schemas import (
    BankAccountCreate,
    BankAccountUpdate,
    ContractCreate,
    ContractUpdate,
    CounterpartyAdditionalCreate,
    CounterpartyAdditionalUpdate,
    CounterpartyCreate,
    CounterpartyTypeChange,
    DetailsIPCreate,
    DetailsIPUpdate,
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
from app.services.reference_service import DuplicateCompanyError, ReferenceService

base_dependencies = [Depends(get_session)]

objects_router = APIRouter(prefix="/objects", tags=["Объекты"], dependencies=base_dependencies)
persons_router = APIRouter(prefix="/persons", tags=["Лица"], dependencies=base_dependencies)
employees_router = APIRouter(prefix="/employees", tags=["Сотрудники"], dependencies=base_dependencies)
contracts_router = APIRouter(prefix="/contracts", tags=["Договоры"], dependencies=base_dependencies)
work_types_router = APIRouter(prefix="/work-types", tags=["Виды работ"], dependencies=base_dependencies)
positions_router = APIRouter(prefix="/positions", tags=["Должности"], dependencies=base_dependencies)
counterparties_router = APIRouter(
    prefix="/counterparties",
    tags=["Контрагенты"],
    dependencies=base_dependencies,
)


@objects_router.get("", summary="Список объектов")
def list_objects(db: DbSession):
    service = ReferenceService(db)
    return service.list_objects()


@objects_router.get("/{object_id}", summary="Получить объект по ID")
def get_object(object_id: str, db: DbSession):
    service = ReferenceService(db)
    obj = service.get_object(object_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Объект не найден")
    return obj


@objects_router.post("", summary="Создать объект")
def create_object(payload: ObjectCreate, db: DbSession, supply_db: SupplyDbSession):
    service = ReferenceService(db)
    try:
        return service.create_object(payload, supply_db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@objects_router.patch("/{object_id}", summary="Редактировать объект")
def update_object(object_id: str, payload: ObjectUpdate, db: DbSession):
    service = ReferenceService(db)
    try:
        data = service.update_object(object_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Объект не найден")
    return data


@objects_router.delete("/{object_id}", summary="Удалить объект")
def delete_object(object_id: str, db: DbSession, supply_db: SupplyDbSession):
    service = ReferenceService(db)
    try:
        data = service.delete_object(object_id, supply_db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Объект не найден")
    return data


@objects_router.get("/{object_id}/levels", summary="Список уровней объекта")
def list_object_levels(object_id: str, db: DbSession):
    service = ReferenceService(db)
    return service.list_object_levels(object_id)


@objects_router.get("/{object_id}/structure", summary="Структура объекта")
def get_object_structure(object_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_object_structure(object_id)
    if not data:
        raise HTTPException(status_code=404, detail="Объект не найден")
    return data


@objects_router.get("/object-levels/{level_id}", summary="Уровень объекта по ID")
def get_object_level(level_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_object_level(level_id)
    if not data:
        raise HTTPException(status_code=404, detail="Уровень объекта не найден")
    return data


@objects_router.patch("/object-levels/{level_id}", summary="Редактировать уровень объекта")
def update_object_level(level_id: str, payload: ObjectLevelUpdate, db: DbSession):
    service = ReferenceService(db)
    try:
        data = service.update_object_level(level_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Уровень объекта не найден")
    return data


@objects_router.post("/{object_id}/levels", summary="Создать уровень объекта")
def create_object_level(object_id: str, payload: ObjectLevelCreate, db: DbSession):
    service = ReferenceService(db)
    try:
        return service.create_object_level(object_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@objects_router.get("/{object_id}/positions", summary="Список позиций пользователей на объекте")
def list_object_positions(object_id: str, db: DbSession, auth_db: AuthDbSession):
    service = ReferenceService(db)
    return service.list_object_positions(object_id, auth_db)


@objects_router.get("/positions/{object_position_id}", summary="Позиция пользователя на объекте по ID")
def get_object_position(object_position_id: str, db: DbSession, auth_db: AuthDbSession):
    service = ReferenceService(db)
    data = service.get_object_position(object_position_id, auth_db)
    if not data:
        raise HTTPException(status_code=404, detail="Позиция не найдена")
    return data


@objects_router.post("/{object_id}/positions", summary="Добавить пользователя с позицией на объект")
def create_object_position(
    object_id: str,
    payload: ObjectPositionCreate,
    db: DbSession,
    auth_db: AuthDbSession,
):
    service = ReferenceService(db)
    try:
        return service.create_object_position(object_id, payload, auth_db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@objects_router.patch("/positions/{object_position_id}", summary="Редактировать позицию пользователя на объекте")
def update_object_position(
    object_position_id: str,
    payload: ObjectPositionUpdate,
    db: DbSession,
    auth_db: AuthDbSession,
):
    service = ReferenceService(db)
    try:
        data = service.update_object_position(object_position_id, payload, auth_db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Позиция не найдена")
    return data


@objects_router.delete("/positions/{object_position_id}", summary="Удалить позицию пользователя с объекта")
def delete_object_position(object_position_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.delete_object_position(object_position_id)
    if not data:
        raise HTTPException(status_code=404, detail="Позиция не найдена")
    return data


ALLOWED_OBJECT_MEDIA_TYPES = {
    "image/png": "photo",
    "image/jpeg": "photo",
    "image/webp": "photo",
    "video/mp4": "video",
    "video/quicktime": "video",
    "video/webm": "video",
}
MAX_OBJECT_MEDIA_SIZE = 200 * 1024 * 1024  # 200 MB


@objects_router.get("/{object_id}/media", summary="Список медиафайлов объекта")
def list_object_media(object_id: str, db: DbSession, category: str | None = None):
    service = ReferenceService(db)
    return service.list_object_media(object_id, category)


@objects_router.post("/{object_id}/media", summary="Загрузить медиафайл объекта")
async def upload_object_media(
    object_id: str,
    db: DbSession,
    file: UploadFile,
    category: str = Form(..., description="visualization или progress"),
):
    media_type = ALLOWED_OBJECT_MEDIA_TYPES.get(file.content_type or "")
    if not media_type:
        raise HTTPException(
            status_code=400,
            detail=f"Недопустимый тип файла: {file.content_type}. Допустимы фото (png/jpeg/webp) и видео (mp4/mov/webm)",
        )
    file_bytes = await file.read()
    if len(file_bytes) > MAX_OBJECT_MEDIA_SIZE:
        raise HTTPException(status_code=400, detail="Файл слишком большой (максимум 200 МБ)")

    service = ReferenceService(db)
    try:
        data = service.upload_object_media(
            object_id, category, media_type, file.filename or "file", file_bytes
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Объект не найден")
    return data


@objects_router.delete("/media/{media_id}", summary="Удалить медиафайл объекта")
def delete_object_media(media_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.delete_object_media(media_id)
    if not data:
        raise HTTPException(status_code=404, detail="Медиафайл не найден")
    return data


@persons_router.get("", summary="Список лиц")
def list_persons(db: DbSession, search: str | None = None):
    service = ReferenceService(db)
    return service.list_persons(search)


@persons_router.get("/{person_id}", summary="Получить лицо по ID")
def get_person(person_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_person(person_id)
    if not data:
        raise HTTPException(status_code=404, detail="Лицо не найдено")
    return data


@persons_router.post("", summary="Создать лицо")
def create_person(payload: PersonCreate, db: DbSession):
    service = ReferenceService(db)
    return service.create_person(payload)


@persons_router.patch("/{person_id}", summary="Редактировать лицо")
def update_person(person_id: str, payload: PersonUpdate, db: DbSession):
    service = ReferenceService(db)
    data = service.update_person(person_id, payload)
    if not data:
        raise HTTPException(status_code=404, detail="Лицо не найдено")
    return data


@employees_router.get("", summary="Список сотрудников")
def list_employees(db: DbSession, search: str | None = None):
    service = ReferenceService(db)
    return service.list_employees(search)


@employees_router.get("/counterparty/{counterparty_id}", summary="Сотрудники по контрагенту")
def list_employees_by_counterparty(counterparty_id: str, db: DbSession, search: str | None = None):
    service = ReferenceService(db)
    return service.list_employees_by_counterparty(counterparty_id, search)


@employees_router.patch("/{employee_id}", summary="Редактировать сотрудника")
def update_employee(employee_id: str, payload: EmployeeUpdate, db: DbSession):
    service = ReferenceService(db)
    try:
        data = service.update_employee(employee_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Сотрудник не найден")
    return data


@employees_router.get("/{employee_id}/objects", summary="Объекты менеджера")
def get_employee_objects(employee_id: str, db: DbSession):
    service = ReferenceService(db)
    return service.list_objects_by_employee(employee_id)


@employees_router.get("/internal", summary="Список сотрудников по отделам")
def list_internal_employees(db: DbSession, auth_db: AuthDbSession):
    service = ReferenceService(db)
    return service.list_internal_employees(auth_db)


@employees_router.get("/internal/departments", summary="Список отделов")
def list_internal_departments(db: DbSession):
    service = ReferenceService(db)
    return service.list_internal_departments()


@employees_router.post("", summary="Создать сотрудника")
def create_employee(payload: EmployeeCreate, db: DbSession):
    service = ReferenceService(db)
    try:
        return service.create_employee(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@contracts_router.get("", summary="Список договоров")
def list_contracts(db: DbSession):
    service = ReferenceService(db)
    return service.list_contracts()


@contracts_router.get("/{contract_id}", summary="Получить договор по ID")
def get_contract(contract_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_contract(contract_id)
    if not data:
        raise HTTPException(status_code=404, detail="Договор не найден")
    return data


@contracts_router.post("", summary="Создать договор")
def create_contract(payload: ContractCreate, db: DbSession):
    service = ReferenceService(db)
    return service.create_contract(payload)


@contracts_router.patch("/{contract_id}", summary="Редактировать договор")
def update_contract(contract_id: str, payload: ContractUpdate, db: DbSession):
    service = ReferenceService(db)
    data = service.update_contract(contract_id, payload)
    if not data:
        raise HTTPException(status_code=404, detail="Договор не найден")
    return data


@work_types_router.get("", summary="Список видов работ")
def list_work_types(db: DbSession):
    service = ReferenceService(db)
    return service.list_work_types()


@work_types_router.get("/{work_type_id}", summary="Получить вид работ по ID")
def get_work_type(work_type_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_work_type(work_type_id)
    if not data:
        raise HTTPException(status_code=404, detail="Вид работ не найден")
    return data


@work_types_router.post("", summary="Создать вид работ")
def create_work_type(payload: WorkTypeCreate, db: DbSession):
    service = ReferenceService(db)
    return service.create_work_type(payload)


@work_types_router.patch("/{work_type_id}", summary="Редактировать вид работ")
def update_work_type(work_type_id: str, payload: WorkTypeUpdate, db: DbSession):
    service = ReferenceService(db)
    data = service.update_work_type(work_type_id, payload)
    if not data:
        raise HTTPException(status_code=404, detail="Вид работ не найден")
    return data


@positions_router.get("", summary="Список должностей")
def list_positions(db: DbSession):
    service = ReferenceService(db)
    return service.list_positions()


@positions_router.get("/{position_id}", summary="Получить должность по ID")
def get_position(position_id: int, db: DbSession):
    service = ReferenceService(db)
    data = service.get_position(position_id)
    if not data:
        raise HTTPException(status_code=404, detail="Должность не найдена")
    return data


@positions_router.post("", summary="Создать должность")
def create_position(payload: PositionCreate, db: DbSession):
    service = ReferenceService(db)
    return service.create_position(payload)


@positions_router.patch("/{position_id}", summary="Редактировать должность")
def update_position(position_id: int, payload: PositionUpdate, db: DbSession):
    service = ReferenceService(db)
    data = service.update_position(position_id, payload)
    if not data:
        raise HTTPException(status_code=404, detail="Должность не найдена")
    return data


@positions_router.delete("/{position_id}", summary="Удалить должность")
def delete_position(position_id: int, db: DbSession):
    service = ReferenceService(db)
    data = service.delete_position(position_id)
    if not data:
        raise HTTPException(status_code=404, detail="Должность не найдена")
    return data


@counterparties_router.get("", summary="Список контрагентов")
def list_counterparties(
    db: DbSession,
    type: str | None = None,
    is_internal: bool | None = None,
):
    service = ReferenceService(db)
    return service.list_counterparties(type, is_internal)


@counterparties_router.patch("/{counterparty_id}/type", summary="Изменить тип контрагента")
def change_counterparty_type(counterparty_id: str, payload: CounterpartyTypeChange, db: DbSession):
    try:
        result = ReferenceService(db).change_counterparty_type(counterparty_id, payload)
    except DuplicateCompanyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Контрагент не найден")
    return result


@counterparties_router.get("/llc/{counterparty_id}", summary="ООО: детальная информация")
def get_llc(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_counterparty_llc(counterparty_id)
    if not data:
        raise HTTPException(status_code=404, detail="ООО не найдено")
    return data


@counterparties_router.patch("/llc/{counterparty_id}", summary="ООО: редактировать данные")
def update_llc(counterparty_id: str, payload: DetailsLLCUpdate, db: DbSession):
    service = ReferenceService(db)
    try:
        data = service.update_details_llc(counterparty_id, payload)
    except DuplicateCompanyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="ООО не найдено")
    return data


@counterparties_router.get("/ip/{counterparty_id}", summary="ИП: детальная информация")
def get_ip(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_counterparty_ip(counterparty_id)
    if not data:
        raise HTTPException(status_code=404, detail="ИП не найден")
    return data


@counterparties_router.patch("/ip/{counterparty_id}", summary="ИП: редактировать данные")
def update_ip(counterparty_id: str, payload: DetailsIPUpdate, db: DbSession):
    service = ReferenceService(db)
    try:
        data = service.update_details_ip(counterparty_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="ИП не найден")
    return data


@counterparties_router.get("/phys/{counterparty_id}", summary="Физлицо: детальная информация")
def get_phys(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_counterparty_phys(counterparty_id)
    if not data:
        raise HTTPException(status_code=404, detail="Физлицо не найдено")
    return data


@counterparties_router.patch("/phys/{counterparty_id}", summary="Физлицо: редактировать данные")
def update_phys(counterparty_id: str, payload: DetailsPhysUpdate, db: DbSession):
    service = ReferenceService(db)
    try:
        data = service.update_details_phys(counterparty_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Физлицо не найдено")
    return data


@counterparties_router.get("/tax-systems", summary="Справочник систем налогообложения")
def list_tax_systems(db: DbSession):
    service = ReferenceService(db)
    return service.list_tax_systems()


@counterparties_router.patch("/tax-settings/{tax_setting_id}", summary="Редактировать налогообложение")
def update_tax_setting(tax_setting_id: str, payload: TaxSettingUpdate, db: DbSession):
    service = ReferenceService(db)
    try:
        data = service.update_tax_setting(tax_setting_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Запись налогообложения не найдена")
    return data


@counterparties_router.delete("/tax-settings/{tax_setting_id}", summary="Удалить налогообложение")
def delete_tax_setting(tax_setting_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.delete_tax_setting(tax_setting_id)
    if not data:
        raise HTTPException(status_code=404, detail="Запись налогообложения не найдена")
    return data


@counterparties_router.get("/{counterparty_id}/tax-settings", summary="История налогообложения контрагента")
def list_tax_settings(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    return service.list_tax_settings(counterparty_id)


@counterparties_router.get("/{counterparty_id}/tax-settings/current", summary="Текущее налогообложение контрагента")
def get_current_tax_setting(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_current_tax_setting(counterparty_id)
    if not data:
        raise HTTPException(status_code=404, detail="Налогообложение не задано")
    return data


@counterparties_router.post("/{counterparty_id}/tax-settings", summary="Добавить налогообложение контрагента")
def create_tax_setting(counterparty_id: str, payload: TaxSettingCreate, db: DbSession):
    service = ReferenceService(db)
    try:
        data = service.create_tax_setting(counterparty_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Контрагент не найден")
    return data


@counterparties_router.get("/search", summary="Поиск контрагентов")
def search_counterparties(q: str, db: DbSession):
    service = ReferenceService(db)
    return service.search_counterparties(q)


@counterparties_router.get(
    "/summary", summary="Сводная информация по всем контрагентам"
)
def list_counterparty_summary(db: DbSession):
    service = ReferenceService(db)
    return service.list_counterparty_summaries()


@counterparties_router.get(
    "/{counterparty_id}/employees", summary="Сотрудники контрагента"
)
def get_counterparty_employees(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    return service.list_counterparty_employees(counterparty_id)


@counterparties_router.get(
    "/{counterparty_id}/bank-accounts", summary="Банковские счета контрагента"
)
def get_bank_accounts(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    return service.list_bank_accounts(counterparty_id)


@counterparties_router.patch(
    "/{counterparty_id}/bank-accounts/{bank_account_id}",
    summary="Редактировать банковский счет",
)
def update_bank_account(
    counterparty_id: str,
    bank_account_id: str,
    payload: BankAccountUpdate,
    db: DbSession,
):
    service = ReferenceService(db)
    try:
        data = service.update_bank_account(counterparty_id, bank_account_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Банковский счет не найден")
    return data


@counterparties_router.get(
    "/{counterparty_id}/full-profile", summary="Полный профиль контрагента"
)
def get_full_profile(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.get_full_profile(counterparty_id)
    if not data:
        raise HTTPException(status_code=404, detail="Контрагент не найден")
    return data


@counterparties_router.post("", summary="Создать контрагента")
def create_counterparty(payload: CounterpartyCreate, db: DbSession):
    service = ReferenceService(db)
    return service.create_counterparty(payload)


@counterparties_router.post("/llc", summary="Создать данные ООО")
def create_llc(payload: DetailsLLCCreate, db: DbSession):
    service = ReferenceService(db)
    try:
        return service.create_details_llc(payload)
    except DuplicateCompanyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@counterparties_router.post("/ip", summary="Создать данные ИП")
def create_ip(payload: DetailsIPCreate, db: DbSession):
    service = ReferenceService(db)
    return service.create_details_ip(payload)


@counterparties_router.post("/phys", summary="Создать данные физлица")
def create_phys(payload: DetailsPhysCreate, db: DbSession):
    service = ReferenceService(db)
    try:
        return service.create_details_phys(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@counterparties_router.post(
    "/additional-okved", summary="Добавить дополнительный ОКВЭД"
)
def create_additional_okved(payload: CounterpartyAdditionalCreate, db: DbSession):
    service = ReferenceService(db)
    return service.create_counterparty_additional(payload)


@counterparties_router.patch(
    "/{counterparty_id}/additional-okved/{additional_okved}",
    summary="Редактировать дополнительный ОКВЭД",
)
def update_additional_okved(
    counterparty_id: str,
    additional_okved: str,
    payload: CounterpartyAdditionalUpdate,
    db: DbSession,
):
    service = ReferenceService(db)
    try:
        data = service.update_counterparty_additional(counterparty_id, additional_okved, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail="Дополнительный ОКВЭД не найден")
    return data


@counterparties_router.post(
    "/{counterparty_id}/bank-accounts", summary="Создать банковский счет"
)
def create_bank_account(counterparty_id: str, payload: BankAccountCreate, db: DbSession):
    if payload.counterparty_id != counterparty_id:
        raise HTTPException(status_code=400, detail="counterparty_id не совпадает")
    service = ReferenceService(db)
    return service.create_bank_account(payload)


ALLOWED_LOGO_TYPES = {"image/png", "image/jpeg", "image/webp", "image/svg+xml"}
MAX_LOGO_SIZE = 5 * 1024 * 1024  # 5 MB


@counterparties_router.post(
    "/{counterparty_id}/logo", summary="Загрузить логотип контрагента"
)
async def upload_counterparty_logo(
    counterparty_id: str,
    file: UploadFile,
    db: DbSession,
):
    if file.content_type not in ALLOWED_LOGO_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Недопустимый тип файла: {file.content_type}. Допустимы: png, jpeg, webp, svg",
        )
    file_bytes = await file.read()
    if len(file_bytes) > MAX_LOGO_SIZE:
        raise HTTPException(status_code=400, detail="Файл слишком большой (максимум 5 МБ)")
    service = ReferenceService(db)
    data = service.upload_counterparty_logo(counterparty_id, file.filename or "logo", file_bytes)
    if not data:
        raise HTTPException(status_code=404, detail="Контрагент не найден")
    return data


@counterparties_router.delete(
    "/{counterparty_id}/logo", summary="Удалить логотип контрагента"
)
def delete_counterparty_logo(counterparty_id: str, db: DbSession):
    service = ReferenceService(db)
    data = service.delete_counterparty_logo(counterparty_id)
    if not data:
        raise HTTPException(status_code=404, detail="Контрагент не найден")
    return data


reference_router = APIRouter()
reference_router.include_router(objects_router)
reference_router.include_router(persons_router)
reference_router.include_router(employees_router)
reference_router.include_router(contracts_router)
reference_router.include_router(work_types_router)
reference_router.include_router(positions_router)
reference_router.include_router(counterparties_router)
