from sqlalchemy import CHAR, JSON, Boolean, Column, Date, DateTime, Integer, Numeric, String, Text

from app.database import Base


class BankAccountDB(Base):
    __tablename__ = "bank_accounts"

    id = Column(CHAR(36), primary_key=True)
    counterparty_id = Column(CHAR(36), nullable=False)
    bank_name = Column(Text, nullable=False)
    bik = Column(Text, nullable=False)
    correspondent_account = Column(Text, nullable=False)
    account_number = Column(Text, nullable=False)
    account_name = Column(Text, nullable=False)
    is_treasury = Column(Boolean, nullable=False)
    is_main = Column(Boolean, nullable=False)


class CounterpartyDB(Base):
    __tablename__ = "counterparties"

    id = Column(CHAR(36), primary_key=True)
    type = Column(String(10), nullable=False)
    short_name = Column(String(100), nullable=False)
    full_name = Column(String(200), nullable=False)
    is_internal = Column(Boolean, nullable=False)
    contract_prefix = Column(String(10))
    logo_url = Column(String(500))
    created_at = Column(DateTime, nullable=False)
    updated_at = Column(DateTime)


class CounterpartyDetailsDraftDB(Base):
    __tablename__ = "counterparty_details_drafts"

    counterparty_id = Column(CHAR(36), primary_key=True)
    type = Column(String(10), primary_key=True)
    data = Column(JSON, nullable=False, default=dict)


class CounterpartyAdditionalDB(Base):
    __tablename__ = "counterparties_additional"

    counterparty_id = Column(String(36), primary_key=True)
    additional_okved = Column(Text, primary_key=True)


class DetailsIPDB(Base):
    __tablename__ = "details_ip"

    id = Column(Integer, primary_key=True)
    counterparty_id = Column(CHAR(36), nullable=False)
    inn = Column(String(200), nullable=False)
    ogrnip = Column(String(200))
    okpo = Column(String(200))
    okved = Column(String(200))
    okopf = Column(String(200))
    okfs = Column(String(200))
    okogu = Column(String(200))
    okato = Column(String(200))
    oktmo = Column(String(200))
    person_id = Column(CHAR(36), nullable=False)
    date_register = Column(Date)
    legal_address = Column(Text)
    actual_address = Column(Text)
    postal_address = Column(Text)


class DetailsLLCDB(Base):
    __tablename__ = "details_llc"

    id = Column(Integer, primary_key=True)
    counterparties_id = Column(CHAR(36), nullable=False)
    inn = Column(String(50), nullable=False)
    kpp = Column(String(50), nullable=False)
    ogrn = Column(String(50), nullable=False)
    okpo = Column(String(200))
    okogu = Column(String(200))
    okato = Column(String(200))
    oktmo = Column(String(200))
    okfs = Column(String(200))
    okopf = Column(String(200))
    tax_system = Column(String(200))
    okved = Column(String(200))
    legal_address = Column(Text, nullable=False)
    actual_address = Column(Text, nullable=False)
    postal_address = Column(Text, nullable=False)
    director_person_id = Column(CHAR(36), nullable=False)
    director_basis = Column(String(100))
    date_register = Column(Date)


class DetailsPhysDB(Base):
    __tablename__ = "details_phys"

    counterparty_id = Column(CHAR(36), primary_key=True)
    person_id = Column(CHAR(36), primary_key=True)
    passport_series = Column(String(200))
    passport_number = Column(String(200))
    passport_issued_by = Column(Text)
    passport_date_issued = Column(Date)
    passport_date = Column(Date)
    department_code = Column(String(7))
    inn = Column(String(200))
    address_registration = Column(Text)
    address_living = Column(Text)
    phone = Column(String(18))
    email = Column(String(200))


class EmployeeDB(Base):
    __tablename__ = "employees"

    id = Column(CHAR(36), primary_key=True)
    counterparty_id = Column(CHAR(36), nullable=False)
    person_id = Column(CHAR(36), nullable=False)
    position = Column(String(100))
    phone_work = Column(String(18))
    phone_extra = Column(String(18))
    email_work = Column(String(100))
    email_extra = Column(String(100))
    role_type = Column(String(20))
    comment = Column(Text)


class InternalEmployeeDB(Base):
    __tablename__ = "internal_employees"

    id = Column(CHAR(36), primary_key=True)
    user_id = Column(CHAR(36), nullable=False)
    counterparty_id = Column(CHAR(36), nullable=False)
    position = Column(String(100))
    department = Column(String(100))


class ContractDB(Base):
    __tablename__ = "contracts"

    id = Column(CHAR(36), primary_key=True)
    contract_id = Column(CHAR(36))
    name = Column(Text, nullable=False)


class WorkTypeDB(Base):
    __tablename__ = "work_types"

    id = Column(CHAR(36), primary_key=True)
    name = Column(String(255))


class ObjectLevelDB(Base):
    __tablename__ = "object_levels"

    id = Column(CHAR(36), primary_key=True)
    object_id = Column(CHAR(36), nullable=False)
    name = Column(String(255))
    level_type = Column(String(20), nullable=False)
    level_number = Column(Integer, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    work_type = Column(CHAR(36))
    contract_id = Column(CHAR(36))
    created_at = Column(DateTime)
    parent_id = Column(CHAR(36))


class ObjectDB(Base):
    __tablename__ = "objects"

    id = Column(String(36), primary_key=True)
    short_name = Column(String(255))
    full_name = Column(String(500))
    address = Column(Text)
    is_active = Column(Boolean, default=True)
    manager_id = Column(String(36))
    work_type_id = Column(String(36))
    customer_id = Column(String(36))
    created_at = Column(DateTime)
    updated_at = Column(DateTime)


class PositionDB(Base):
    __tablename__ = "positions"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)


class ObjectPositionDB(Base):
    __tablename__ = "object_positions"

    id = Column(CHAR(36), primary_key=True)
    object_id = Column(CHAR(36), nullable=False)
    position_id = Column(Integer, nullable=False)
    user_id = Column(CHAR(36), nullable=False)


class ObjectMediaDB(Base):
    __tablename__ = "object_media"

    id = Column(CHAR(36), primary_key=True)
    object_id = Column(CHAR(36), nullable=False)
    category = Column(String(20), nullable=False)
    media_type = Column(String(10), nullable=False)
    file_url = Column(String(500), nullable=False)
    file_name = Column(String(255))
    created_at = Column(DateTime)


class PersonDB(Base):
    __tablename__ = "persons"

    id = Column(CHAR(36), primary_key=True)
    user_id = Column(CHAR(36))
    name = Column(String(100), nullable=False)
    last_naem = Column(String(100), nullable=False)
    middle_name = Column(String(100))
    phone_personal = Column(String(18))
    email_personal = Column(String(200))
    birth_date = Column(Date)


class CounterpartyTaxSettingDB(Base):
    __tablename__ = "counterparty_tax_settings"

    id = Column(CHAR(36), primary_key=True)
    counterparty_id = Column(CHAR(36), nullable=False, index=True)
    tax_system = Column(String(30), nullable=False)
    tax_rate = Column(Numeric(5, 2))
    is_vat_payer = Column(Boolean, nullable=False, default=False)
    vat_rate = Column(Integer)
    vat_exemption_basis = Column(String(255))
    valid_from = Column(Date, nullable=False)
    valid_to = Column(Date)
    comment = Column(Text)
    created_at = Column(DateTime)
    updated_at = Column(DateTime)
