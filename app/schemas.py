from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator


class ObjectCreate(BaseModel):
    id: Optional[str] = None
    short_name: Optional[str] = None
    full_name: Optional[str] = None
    address: Optional[str] = None
    is_active: Optional[bool] = True
    manager_id: Optional[str] = None
    work_type_id: Optional[str] = None
    customer_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ObjectUpdate(BaseModel):
    short_name: Optional[str] = None
    full_name: Optional[str] = None
    address: Optional[str] = None
    is_active: Optional[bool] = None
    manager_id: Optional[str] = None
    work_type_id: Optional[str] = None
    customer_id: Optional[str] = None
    updated_at: Optional[datetime] = None


class PositionCreate(BaseModel):
    id: Optional[int] = None
    name: str


class PositionUpdate(BaseModel):
    name: Optional[str] = None


class ObjectPositionCreate(BaseModel):
    id: Optional[str] = None
    object_id: Optional[str] = None
    position_id: int
    user_id: str


class ObjectPositionUpdate(BaseModel):
    position_id: Optional[int] = None
    user_id: Optional[str] = None


class CounterpartyCreate(BaseModel):
    id: Optional[str] = None
    type: str = Field(..., description="LLC, IP, PHYSIC")
    short_name: str
    full_name: str
    is_internal: bool
    contract_prefix: Optional[str] = None
    logo_url: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class CounterpartyAdditionalCreate(BaseModel):
    counterparty_id: str
    additional_okved: str


class CounterpartyAdditionalUpdate(BaseModel):
    additional_okved: str


class DetailsLLCCreate(BaseModel):
    id: Optional[int] = None
    counterparties_id: str
    inn: str
    kpp: str
    ogrn: str
    okpo: Optional[str] = None
    okogu: Optional[str] = None
    okato: Optional[str] = None
    oktmo: Optional[str] = None
    okfs: Optional[str] = None
    okopf: Optional[str] = None
    tax_system: Optional[str] = None
    okved: Optional[str] = None
    legal_address: str
    actual_address: str
    postal_address: str
    director_person_id: str
    director_basis: Optional[str] = None
    date_register: Optional[date] = None


class DetailsLLCUpdate(BaseModel):
    short_name: Optional[str] = None
    full_name: Optional[str] = None
    is_internal: Optional[bool] = None
    contract_prefix: Optional[str] = None
    counterparties_id: Optional[str] = None
    inn: Optional[str] = None
    kpp: Optional[str] = None
    ogrn: Optional[str] = None
    okpo: Optional[str] = None
    okogu: Optional[str] = None
    okato: Optional[str] = None
    oktmo: Optional[str] = None
    okfs: Optional[str] = None
    okopf: Optional[str] = None
    tax_system: Optional[str] = None
    okved: Optional[str] = None
    legal_address: Optional[str] = None
    actual_address: Optional[str] = None
    postal_address: Optional[str] = None
    director_person_id: Optional[str] = None
    director_basis: Optional[str] = None
    date_register: Optional[date] = None


class DetailsIPCreate(BaseModel):
    id: Optional[int] = None
    counterparty_id: str
    inn: str
    ogrnip: Optional[str] = None
    okpo: Optional[str] = None
    okved: Optional[str] = None
    okopf: Optional[str] = None
    okfs: Optional[str] = None
    okogu: Optional[str] = None
    okato: Optional[str] = None
    oktmo: Optional[str] = None
    person_id: str
    date_register: Optional[date] = None
    legal_address: Optional[str] = None
    actual_address: Optional[str] = None
    postal_address: Optional[str] = None


class DetailsIPUpdate(BaseModel):
    short_name: Optional[str] = None
    full_name: Optional[str] = None
    is_internal: Optional[bool] = None
    contract_prefix: Optional[str] = None
    counterparty_id: Optional[str] = None
    inn: Optional[str] = None
    ogrnip: Optional[str] = None
    okpo: Optional[str] = None
    okved: Optional[str] = None
    okopf: Optional[str] = None
    okfs: Optional[str] = None
    okogu: Optional[str] = None
    okato: Optional[str] = None
    oktmo: Optional[str] = None
    person_id: Optional[str] = None
    date_register: Optional[date] = None
    legal_address: Optional[str] = None
    actual_address: Optional[str] = None
    postal_address: Optional[str] = None


class DetailsPhysCreate(BaseModel):
    counterparty_id: Optional[str] = None
    person_id: Optional[str] = None
    passport_series: Optional[str] = None
    passport_number: Optional[str] = None
    passport_issued_by: Optional[str] = None
    passport_date_issued: Optional[date] = None
    passport_date: Optional[date] = None
    department_code: Optional[str] = None
    inn: Optional[str] = None
    address_registration: Optional[str] = None
    address_living: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None

    @field_validator("*", mode="before")
    @classmethod
    def empty_strings_to_none(cls, value):
        if isinstance(value, str) and value.strip() == "":
            return None
        return value


class DetailsPhysUpdate(DetailsPhysCreate):
    short_name: Optional[str] = None
    full_name: Optional[str] = None
    is_internal: Optional[bool] = None
    pass


class CounterpartyTypeLLCDetails(DetailsLLCCreate):
    id: None = None
    counterparties_id: Optional[str] = None


class CounterpartyTypeIPDetails(DetailsIPCreate):
    id: None = None
    counterparty_id: Optional[str] = None


class CounterpartyTypePhysDetails(DetailsPhysCreate):
    person_id: str


class ChangeCounterpartyToLLC(BaseModel):
    type: Literal["LLC"]
    details: Optional[CounterpartyTypeLLCDetails] = None


class ChangeCounterpartyToIP(BaseModel):
    type: Literal["IP"]
    details: Optional[CounterpartyTypeIPDetails] = None


class ChangeCounterpartyToPhys(BaseModel):
    type: Literal["PHYSIC"]
    details: Optional[CounterpartyTypePhysDetails] = None


CounterpartyTypeChange = Annotated[
    Union[ChangeCounterpartyToLLC, ChangeCounterpartyToIP, ChangeCounterpartyToPhys],
    Field(discriminator="type"),
]


class PersonCreate(BaseModel):
    id: Optional[str] = None
    user_id: Optional[str] = None
    name: str
    last_naem: str
    middle_name: Optional[str] = None
    phone_personal: Optional[str] = None
    email_personal: Optional[str] = None
    birth_date: Optional[date] = None


class PersonUpdate(BaseModel):
    user_id: Optional[str] = None
    name: Optional[str] = None
    last_naem: Optional[str] = None
    middle_name: Optional[str] = None
    phone_personal: Optional[str] = None
    email_personal: Optional[str] = None
    birth_date: Optional[date] = None


class EmployeeCreate(BaseModel):
    id: Optional[str] = None
    counterparty_id: str
    person_id: str
    position: Optional[str] = None
    phone_work: Optional[str] = None
    phone_extra: Optional[str] = None
    email_work: Optional[str] = None
    email_extra: Optional[str] = None
    role_type: Optional[str] = None
    comment: Optional[str] = None


class EmployeeUpdate(BaseModel):
    counterparty_id: Optional[str] = None
    person_id: Optional[str] = None
    position: Optional[str] = None
    phone_work: Optional[str] = None
    phone_extra: Optional[str] = None
    email_work: Optional[str] = None
    email_extra: Optional[str] = None
    role_type: Optional[str] = None
    comment: Optional[str] = None


class BankAccountCreate(BaseModel):
    id: Optional[str] = None
    counterparty_id: str
    bank_name: str
    bik: str
    correspondent_account: str
    account_number: str
    account_name: str
    is_treasury: bool = False
    is_main: bool


class BankAccountUpdate(BaseModel):
    counterparty_id: Optional[str] = None
    bank_name: Optional[str] = None
    bik: Optional[str] = None
    correspondent_account: Optional[str] = None
    account_number: Optional[str] = None
    account_name: Optional[str] = None
    is_treasury: Optional[bool] = None
    is_main: Optional[bool] = None


class ContractCreate(BaseModel):
    id: Optional[str] = None
    contract_id: Optional[str] = None
    name: str

    @field_validator("contract_id", mode="before")
    @classmethod
    def normalize_contract_id(cls, value):
        if value is None:
            return None
        if isinstance(value, str) and value.strip() == "":
            return None
        return str(value)


class ContractUpdate(BaseModel):
    contract_id: Optional[str] = None
    name: Optional[str] = None

    @field_validator("contract_id", mode="before")
    @classmethod
    def normalize_contract_id(cls, value):
        if value is None:
            return None
        if isinstance(value, str) and value.strip() == "":
            return None
        return str(value)


class WorkTypeCreate(BaseModel):
    id: Optional[str] = None
    name: str


class WorkTypeUpdate(BaseModel):
    name: Optional[str] = None


class ObjectLevelCreate(BaseModel):
    id: Optional[str] = None
    object_id: Optional[str] = None
    name: Optional[str] = None
    level_type: str = Field(..., description="section, agreement, worktype")
    level_number: int
    is_active: bool = True
    work_type: Optional[str] = None
    contract_id: Optional[str] = None
    parent_id: Optional[str] = None
    created_at: Optional[datetime] = None


class ObjectLevelUpdate(BaseModel):
    object_id: Optional[str] = None
    name: Optional[str] = None
    level_type: Optional[str] = None
    level_number: Optional[int] = None
    is_active: Optional[bool] = None
    work_type: Optional[str] = None
    contract_id: Optional[str] = None
    parent_id: Optional[str] = None


class TaxSettingCreate(BaseModel):
    id: Optional[str] = None
    tax_system: str = Field(
        ...,
        description="OSN, USN_INCOME, USN_INCOME_EXPENSE, AUSN_INCOME, AUSN_INCOME_EXPENSE, PSN, NPD, ESHN",
    )
    tax_rate: Optional[float] = Field(None, description="Ставка основного налога, %")
    is_vat_payer: bool = False
    vat_rate: Optional[int] = Field(None, description="0, 5, 7, 10 или 22; только для плательщиков НДС")
    vat_exemption_basis: Optional[str] = None
    valid_from: date
    valid_to: Optional[date] = None
    comment: Optional[str] = None


class TaxSettingUpdate(BaseModel):
    tax_system: Optional[str] = None
    tax_rate: Optional[float] = None
    is_vat_payer: Optional[bool] = None
    vat_rate: Optional[int] = None
    vat_exemption_basis: Optional[str] = None
    valid_from: Optional[date] = None
    valid_to: Optional[date] = None
    comment: Optional[str] = None
