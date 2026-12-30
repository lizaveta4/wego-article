"""Expanded author-designed synthetic demonstration. Not an independent data set."""
from __future__ import annotations
from dataclasses import dataclass, field, replace, asdict
from pathlib import Path
import json

from wego_engine import (
    Fact, Event, Version, Rule, Catalog, Scenario, TRUE, FALSE, EQ, GTE, LTE, AND, OR,
    NOT, BOOL, MONTHS, DATE_BEFORE_OR_ON_EVENT, assess, opportunity, compare, json_default,
)
from demo import (D, K, DAY, START, UPDATE, ACTION_AIR, ACTION_LAND, transit_catalog,
                  transit_scenarios, visa_catalog, visa_scenario, passport_catalog,
                  render, OPPORTUNITIES, LABELS)

LABELS.update({
    "visa_present":"Подходящая виза имеется", "visa_start":"Начало действия визы",
    "visa_expiry":"Окончание действия визы", "visa_purpose":"Категория визы",
    "visa_entries_remaining":"Оставшиеся разрешённые въезды (входные сведения)",
    "airport_change":"Смена аэропорта", "baggage_outside_airside":"Багаж нужно получать за пределами транзитной зоны",
    "departure_document":"Документ для выезда", "return_document":"Документ для обратного въезда",
})
T, F, U = "SATISFIED", "UNSATISFIED", "UNKNOWN"
AVAILABLE, UNCONFIRMED, NOT_MET = ("AVAILABLE_UNDER_CHECKED_RULES",
                                    "UNCONFIRMED", "CONDITIONS_NOT_MET")

def selected(version, check, modality="OBLIGATION"):
    outcomes = {
        ("OBLIGATION", T):"OBLIGATION_MET", ("OBLIGATION", F):"OBLIGATION_NOT_MET",
        ("PERMISSION", T):"PERMISSION_CONDITIONS_MET", ("PERMISSION", F):"PERMISSION_CONDITIONS_NOT_MET",
        ("PROHIBITION", T):"PROHIBITION_TRIGGERED", ("PROHIBITION", F):"PROHIBITION_NOT_TRIGGERED",
    }
    return version, "SELECTED", check, outcomes.get((modality, check), "UNRESOLVED")

NA = (None, "NOT_APPLICABLE", "NOT_RUN", "NOT_APPLICABLE")
UNKNOWN = (None, "UNKNOWN", "NOT_RUN", "UNRESOLVED")

def cat(id, rules, coverage=()):
    return Catalog(id, tuple(rules), frozenset(v.id for r in rules for v in r.versions),
                   frozenset(coverage))

def rule(id, country, event, pred, *, title, modality="OBLIGATION", action="",
         appl=None, exception=None, source=None, start=START, end=None,
         conditions=(), limits=(), remedy="", version=None):
    v = Version(version or id+"-V1", start, end,
              TRUE() if appl is None else appl, pred, exception,
              source or "DEMO-SRC-"+id, tuple(conditions), tuple(limits), remedy)
    return Rule(id, country, event, (v,), title, modality, action)

def visa_condition():
    return AND(BOOL("visa_present"), DATE_BEFORE_OR_ON_EVENT("visa_start"),
               MONTHS("visa_expiry", 0), EQ("visa_purpose", "tourism"),
               GTE("visa_entries_remaining", 1))

def visa_facts(**overrides):
    f = {"visa_present":K(True), "visa_start":K(D("2027-01-01")), "visa_expiry":K(D("2027-12-01")),
       "visa_purpose":K("tourism"), "visa_entries_remaining":K(1)}
    present = overrides.get("visa_present", f["visa_present"])
    if present.state != "KNOWN" or present.value is False:
        for key in ("visa_start", "visa_expiry", "visa_purpose", "visa_entries_remaining"):
            f[key] = Fact.missing()
    return {**f, **overrides}

def visa_rule(id="ENTRY-VISA", country="DEMO_A", event="ENTRY", title="Виза для туристического въезда"):
    return rule(id, country, event, visa_condition(), title=title,
                conditions=("Виза должна существовать, действовать на дату события, соответствовать условной цели и иметь не менее одного оставшегося въезда.",),
                remedy="Проверить и оформить подходящую визу до въезда.")

def transfer_catalog(*, require_air_visa=False):
    air_permission = rule("AIR-PERMIT", "DEMO_B", "TRANSIT_AIRSIDE", BOOL("onward_ticket"),
                        title="Пересадка без выхода", modality="PERMISSION", action=ACTION_AIR,
                        limits=(("Визовый режим", "Условная транзитная виза требуется" if require_air_visa else "Без транзитной визы по условной норме"),),
                        remedy="Подтвердить следующий рейс.")
    air_layout = rule("AIR-LAYOUT", "DEMO_B", "TRANSIT_AIRSIDE",
                    NOT(OR(BOOL("airport_change"), BOOL("baggage_outside_airside"))),
                    title="Возможность остаться в транзитной зоне",
                    conditions=("По условному маршруту не требуется смена аэропорта или получение багажа за пределами транзитной зоны.",),
                    remedy="Проверить вариант с прохождением границы либо изменить пересадку.")
    land_permission = rule("LAND-PERMIT", "DEMO_B", "TRANSIT_LANDSIDE",
                         AND(LTE("stay_hours", 72), BOOL("onward_ticket")),
                         title="Выход в город", modality="PERMISSION", action=ACTION_LAND,
                         limits=(("Визовый режим", "Требуется подходящая условная виза"),
                                 ("Предельное пребывание", "72 часа с момента въезда"),
                                 ("Территория", "Условный разрешённый регион")),
                         conditions=("Допустимый регион и цель транзита считаются заданными для этого синтетического сценария.",),
                         remedy="Проверить условия пребывания и следующий рейс.")
    land_visa = visa_rule("LAND-VISA", "DEMO_B", "TRANSIT_LANDSIDE", "Виза для выхода из транзитной зоны")
    air_visa = visa_rule("AIR-VISA", "DEMO_B", "TRANSIT_AIRSIDE", "Дополнительная транзитная виза")
    rules = (air_permission, air_layout, land_permission, land_visa)+((air_visa,) if require_air_visa else ())
    # Separate hypothetical legal regimes, not variants of an actual country.
    return cat("VISA-TRANSIT" if require_air_visa else "LAND-VISA-REGIME", rules,
               (("DEMO_B", "TRANSIT_AIRSIDE", ACTION_AIR), ("DEMO_B", "TRANSIT_LANDSIDE", ACTION_LAND)))

def transfer_scenario(id, event, **overrides):
    # Construct passport/visa facts with the presence state respected.
    defaults = dict(onward_ticket=K(True), stay_hours=K(12), airport_change=K(False),
                  baggage_outside_airside=K(False))
    facts = visa_facts(**{**defaults, **overrides})
    return Scenario(id, (Event("transit", "DEMO_B", event, DAY),), facts)

@dataclass(frozen=True)
class Case:
    id:str
    group:str
    description:str
    scenario:Scenario
    catalog:Catalog
    # Literal, author-specified expected signatures for all event-associated rows.
    expected:dict
    expected_op:tuple[tuple[str, str, str], ...] = ()
    # Optional synthetic event coverage, distinct from action coverage.
    event_coverage:frozenset[tuple[str, str]] = frozenset()
    expected_route:tuple[tuple[str, str], ...] = ()

@dataclass(frozen=True)
class Replay:
    id:str
    description:str
    scenario:Scenario
    before:Catalog
    after:Catalog
    expected_before:dict
    expected_after:dict
    expected_diff:tuple
    expected_ops:tuple[tuple[str, str, str, str], ...] = ()


def checks(rows):
    return {(r.event_id, r.rule_id):(r.version_id, r.determination, r.check, r.outcome)
            for r in rows if r.event_id is not None or r.rule_id is None}

def make_transit_cases():
    out = []
    c = transit_catalog()
    # Existing permissions with explicit negative/unknown branches.
    trials = [
        ("T01", "Безвизовый выход: все условия выполнены", {}, T, F, AVAILABLE),
        ("T02", "Ровно 72 часа", {"stay_hours":K(72)}, T, F, AVAILABLE),
        ("T03", "73 часа — превышение лимита", {"stay_hours":K(73)}, F, F, NOT_MET),
        ("T04", "Выход за территориальные ограничения", {"region":K("OUTSIDE")}, F, F, NOT_MET),
        ("T05", "Неизвестны сведения о билете", {"onward_ticket":Fact.missing()}, U, F, UNCONFIRMED),
        ("T06", "Истинный запрет против разрешения", {"entry_ban":K(True)}, T, T, "CONFLICT"),
        ("T07", "Неизвестно, существует ли отдельный запрет", {"entry_ban":Fact.missing()}, T, U, UNCONFIRMED),
        ("T08", "Установленный запрет, условия разрешения не выполнены", {"entry_ban":K(True), "stay_hours":K(73)}, F, T, "PROHIBITED_BY_CHECKED_RULE"),
    ]
    for id, desc, params, perm, ban, op in trials:
        sc = replace(transit_scenarios(**params)[1], id=id)
        expected = {("transit-land", "LAND-RESTRICTION"):selected("BAN-V1", ban, "PROHIBITION"),
                  ("transit-land", "TRANSIT-LAND"):selected("LAND-V1", perm, "PERMISSION")}
        out.append(Case(id, "transit", desc, sc, c, expected, (("transit-land", ACTION_LAND, op),)))
    c2 = transfer_catalog()
    c3 = transfer_catalog(require_air_visa=True)
    for id, desc, params, visa, op in [
        ("T09", "Для выхода нужна виза; подходящая виза имеется", {}, T, AVAILABLE),
        ("T10", "Для выхода нужна виза; визы нет", {"visa_present":K(False)}, F, NOT_MET),
        ("T11", "Для выхода нужна виза; наличие не указано", {"visa_present":Fact.missing()}, U, UNCONFIRMED),
    ]:
        sc = transfer_scenario(id, "TRANSIT_LANDSIDE", **params)
        out.append(Case(id, "transit", desc, sc, c2,
          {("transit", "LAND-PERMIT"):selected("LAND-PERMIT-V1", T, "PERMISSION"),
           ("transit", "LAND-VISA"):selected("LAND-VISA-V1", visa)},
          (("transit", ACTION_LAND, op),)))
    for id, desc, params, layout, visacheck, op, cx in [
        ("T12", "Транзитная виза нужна даже без выхода; виза есть", {}, T, T, AVAILABLE, c3),
        ("T13", "Транзитная виза нужна даже без выхода; визы нет", {"visa_present":K(False)}, T, F, NOT_MET, c3),
        ("T14", "Смена аэропорта исключает условный airside-сценарий", {"airport_change":K(True)}, F, None, NOT_MET, c2),
        ("T15", "Получение багажа за пределами зоны требует иной сценарий", {"baggage_outside_airside":K(True)}, F, None, NOT_MET, c2),
        ("T16", "Неизвестно, нужно ли получать багаж за пределами зоны", {"baggage_outside_airside":Fact.missing()}, U, None, UNCONFIRMED, c2),
        ("T17", "Обычная пересадка без выхода и без транзитной визы", {"visa_present":K(False)}, T, None, AVAILABLE, c2),
        ("T18", "Смена аэропорта; наличие визы не устраняет необходимость выхода", {"airport_change":K(True), "baggage_outside_airside":Fact.missing()}, F, None, NOT_MET, c2),
    ]:
        sc = transfer_scenario(id, "TRANSIT_AIRSIDE", **params)
        expected = {("transit", "AIR-PERMIT"):selected("AIR-PERMIT-V1", T, "PERMISSION"),
                  ("transit", "AIR-LAYOUT"):selected("AIR-LAYOUT-V1", layout)}
        if visacheck is not None:
            expected[("transit", "AIR-VISA")] = selected("AIR-VISA-V1", visacheck)
        out.append(Case(id, "transit", desc, sc, cx, expected, (("transit", ACTION_AIR, op),)))
    # Same route facts: airside is not feasible; evaluate its landside alternative.
    for id, desc, params, visa, op in [
        ("T19", "Смена аэропорта, выход через границу: визы нет", {"airport_change":K(True), "visa_present":K(False)}, F, NOT_MET),
        ("T20", "Смена аэропорта, выход через границу: виза есть", {"airport_change":K(True)}, T, AVAILABLE),
        ("T21", "Получение багажа за пределами зоны: для выхода нужна отсутствующая виза", {"baggage_outside_airside":K(True), "visa_present":K(False)}, F, NOT_MET),
    ]:
        sc = transfer_scenario(id, "TRANSIT_LANDSIDE", **params)
        out.append(Case(id, "transit", desc, sc, c2,
          {("transit", "LAND-PERMIT"):selected("LAND-PERMIT-V1", T, "PERMISSION"),
           ("transit", "LAND-VISA"):selected("LAND-VISA-V1", visa)},
          (("transit", ACTION_LAND, op),)))
    return out

def make_document_cases():
    c = cat("DOCS", (visa_rule(),))
    out = []
    for id, desc, params, status in [
        ("D01", "Виза действительна и соответствует поездке", {}, T),
        ("D02", "Виза истекла до въезда", {"visa_expiry":K(D("2027-03-14"))}, F),
        ("D03", "Виза начинает действовать после въезда", {"visa_start":K(D("2027-03-16"))}, F),
        ("D04", "Виза не соответствует условной туристической цели", {"visa_purpose":K("work")}, F),
        ("D05", "Исчерпано количество разрешённых въездов", {"visa_entries_remaining":K(0)}, F),
        ("D06", "Не указано число оставшихся въездов", {"visa_entries_remaining":Fact.missing()}, U),
        ("D07", "Начало и конец действия визы совпадают с датой въезда", {"visa_start":K(DAY), "visa_expiry":K(DAY)}, T),
        ("D08", "Значение срока действия имеет ошибочный тип", {"visa_expiry":K("2027-12-01")}, "ERROR"),
    ]:
        sc = Scenario(id, (Event("entry", "DEMO_A", "ENTRY", DAY),), visa_facts(**params))
        out.append(Case(id, "documents", desc, sc, c, {("entry", "ENTRY-VISA"):selected("ENTRY-VISA-V1", status)}))
    rules = (visa_rule(), rule("STAY-VISA", "DEMO_A", "EXIT", MONTHS("visa_expiry", 0),
                         title="Условная виза должна покрывать период пребывания",
                         remedy="Проверить допустимый срок пребывания до поездки."),
           rule("ENTRY-PASS", "DEMO_A", "ENTRY", MONTHS("passport_expiry", 0), title="Паспорт на въезд"),
           rule("EXIT-PASS", "DEMO_A", "EXIT", MONTHS("passport_expiry", 0), title="Паспорт на выезд"))
    c2 = cat("DOCS-INTERVAL", rules)
    for id, desc, ve, pe, vs, ps in [
        ("D09", "Виза действует на въезд, но истекает до выезда", "2027-03-20", "2027-04-15", F, T),
        ("D10", "Паспорт действует на въезд, но истекает до выезда", "2027-04-15", "2027-03-20", T, F),
        ("D11", "Оба документа покрывают обе даты", "2027-04-15", "2027-04-15", T, T),
    ]:
        facts = visa_facts(visa_expiry=K(D(ve)), passport_expiry=K(D(pe)))
        sc = Scenario(id, (Event("entry", "DEMO_A", "ENTRY", DAY), Event("exit", "DEMO_A", "EXIT", D("2027-03-25"))), facts)
        out.append(Case(id, "documents", desc, sc, c2, {
            ("entry", "ENTRY-VISA"):selected("ENTRY-VISA-V1", T), ("entry", "ENTRY-PASS"):selected("ENTRY-PASS-V1", T),
            ("exit", "STAY-VISA"):selected("STAY-VISA-V1", vs), ("exit", "EXIT-PASS"):selected("EXIT-PASS-V1", ps)}))
    # Remaining entries are explicit event-level input facts, not an inferred counter.
    sc = Scenario("D12", (Event("entry1", "DEMO_A", "ENTRY", DAY), Event("entry2", "DEMO_A", "ENTRY", D("2027-04-01"))),
                visa_facts(), event_facts={"entry1":{"visa_entries_remaining":K(1)},
                                          "entry2":{"visa_entries_remaining":K(0)}})
    out.append(Case("D12", "documents", "Повторный въезд: оставшийся лимит задан отдельно на каждом событии", sc, c,
                    {("entry1", "ENTRY-VISA"):selected("ENTRY-VISA-V1", T), ("entry2", "ENTRY-VISA"):selected("ENTRY-VISA-V1", F)}))
    return out

def make_replays():
    event = Event("entry", "DEMO_A", "ENTRY", DAY)
    facts = visa_facts(visa_present=K(False), permit=K(True))
    old = rule("VISA-UPDATE", "DEMO_A", "ENTRY", BOOL("visa_present"), title="Виза",
             appl=FALSE(), version="VISA-ABSENT", source="DEMO-EXPLICIT-NONREQUIREMENT")
    old_req = rule("VISA-UPDATE", "DEMO_A", "ENTRY", BOOL("visa_present"), title="Виза",
                 version="VISA-REQUIRED")
    new_req = rule("VISA-UPDATE", "DEMO_A", "ENTRY", BOOL("visa_present"), title="Виза",
                 start=UPDATE, version="VISA-NEW", remedy="Оформить визу.")
    cancelled = rule("VISA-UPDATE", "DEMO_A", "ENTRY", BOOL("visa_present"), title="Виза",
                   start=UPDATE, appl=FALSE(), version="VISA-REPEALED", source="DEMO-EXPLICIT-REPEAL")
    exempt = rule("VISA-UPDATE", "DEMO_A", "ENTRY", BOOL("visa_present"), title="Виза",
                start=UPDATE, exception=BOOL("permit"), version="VISA-EXCEPTION")
    def close(r):
        return replace(r.versions[0], id=r.versions[0].id+"-CLOSED", valid_to=UPDATE)
    a = []
    for id, desc, prev, nxt, before, after in [
        ("R01", "Введение визового требования", old, new_req, NA, selected("VISA-NEW", F)),
        ("R02", "Явно подтверждённая отмена визового требования", old_req, cancelled, selected("VISA-REQUIRED", F), NA),
        ("R03", "Новое исключение для обладателя документа", old_req, exempt, selected("VISA-REQUIRED", F), NA),
    ]:
        sc = Scenario(id, (event,), facts)
        rc = replace(nxt, versions=(close(prev), nxt.versions[0]))
        a.append(Replay(id, desc, sc, cat(id+"-OLD", (prev,)), cat(id+"-NEW", (rc,)),
                        {("entry", "VISA-UPDATE"):before}, {("entry", "VISA-UPDATE"):after},
                        (("entry", "VISA-UPDATE", "SEMANTIC_CHANGE"),)))
    # Shortened and explicitly withdrawn permission.
    for id, desc, new_pred, new_version, new_outcome, opp in [
        ("R04", "Сокращение разрешённого пребывания с 72 до 6 часов", LTE("stay_hours", 6), "CITY-6", selected("CITY-6", F, "PERMISSION"), NOT_MET),
        ("R05", "Явное прекращение действия проверенного разрешения", LTE("stay_hours", 72), "CITY-WITHDRAWN", NA, "NO_PERMISSION_ESTABLISHED"),
    ]:
        prev = rule("CITY", "DEMO_B", "TRANSIT_LANDSIDE", LTE("stay_hours", 72), title="Выход в город",
                  modality="PERMISSION", action=ACTION_LAND, version="CITY-72",
                  limits=(("Максимум", "72 часа"),))
        nxt = rule("CITY", "DEMO_B", "TRANSIT_LANDSIDE", new_pred, title="Выход в город", modality="PERMISSION",
                 action=ACTION_LAND, start=UPDATE, version=new_version, source="DEMO-PUBLICATION-"+id+"-UPDATE",
                 appl=FALSE() if id == "R05" else TRUE(),
                 limits=(("Максимум", "6 часов"),) if id == "R04" else ())
        sc = Scenario(id, (Event("land", "DEMO_B", "TRANSIT_LANDSIDE", DAY),), {"stay_hours":K(12)})
        cov = (("DEMO_B", "TRANSIT_LANDSIDE", ACTION_LAND),)
        a.append(Replay(id, desc, sc, cat(id+"-OLD", (prev,), cov),
                        cat(id+"-NEW", (replace(nxt, versions=(close(prev), nxt.versions[0])),), cov),
                        {("land", "CITY"):selected("CITY-72", T, "PERMISSION")},
                        {("land", "CITY"):new_outcome}, (("land", "CITY", "SEMANTIC_CHANGE"),),
                        (("land", ACTION_LAND, AVAILABLE, opp),)))
    sc = Scenario("R06", (Event("early", "DEMO_A", "ENTRY", D("2027-01-15")),
                         Event("late", "DEMO_A", "ENTRY", DAY)), {"passport_expiry":K(D("2027-07-15"))})
    a.append(Replay("R06", "Два въезда: изменение относится только к позднему событию", sc,
                    passport_catalog(False), passport_catalog(True),
                    {("early", "PASSPORT"):selected("PASSPORT-OLD-OPEN", T), ("late", "PASSPORT"):selected("PASSPORT-OLD-OPEN", T)},
                    {("early", "PASSPORT"):selected("PASSPORT-OLD-CLOSED", T), ("late", "PASSPORT"):selected("PASSPORT-NEW", F)},
                    (("early", "PASSPORT", "PROVENANCE_ONLY"), ("late", "PASSPORT", "SEMANTIC_CHANGE"))))
    return a

def make_complex():
    a = rule("DEPART", "DEMO_A", "DEPARTURE", BOOL("departure_document"), title="Документ для выезда")
    b1 = rule("B-AIR", "DEMO_B", "TRANSIT_AIRSIDE", BOOL("onward_ticket"), title="Пересадка",
            modality="PERMISSION", action=ACTION_AIR, limits=(("Визовый режим", "Без визы по условной норме"),))
    b2 = rule("B-CITY", "DEMO_B", "TRANSIT_LANDSIDE", AND(BOOL("onward_ticket"), LTE("stay_hours", 72)),
            title="Выход в город", modality="PERMISSION", action=ACTION_LAND,
            limits=(("Визовый режим", "Без визы по условной норме"), ("Максимум", "72 часа с момента въезда"),
                    ("Территория", "DEMO_REGION (фиксированная для этого примера)")))
    v = visa_rule("C-VISA", "DEMO_C", "ENTRY", "Виза в страну В")
    r = rule("RETURN", "DEMO_A", "RETURN_ENTRY", BOOL("return_document"), title="Документ для возвращения")
    c = cat("COMPLEX-CATALOG", (a, b1, b2, v, r),
          (("DEMO_B", "TRANSIT_AIRSIDE", ACTION_AIR), ("DEMO_B", "TRANSIT_LANDSIDE", ACTION_LAND)))
    f = visa_facts(visa_present=K(False), onward_ticket=K(True), stay_hours=K(12),
                 departure_document=K(True), return_document=K(True))
    out = []
    for id, ev, action, br in [
        ("C01", "TRANSIT_AIRSIDE", ACTION_AIR, "B-AIR"), ("C02", "TRANSIT_LANDSIDE", ACTION_LAND, "B-CITY")]:
        events = (Event("01-departure", "DEMO_A", "DEPARTURE", DAY),
                Event("02-transit", "DEMO_B", ev, DAY),
                Event("03-entry", "DEMO_C", "ENTRY", D("2027-03-16")),
                Event("04-return-transit", "DEMO_D", "TRANSIT_AIRSIDE", D("2027-03-25")),
                Event("05-return", "DEMO_A", "RETURN_ENTRY", D("2027-03-25")))
        s = Scenario(id, events, f)
        covered = frozenset({("DEMO_A", "DEPARTURE"), ("DEMO_B", ev), ("DEMO_C", "ENTRY"), ("DEMO_A", "RETURN_ENTRY")})
        out.append(Case(id, "complex", "Полный условный маршрут: "+("без выхода" if id == "C01" else "с выходом в город"), s, c,
            {("01-departure", "DEPART"):selected("DEPART-V1", T),
             ("02-transit", br):selected(br+"-V1", T, "PERMISSION"),
             ("03-entry", "C-VISA"):selected("C-VISA-V1", F),
             ("05-return", "RETURN"):selected("RETURN-V1", T)},
            (("02-transit", action, AVAILABLE),), covered,
            (("01-departure", "CHECKED"), ("02-transit", "CHECKED"), ("03-entry", "OBSTACLE"),
             ("04-return-transit", "UNCONFIRMED"), ("05-return", "CHECKED"))))
    return out

CASES = tuple(make_transit_cases()+make_document_cases()+make_complex())
REPLAYS = tuple(make_replays())

def route_view(case, rows, ops):
    """Single-plan aggregation, no percentage; coverage is explicitly provided."""
    out = []
    for e in case.scenario.events:
        rs = [x for x in rows if x.event_id == e.id]
        os = [x for x in ops if x.event_id == e.id]
        obstacle = any(x.outcome in {"OBLIGATION_NOT_MET", "PROHIBITION_TRIGGERED"} for x in rs)
        obstacle = obstacle or any(x.status in {"CONDITIONS_NOT_MET", "PROHIBITED_BY_CHECKED_RULE"} for x in os)
        uncertain = ((e.country, e.event_type) not in case.event_coverage or e.when is None
                   or any(x.outcome == "UNRESOLVED" for x in rs)
                   or any(x.status in {"UNCONFIRMED", "CONFLICT", "NO_PERMISSION_ESTABLISHED"} for x in os)
                   or any(x.rule_id is None and x.outcome == "UNRESOLVED" for x in rows))
        status = "OBSTACLE" if obstacle else "UNCONFIRMED" if uncertain or not rs else "CHECKED"
        out.append((e.id, status))
    return tuple(out)

def run_case(c):
    rows = assess(c.scenario, c.catalog)
    ops = tuple(opportunity(c.scenario, c.catalog, rows, e, a) for e, a, _ in c.expected_op)
    return rows, ops, route_view(c, rows, ops) if c.expected_route else ()

def run_replay(c):
    b, a = assess(c.scenario, c.before), assess(c.scenario, c.after)
    delta = compare(b, a)
    ops = tuple((opportunity(c.scenario, c.before, b, e, action), opportunity(c.scenario, c.after, a, e, action))
              for e, action, _, _ in c.expected_ops)
    return b, a, delta, ops

# JSON input snapshots are included so outputs can be audited.
def dump(x):
    if isinstance(x, frozenset):
        return sorted(x, key=repr)
    return json_default(x)

def main():
    report = ["WeGo v0.3 — расширенная демонстрация. Все правила, страны и источники вымышленные.",
            "Это авторские сценарии, НЕ независимый эксперимент. Не использовать для реальных поездок."]
    payload = {"scope":"synthetic author-designed demonstration", "cases":[], "replays":[]}
    route_names = {"CHECKED":"По проверенным условиям препятствий не выявлено",
                 "OBSTACLE":"Выявлено обязательное действие или препятствие",
                 "UNCONFIRMED":"Недостаточно данных для подтверждения"}
    for c in CASES:
        rows, ops, route = run_case(c)
        report.append(f"\n{c.id}. {c.description}")
        for op in ops:
            report.append("  Возможность: "+OPPORTUNITIES[op.status])
        report.extend(render(r) for r in rows if r.event_id is not None or r.rule_id is None)
        if route:
            report.append("  Этапы маршрута:")
            report.extend("    "+id+": "+route_names[status]+
                          (" — покрытие каталога для события не установлено"
                           if (next(e for e in c.scenario.events if e.id == id).country,
                               next(e for e in c.scenario.events if e.id == id).event_type) not in c.event_coverage else "")
                          for id, status in route)
            report.append("  Итог: "+("Есть препятствие; непроверенные этапы сохраняются отдельно." if any(v == "OBSTACLE" for _, v in route)
                                     else "Оценка предварительная." if any(v == "UNCONFIRMED" for _, v in route)
                                     else "По проверенному набору препятствий не выявлено."))
        payload["cases"].append({"id":c.id, "group":c.group, "description":c.description,
            "input":asdict(c.scenario), "catalog":asdict(c.catalog),
            "event_coverage":c.event_coverage,
            "results":[asdict(r) for r in rows], "opportunities":[asdict(o) for o in ops], "route":route})
    for c in REPLAYS:
        b, a, d, ops = run_replay(c)
        report.append(f"\n{c.id}. {c.description}")
        report.append("  До:")
        report.extend(render(r) for r in b if r.event_id is not None)
        report.append("  После:")
        report.extend(render(r) for r in a if r.event_id is not None)
        for x in d:
            report.append("  Изменение "+str(x.key[1:])+": "+x.kind)
        for bo, ao in ops:
            report.append("  Возможность до/после: "+OPPORTUNITIES[bo.status]+" → "+OPPORTUNITIES[ao.status])
        payload["replays"].append({"id":c.id, "description":c.description, "input":asdict(c.scenario),
            "catalog_before":asdict(c.before), "catalog_after":asdict(c.after),
            "before":[asdict(r) for r in b], "after":[asdict(r) for r in a],
            "changes":[asdict(x) for x in d], "opportunities":[[asdict(bo), asdict(ao)] for bo, ao in ops]})
    out = Path(__file__).parent/"results"
    out.mkdir(exist_ok=True)
    (out/"expanded_demo.txt").write_text("\n".join(report)+"\n", encoding="utf-8")
    (out/"expanded_demo.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=dump)+"\n", encoding="utf-8")
    print(f"Generated {len(CASES)} scenarios and {len(REPLAYS)} snapshot replay scenarios.")

if __name__ == "__main__":
    main()
