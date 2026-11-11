"""Builds one label version that passes every hard check, so a test can break exactly one thing."""
from __future__ import annotations

import json
import uuid

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.rules.catalog import RULES
from app.services import rulebase

SYMBOLS = ["manufacturer", "date_of_manufacture", "use_by_date", "do_not_reuse", "do_not_use_if_package_is_damaged"]
BARCODE = "(01)02900000000001(11)260328(17)310328(10)L99652"
HRI = "(01) 02900000000001 (11) 260328 (17) 310328 (10) L99652"


def u() -> str:
    return str(uuid.uuid4())


def build_clean_label(session: Session, author_id: str, market: str = "US", with_symbol_rule: bool = True,
                      state: str = "draft") -> dict[str, str]:
    x = session.execute
    ids = {k: u() for k in ("product", "variant", "label", "lv", "rule", "rv")}
    x(sa.text("insert into language(code,name) values ('en','English') on conflict do nothing"))
    x(sa.text("insert into market(code,name,regime) values (:m,:m,'FDA') on conflict do nothing"), {"m": market})
    x(sa.text("insert into product(id,code,name,device_class,source_system,source_record_id) "
              "values (:i,:c,'P','II','t','1')"), {"i": ids["product"], "c": "P" + ids["product"][:8]})
    code = "V" + ids["variant"][:8]      # variant codes are unique across the database
    x(sa.text("insert into variant(id,product_id,code,attributes) values (:i,:p,:c,'{}')"),
      {"i": ids["variant"], "p": ids["product"], "c": code})
    for key, value in ((f"{code}.gtin.unit", "02900000000001"), (f"{code}.gtin.box", "12900000000008"),
                       (f"{code}.shelf_life_months", "60"), (f"{code}.contains_nrl", "false"),
                       (f"{code}.storage_c", "5-40")):
        x(sa.text("insert into product_field(product_id,key,value,source_system,source_record_id,valid_from) "
                  "values (:p,:k,:v,'t','1',now())"), {"p": ids["product"], "k": key, "v": value})
    x(sa.text("insert into label(id,variant_id,market_code,language_code,packaging_level,status) "
              "values (:i,:v,:m,'en','unit','active')"), {"i": ids["label"], "v": ids["variant"], "m": market})
    x(sa.text("insert into label_version(id,label_id,version_no,content,file_hash,created_by,state) "
              "values (:i,:l,1,cast('{}' as jsonb),'h',:a,:s)"),
      {"i": ids["lv"], "l": ids["label"], "a": author_id, "s": state})
    elements = [("udi_barcode", "udi_barcode", BARCODE), ("udi_hri", "udi_hri", HRI),
                ("text_single_use", "warning", "For single use only"),
                ("text_nrl_claim", "text", "Not made with natural rubber latex"), ("storage_c", "text", "5-40 C")]
    elements += [(f"symbol:{s}", "symbol", s) for s in SYMBOLS]
    for pos, (key, kind, value) in enumerate(elements, 1):
        x(sa.text("insert into label_element(label_version_id,element_key,element_type,value,position) "
                  "values (:v,:k,:t,:val,:p)"), {"v": ids["lv"], "k": key, "t": kind, "val": value, "p": pos})
    x(sa.text("insert into approved_text(key,language_code,text,source_version,status,effective_from) "
              "values ('single_use','en','For single use only',1,'current',now()) on conflict do nothing"))
    if with_symbol_rule and not session.scalar(sa.text("select 1 from rule where code=:c"), {"c": "SYM." + market}):
        x(sa.text("insert into rule(id,code,title,kind,check_type) "
                  "values (:i,:c,'Required symbols','hard','symbol_presence')"), {"i": ids["rule"], "c": "SYM." + market})
        x(sa.text("insert into rule_version(id,rule_id,version_no,params,applies_to,severity,citation_doc,"
                  "citation_clause,effective_from) values (:i,:r,1,cast(:p as jsonb),cast(:a as jsonb),'major',"
                  "'FDA','TODO(verify)',now() - interval '1 day')"),
          {"i": ids["rv"], "r": ids["rule"], "p": json.dumps({"required": SYMBOLS, "market": market}),
           "a": json.dumps({"markets": [market]})})
    rulebase.sync_hard_rules(session)
    session.flush()
    assert len(RULES) == 11
    return ids
