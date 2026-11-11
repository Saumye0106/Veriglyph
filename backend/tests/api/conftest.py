"""API fixtures: a fresh database per test, one user per role, and a tiny product/label graph."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import create_access_token, hash_password
from app.db.session import make_session_factory
from app.main import create_app
from tests.db.conftest import db_url, engine, template_db  # noqa: F401  (fixtures reused here)

PASSWORD = "correct horse battery"
ROLES = ("admin", "regulatory", "labeling_engineer", "qa_reviewer", "auditor")
_HASH = hash_password(PASSWORD)  # hashed once; Argon2 is deliberately slow


def u() -> str:
    return str(uuid.uuid4())


@pytest.fixture()
def settings(db_url):  # noqa: F811
    return Settings(database_url=db_url.render_as_string(hide_password=False), jwt_key="k" * 40,
                    signing_key="s" * 40)


@pytest.fixture()
def world(engine):  # noqa: F811
    """ids of users per role plus: field -> element -> approved label version, and a stand-alone approved text."""
    w: dict[str, str] = {r: u() for r in ROLES}
    w.update({k: u() for k in ("product", "variant", "label", "lv", "field", "element", "link", "text", "unlinked")})
    with Session(engine) as s:
        x = s.execute
        for r in ROLES:
            x(sa.text("insert into app_user(id,email,display_name,password_hash,role) values (:i,:e,:n,:h,:r)"),
              {"i": w[r], "e": f"{r}@example.invalid", "n": r, "h": _HASH, "r": r})
        x(sa.text("insert into language(code,name) values ('en','English')"))
        x(sa.text("insert into market(code,name,regime) values ('US','United States','FDA')"))
        x(sa.text("insert into product(id,code,name,device_class,source_system,source_record_id) "
                  "values (:i,'P1','P','II','t','1')"), {"i": w["product"]})
        x(sa.text("insert into variant(id,product_id,code,attributes) values (:i,:p,'V1','{}')"),
          {"i": w["variant"], "p": w["product"]})
        x(sa.text("insert into label(id,variant_id,market_code,language_code,packaging_level,status) "
                  "values (:i,:v,'US','en','unit','active')"), {"i": w["label"], "v": w["variant"]})
        x(sa.text("insert into label_version(id,label_id,version_no,content,file_hash,created_by,state) "
                  "values (:i,:l,1,cast('{}' as jsonb),'h',:a,'approved')"),
          {"i": w["lv"], "l": w["label"], "a": w["labeling_engineer"]})
        x(sa.text("insert into product_field(id,product_id,key,value,source_system,source_record_id,valid_from) "
                  "values (:i,:p,'storage_c',cast('[2,8]' as jsonb),'t','1',now())"),
          {"i": w["field"], "p": w["product"]})
        x(sa.text("insert into approved_text(id,key,language_code,text,source_version,status,effective_from) "
                  "values (:i,'k','en','t',1,'current',now())"), {"i": w["text"]})
        x(sa.text("insert into approved_text(id,key,language_code,text,source_version,status,effective_from) "
                  "values (:i,'k2','en','t',1,'current',now())"), {"i": w["unlinked"]})
        x(sa.text("insert into label_element(id,label_version_id,element_key,element_type,value,position) "
                  "values (:i,:v,'storage','text','2-8 C',1)"), {"i": w["element"], "v": w["lv"]})
        x(sa.text("insert into element_source_link(id,label_element_id,link_type,product_field_id) "
                  "values (:i,:e,'product_field',:f)"), {"i": w["link"], "e": w["element"], "f": w["field"]})
        s.commit()
    return w


@pytest.fixture()
def client(settings, engine, world):  # noqa: F811
    app = create_app(settings, make_session_factory(engine))
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def token(settings: Settings, world: dict[str, str], role: str, signed_minutes_ago: float | None = None) -> dict:
    reauth = None if signed_minutes_ago is None else datetime.now(UTC) - timedelta(minutes=signed_minutes_ago)
    t = create_access_token(settings.jwt_key, uuid.UUID(world[role]), role, 15, reauth_at=reauth)
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture()
def as_role(settings, world):
    return lambda role, signed_minutes_ago=None: token(settings, world, role, signed_minutes_ago)


def change_body(world: dict[str, str], record: str = "CHG-1", object_type: str = "product_field",
                key: str = "field") -> dict:
    return {"type": "storage_changed", "source_system": "mock_plm", "source_record_id": record,
            "payload": {"changed": [{"object_type": object_type, "id": world[key], "key": "storage_c",
                                     "old": [15, 30], "new": [2, 8]}]}}


@pytest.fixture()
def clean(engine, world):  # noqa: F811
    """A label version that passes every hard check, plus the rule base it is checked against."""
    from tests.db.builders import build_clean_label
    with Session(engine) as s:
        ids = build_clean_label(s, world["labeling_engineer"])
        s.commit()
    return ids
