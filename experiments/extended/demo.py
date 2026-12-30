"""Reproducible, synthetic-only demonstrations for discussion, not independent evidence."""
from __future__ import annotations

from dataclasses import asdict
from datetime import date
from pathlib import Path
import json

from wego_engine import (Fact, Event, TRUE, EQ, AND, BOOL, LTE, MONTHS, IN,
                         Rule, Version, Catalog, Scenario, assess, opportunity,
                         compare, json_default)

D = date.fromisoformat
K = Fact.known
DAY = D("2027-03-15")
START = D("2027-01-01")
UPDATE = D("2027-02-01")
ACTION_LAND = "EXIT_TO_CITY"
ACTION_AIR = "STAY_AIRSIDE"


def passport_catalog(updated):
    old_id = "PASSPORT-OLD-CLOSED" if updated else "PASSPORT-OLD-OPEN"
    old = Version(old_id, START, UPDATE if updated else None, TRUE(), MONTHS("passport_expiry", 3),
                  source="DEMO-PUBLICATION-A-OLD",
                  conditions=("Паспорт действует не менее 3 календарных месяцев на дату въезда.",),
                  limitations=(("Минимальный остаточный срок", "3 календарных месяца"),),
                  remediation="Обновить паспорт до въезда и повторить проверку.")
    new = Version("PASSPORT-NEW", UPDATE, None, TRUE(), MONTHS("passport_expiry", 6),
                  source="DEMO-PUBLICATION-A-NEW",
                  conditions=("Паспорт действует не менее 6 календарных месяцев на дату въезда.",),
                  limitations=(("Минимальный остаточный срок", "6 календарных месяцев"),),
                  remediation="Обновить паспорт до въезда и повторить проверку.")
    versions = (old, new) if updated else (old,)
    rule = Rule("PASSPORT", "DEMO_A", "ENTRY", versions, "Срок действия паспорта")
    return Catalog("CATALOG-2" if updated else "CATALOG-1", (rule,),
                   frozenset(v.id for v in versions))


def transit_catalog():
    air = Rule("TRANSIT-AIR", "DEMO_B", "TRANSIT_AIRSIDE", (
        Version("AIR-V1", START, None, EQ("citizenship", "DEMO_X"),
                BOOL("onward_ticket"), source="DEMO-PUBLICATION-B-AIR",
                conditions=("Подтверждённый билет на следующий рейс.",),
                limitations=(("Визовый режим", "Без оформления транзитной визы по условной норме"),
                            ("Территория", "Транзитная зона аэропорта")),
                remediation="Подтвердить билет на следующий рейс."),
        ), "Пересадка без выхода", "PERMISSION", ACTION_AIR)
    land = Rule("TRANSIT-LAND", "DEMO_B", "TRANSIT_LANDSIDE", (
        Version("LAND-V1", START, None, EQ("citizenship", "DEMO_X"),
                AND(LTE("stay_hours", 72), IN("region", ("DEMO_REGION",)),
                    BOOL("onward_ticket"), MONTHS("passport_expiry", 3)),
                source="DEMO-PUBLICATION-B-LAND",
                conditions=("Подтверждённый билет в третью страну.",
                            "Паспорт действует не менее 3 календарных месяцев на дату въезда.",
                            "Пребывание в условном разрешённом регионе."),
                limitations=(("Визовый режим", "Без оформления визы по условной норме"),
                            ("Предельное пребывание", "72 часа с момента въезда"),
                            ("Территория", "DEMO_REGION — условный разрешённый регион"),
                            ("Цель", "Транзит")),
                remediation="Проверить и выполнить указанные условия либо выбрать пересадку без выхода."),
        ), "Выход в город", "PERMISSION", ACTION_LAND)
    banned = Rule("LAND-RESTRICTION", "DEMO_B", "TRANSIT_LANDSIDE", (
        Version("BAN-V1", START, None, TRUE(), BOOL("entry_ban"),
                source="DEMO-PUBLICATION-B-RESTRICTION",
                conditions=("При наличии отдельного запрета на въезд выход в город недоступен.",),
                remediation="Не включать выход в город в маршрут до разрешения вопроса о запрете."),
        ), "Отдельный запрет на въезд", "PROHIBITION", ACTION_LAND)
    rules = (air, land, banned)
    return Catalog("TRANSIT-CATALOG", rules, frozenset(v.id for r in rules for v in r.versions),
                  frozenset({("DEMO_B", "TRANSIT_AIRSIDE", ACTION_AIR),
                             ("DEMO_B", "TRANSIT_LANDSIDE", ACTION_LAND)}))


def transit_scenarios(**overrides):
    facts = {"citizenship":K("DEMO_X"), "onward_ticket":K(True),
             "stay_hours":K(12), "region":K("DEMO_REGION"),
             "passport_expiry":K(D("2027-07-15")), "entry_ban":K(False)}
    facts.update(overrides)
    return (Scenario("airside", (Event("transit-air", "DEMO_B", "TRANSIT_AIRSIDE", DAY),), facts),
            Scenario("landside", (Event("transit-land", "DEMO_B", "TRANSIT_LANDSIDE", DAY),), facts))


def visa_catalog():
    rule = Rule("VISA", "DEMO_A", "ENTRY", (
        Version("VISA-V1", START, None, EQ("citizenship", "DEMO_X"), BOOL("visa"),
                exception=BOOL("exempt_permit"), source="DEMO-PUBLICATION-A-VISA",
                conditions=("Для граждан DEMO_X требуется виза, кроме обладателей условного освобождающего документа.",),
                remediation="Оформить подходящую визу до въезда."),
        ), "Въездная виза")
    return Catalog("VISA-CATALOG", (rule,), frozenset({"VISA-V1"}))


def visa_scenario(label, exemption):
    return Scenario(label, (Event("entry", "DEMO_A", "ENTRY", DAY),),
                    {"citizenship":K("DEMO_X"), "visa":K(False), "exempt_permit":exemption})


LABELS = {"passport_expiry":"Окончание срока действия паспорта",
          "onward_ticket":"Подтверждённый билет",
          "stay_hours":"Продолжительность пребывания, часы",
          "region":"Регион пребывания", "entry_ban":"Отдельный запрет на въезд",
          "exempt_permit":"Освобождающий документ", "visa":"Подходящая виза",
          "citizenship":"Гражданство", "event.date":"Дата события"}
MESSAGES = {
    "OBLIGATION_MET":"Выполнено по имеющимся сведениям",
    "OBLIGATION_NOT_MET":"Не выполнено",
    "PERMISSION_CONDITIONS_MET":"Условия данного разрешения выполнены",
    "PERMISSION_CONDITIONS_NOT_MET":"Условия данного разрешения не выполнены",
    "PROHIBITION_TRIGGERED":"Выявлен применимый запрет",
    "PROHIBITION_NOT_TRIGGERED":"По этому правилу запрет не выявлен",
    "NOT_APPLICABLE":"Конкретное требование неприменимо",
    "UNRESOLVED":"Не удалось получить однозначный результат",
}
OPPORTUNITIES = {
    "AVAILABLE_UNDER_CHECKED_RULES":"Возможность доступна по проверенному условному набору",
    "UNCONFIRMED":"Возможность не удалось подтвердить",
    "CONDITIONS_NOT_MET":"Условия возможности не выполнены",
    "PROHIBITED_BY_CHECKED_RULE":"Обнаружен установленный запрет по условному правилу",
    "CONFLICT":"Противоречие между разрешением и запретом — требуется проверка",
    "NO_PERMISSION_ESTABLISHED":"Подтверждённое разрешение не найдено; это не равнозначно запрету",
}
REASONS = {"EVENT_DATE_UNKNOWN":"Не указана дата события.",
           "APPLICABILITY_UNKNOWN":"Не хватает данных для определения применимости.",
           "POTENTIAL_OVERLAP":"Возможно пересечение применимых версий.",
           "VERSION_OVERLAP":"Несколько версий определены как применимые.",
           "NO_APPROVED_VERSION_ON_DATE":"В каталоге нет утверждённой версии на дату события.",
           "NO_APPROVED_VERSIONS":"Нет допущенных версий требования.",
           "ROUTE_INCOMPLETE":"Маршрут заполнен не полностью.",
           "EVENT_MATCH_UNKNOWN":"Не определена область события.",
           "NO_APPLICABLE_VERSION":"По имеющимся данным условия применимости не выполнены либо действует исключение."}


def friendly_value(v):
    if type(v) is bool:
        return "да" if v else "нет"
    if v is None:
        return "не указано"
    return str(v)


TRUTH_TEXT = {"TRUE":"выполняется", "FALSE":"не выполняется", "UNKNOWN":"не удалось проверить"}
RELATION_TEXT = {"=":"равно", ">=":"не меньше", "<=":"не больше", "IN":"входит в список"}

def render(result):
    lines = [f"{result.title or 'Маршрут'}: {MESSAGES[result.outcome]}"]
    if result.event_date:
        lines.append(f"  Дата проверки условия: {result.event_date.isoformat()}")
    if result.reason in REASONS:
        lines.append("  Почему: "+REASONS[result.reason])
    elif result.determination == "ERROR" or result.check == "ERROR":
        lines.append("  Техническая ошибка: "+result.reason)
    for t in result.trace:
        if t.stage == "EXCEPTION" and t.key:
            lines.append(f"  Исключение: {LABELS.get(t.key, t.key)} — {friendly_value(t.actual)}; условие {TRUTH_TEXT[t.status]}")
        if t.stage == "PREDICATE" and t.key:
            val = friendly_value(t.actual)
            target = friendly_value(t.expected)
            lines.append(f"  Проверка: {LABELS.get(t.key, t.key)} — {val}; условие: {RELATION_TEXT.get(t.relation, t.relation)} {target} — {TRUTH_TEXT[t.status]}")
    for name, value in result.limitations:
        lines.append(f"  {name}: {value}")
    for cond in result.conditions:
        lines.append(f"  Условие: {cond}")
    if result.missing_facts:
        lines.append("  Уточнить: "+", ".join(LABELS.get(k, k) for k in result.missing_facts))
    if result.remediation:
        lines.append("  Действие: "+result.remediation)
    if result.source_refs:
        lines.append("  Источник (вымышленный): "+", ".join(result.source_refs))
    lines.append(f"  Снимок: {result.snapshot_id}; версия: {result.version_id or 'не выбрана'}")
    return "\n".join(lines)


def main():
    report = ["WeGo — ДЕМОНСТРАЦИЯ (ВСЕ ПРАВИЛА ВЫМЫШЛЕННЫЕ)",
            "Это не юридическая консультация, не проверка фактических правил и не независимый эксперимент."]
    payload = {"scope":"synthetic demonstration", "transit":[], "visa":[], "reassessment":[]}
    cat = transit_catalog()
    report.append("\n1. ПЕРЕСАДКА: обе альтернативы без предварительного вопроса пользователю")
    for sc, act in zip(transit_scenarios(), (ACTION_AIR, ACTION_LAND)):
        event = sc.events[0]
        rows = assess(sc, cat)
        op = opportunity(sc, cat, rows, event.id, act)
        report.append(f"\n{'Пересадка без выхода из транзитной зоны' if act == ACTION_AIR else 'Выход в город'}: {OPPORTUNITIES[op.status]}")
        for r in rows:
            if r.event_id == event.id:
                report.append(render(r))
        if act == ACTION_LAND:
            report.append("  12 часов пересадки не превышают условный максимум 72 часа. Возможность фактически посетить город за время пересадки не проверена: необходимо учитывать пограничный контроль и время в пути.")
        payload["transit"].append({"opportunity":asdict(op), "results":[asdict(r) for r in rows]})
    report.append("\n2. ВИЗА: явное исключение и неизвестный факт")
    cat = visa_catalog()
    for label, ex in (("permit_known_yes", K(True)), ("permit_known_no", K(False)), ("permit_unknown", Fact.missing())):
        sc = visa_scenario(label, ex)
        rows = assess(sc, cat)
        report.append(f"\n{label}\n"+render(rows[0]))
        payload["visa"].append({"scenario":label, "results":[asdict(r) for r in rows]})
    report.append("\n3. ПЕРЕОЦЕНКА: новое условное требование (3 → 6 месяцев с 01.02.2027)")
    for label, when, expiry in (("early", "2027-01-15", "2027-07-15"),
                              ("affected", "2027-03-15", "2027-07-15"),
                              ("still_valid", "2027-03-15", "2027-11-15"),
                              ("missing", "2027-03-15", None)):
        sc = Scenario(label, (Event("entry", "DEMO_A", "ENTRY", D(when)),),
                    {"passport_expiry": K(D(expiry)) if expiry else Fact.missing()})
        before = assess(sc, passport_catalog(False))
        after = assess(sc, passport_catalog(True))
        delta = compare(before, after)
        report.append(f"\n{label}: въезд {when}, паспорт до {expiry or 'не указано'}")
        report.append("  До: "+render(before[0]))
        report.append("  После: "+render(after[0]))
        report.append("  Изменение: "+(", ".join(d.kind for d in delta) or "нет"))
        report.append("  Новое установленное препятствие: "+("да" if before[0].outcome == "OBLIGATION_MET" and after[0].outcome == "OBLIGATION_NOT_MET" else "нет"))
        payload["reassessment"].append({"scenario":label, "before":[asdict(r) for r in before],
                 "after":[asdict(r) for r in after], "changes":[asdict(d) for d in delta]})
    out = Path(__file__).parent/"results"
    out.mkdir(exist_ok=True)
    (out/"demo.txt").write_text("\n".join(report)+"\n", encoding="utf-8")
    (out/"demo.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=json_default)+"\n", encoding="utf-8")
    print("\n".join(report))

if __name__ == "__main__":
    main()
