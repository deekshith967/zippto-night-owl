"""Bonus 3: Ask the Data. A question in English becomes one of the approved figures, or a refusal.

Section 10 of the design. It never writes or runs SQL, never calls an AI and never calculates.
Built-in rules turn the question into the same choice of filters that the Explore page uses, and
`dashboard.explore` gives the figure, so the two cannot disagree and small groups stay hidden.

Every word must be understood. The rules take out the phrases that they know. If anything else is
left but filler words, the question is refused and the words are named. So "orders in Delhi" gets
no figure, and not the one for all cities.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import pandas as pd

from nightowl import dashboard_views as views
from nightowl.config import CITY_MAP
from nightowl.dashboard import (
    ALL_CITIES,
    ALL_HOURS,
    DAY,
    EVERYONE,
    LAST_WEEK,
    LAUNCH_WEEK,
    METRICS,
    NIGHT,
    NIGHT_HOURS,
    SHOWN,
    Choice,
    Result,
    explore,
)

LONGEST = 300
NOT_THE_EFFECT = (
    "These are the orders of each group. They are not the effect of the fee: the groups differ in "
    "size, and users who never ordered are left out. The Experiment page shows the effect."
)
BY_WEEK, BY_PERIOD = "Week", "Night and day"
SINCE_LAUNCH, ALL_WEEKS = (LAUNCH_WEEK, LAST_WEEK), (1, LAST_WEEK)
HIGHEST, LOWEST = "Highest", "Lowest"
FORECAST, HABIT, ADVICE = "forecast", "habit", "decision"
MARGIN, DIRECT = "margin_per_order", "direct_contribution_per_order"

EXAMPLES = (
    "What is the margin per order at night by city?",
    "Average order value, night vs day",
    "Which city has the highest on-time rate at night?",
    "How many night orders were there each week?",
    "What is the refund rate?",
    "What is the forecast for the next four weeks?",
)


@dataclass(frozen=True)
class Spec:
    """What was understood. None means that the question did not say it."""

    metric: str | None = None  # of METRICS
    official: int | None = None  # a figure that only an official answer gives
    topic: str | None = None  # a bonus, or the recommendation: a page of its own
    city: str | None = None
    hours: str | None = None
    weeks: tuple[int, int] | None = None
    group: str | None = None
    by: str | None = None
    extreme: str | None = None


@dataclass(frozen=True)
class Reply:
    """What the page shows. `spec` is empty after a refusal."""

    text: str
    understood: str = ""
    table: pd.DataFrame | None = None
    notes: list[str] = field(default_factory=list)
    spec: Spec | None = None
    page: str = ""


class Refused(Exception):
    """The question gets no figure. The text says why."""


# --- From words to a choice --------------------------------------------------------------------

# Each figure that only exists as an official answer, for all cities and orders since launch.
OFFICIAL = {
    12: r"(night )?orders per (assigned )?user|lift"
    r"|effect of free( night)? delivery( on( night)? orders)?",
    9: r"refund rates?",
    10: r"duplicates?( order)?( rows?)?( were)?( removed)?",
    11: r"(raw )?(rows? |timestamps? )?(stamped )?(in )?utc( rows?| timestamps?)?",
    2: r"net gmv",
    3: r"night share( of( all)? orders)?"
    r"|(share|percent|percentage|%) of( all)? orders (are|is|come|placed)"
    r"( from| at| in)?( the)? night"
    r"|share of night orders",
    1: r"orders after cleaning|clean(ed)? orders",
}
TOPICS = {
    FORECAST: r"forecasts?|predict(ed|ion|ions)?|next (four|4) weeks",
    HABIT: r"habits?|night (users|customers) order more (during|in|by) (the )?day",
    ADVICE: r"recommend(ation|ations|ed)?|what should (we|zippto) do",
}
# The first that fits wins, so the longer phrases stand first.
METRIC_WORDS = {
    DIRECT: r"((direct )?contribution|margin)( per( night| day)? order)?"
    r" before( night)? store costs?"
    r"|direct contribution( per( night| day)? order)?",
    MARGIN: r"(contribution )?margins?( per( night| day)? order)?( after( night)? store costs?)?"
    r"|contribution( per( night| day)? order)?( after( night)? store costs?)?"
    r"|profit(able|s)?|(lose|earn|make) (money )?per( night| day)? order|(lose|make) money"
    r"|loss(es)?|lose|earn",
    "gmv_per_order": r"aov|average( night| day)? order (value|size)|gmv per( night| day)? order"
    r"|basket (size|value)",
    "on_time_pct": r"on[ -]time( delivery| deliveries)?( rate| %| percent| percentage| share)?",
    "repeat_rate_pct": r"repeat (order )?rate",
    "gmv": r"(total )?gmv",
}
ORDERS = r"((total )?number of |total |how many )?(delivered )?orders?"
SMALLEST_FIRST = r"most negative|lowest|least|worst|smallest"
LARGEST_FIRST = r"highest|most|best|largest|biggest"
GROUP_WORDS = {
    "free_delivery": r"(the )?free( night)? delivery( group| users)?|free group",
    "control": r"(the )?control( group| users)?|(the )?₹ ?25( delivery)?( fee)?( group| users)?",
}
BY_WORDS = {
    views.BY_CITY: r"(by|per|each|every|which|across|between)( the| all)? (city|cities)|cities",
    views.BY_HOURS: r"(by|per|each|every|which) (night )?hours?( band)?",
    views.BY_GROUP: r"(by|per|each|which)( experiment)? group|between( the)? groups",
    BY_WEEK: r"(by|per|each|every|which) week|week by week|weekly|over time",
}
FILLER = set(
    "a an the of for in on at to from by is are was were be been do does did what whats how much "  # noqa: SIM905
    "many show me tell give please compare compared versus vs and or with there we our us zippto "
    "it its that this which has have had can you i delivery order orders during".split()
)
FOLLOW_UP = re.compile(r"^(and|what about|how about|same for)\b")
NO_DAILY = re.compile(r"\b((per|each|every) (day|night)|by (day|night)|daily|nightly)\b(?! order)")
PEOPLE = re.compile(r"\b(customers?|users?|persons?|people|who|names?|phones?|emails?)\b")


def interpret(question: str, before: Spec | None = None) -> Spec:
    """The choice that a question asks for, or Refused. `before` is the last one, for follow-ups."""
    if len(question) > LONGEST:
        raise Refused(f"Please ask in at most {LONGEST} characters.")
    rest = _plain(question)
    if not rest:
        raise Refused("Please ask a question about the orders.")
    follows = bool(FOLLOW_UP.match(rest))
    rest = FOLLOW_UP.sub(" ", rest)
    if NO_DAILY.search(rest):
        raise Refused("There are no figures for single days or nights here. Ask by week.")
    spec, rest = _read(rest)
    _refuse_the_rest(rest)
    if follows and before is not None:
        spec = _joined(before, spec)
    return _complete(spec)


def _plain(question: str) -> str:
    text = question.lower().replace("\u2011", "-").replace("rs 25", "₹25").replace("rs. 25", "₹25")
    text = re.sub(r"[?!,;:\"'()*]|\.(?!\d)", " ", text)
    return " ".join(text.split())


def _read(rest: str) -> tuple[Spec, str]:
    """Take every known phrase out of the text, one kind after the other."""

    def take(pattern: str) -> re.Match[str] | None:
        nonlocal rest
        found = re.search(rf"(?<![\w₹%])(?:{pattern})(?![\w%])", rest)
        if found:
            rest = f"{rest[: found.start()]} | {rest[found.end() :]}"
        return found

    def take_all(pattern: str) -> int:
        times = 0
        while take(pattern):
            times += 1
        return times

    topics = [name for name, pattern in TOPICS.items() if take_all(pattern)]
    official = [number for number, pattern in OFFICIAL.items() if take_all(pattern)]
    metrics = [name for name, pattern in METRIC_WORDS.items() if take_all(pattern)]
    weeks = _weeks(take)
    by = [name for name, pattern in BY_WORDS.items() if take_all(pattern)]
    extremes = [
        name
        for name, pattern in ((LOWEST, SMALLEST_FIRST), (HIGHEST, LARGEST_FIRST))
        if take_all(pattern)
    ]
    groups = [name for name, pattern in GROUP_WORDS.items() if take_all(pattern)]
    cities = {CITY_MAP[name] for name in CITY_MAP if take_all(name)}
    hours = _hours(take, take_all)
    asked_for_orders = bool(take_all(ORDERS))
    if len(topics) + len(official) + len(metrics) > 1:
        raise Refused("Please ask for one figure at a time.")
    if not (topics or official or metrics) and asked_for_orders:
        metrics = ["orders"]

    several = {views.BY_CITY: cities, views.BY_GROUP: groups, BY_PERIOD: hours}
    by += [name for name, found in several.items() if len(found) > 1 and name not in by]
    if len(by) > 1:
        raise Refused(f"Please compare one thing at a time, not {' and '.join(by).lower()}.")
    if len(cities) in (2, 3):
        raise Refused("Please ask for one city, or for all of them “by city”.")
    if len(extremes) > 1:
        raise Refused("Please ask for the highest or for the lowest, not for both.")

    def only(found: set[str] | list[str]) -> str | None:
        return next(iter(found)) if len(found) == 1 else None

    spec = Spec(
        metric=metrics[0] if metrics else None,
        official=official[0] if official else None,
        topic=topics[0] if topics else None,
        city=only(cities),
        hours=only(hours),
        weeks=weeks,
        group=only(groups),
        by=by[0] if by else None,
        extreme=extremes[0] if extremes else None,
    )
    return spec, rest


def _weeks(take: Callable[[str], re.Match[str] | None]) -> tuple[int, int] | None:
    found = []
    if match := take(r"weeks? (\d+) ?(?:to|-|–|through) ?(?:week )?(\d+)"):
        found.append((int(match[1]), int(match[2])))
    while match := take(r"week (\d+)"):
        found.append((int(match[1]), int(match[1])))
    if take(r"before( the)? launch"):
        found.append((1, LAUNCH_WEEK - 1))
    if take(r"(since|after)( the)? launch"):
        found.append(SINCE_LAUNCH)
    if take(r"(in |over )?all( 16| sixteen)? weeks|(the )?whole period"):
        found.append(ALL_WEEKS)
    if len(found) > 1:
        raise Refused("Please ask for one period at a time, such as “weeks 9 to 12”.")
    if found and not 1 <= found[0][0] <= found[0][1] <= LAST_WEEK:
        raise Refused(f"The data covers weeks 1 to {LAST_WEEK}: 3 August to 22 November 2026.")
    return found[0] if found else None


def _hours(
    take: Callable[[str], re.Match[str] | None], take_all: Callable[[str], int]
) -> list[str]:
    found = []
    while match := take(r"(\d{1,2}) ?(am|pm)"):
        hour = int(match[1]) % 12
        if match[2] == "pm" or f"{hour:02d}" not in NIGHT_HOURS:
            raise Refused("Single hours can be asked for at night only: 12 am, 1 am, 2 am or 3 am.")
        found.append(f"{hour:02d}")
    if len(found) > 1:
        raise Refused("Please ask for one hour, or for all of them “by hour”.")
    whole = take_all(r"all hours|all day and night")
    night = take_all(r"(at |in the )?(night|nights|night-time|nighttime)")
    day = take_all(r"(in the |during the )?(day|days|daytime|day-time)")
    if found:
        return found  # "2 am at night" is one hour
    return [ALL_HOURS] if whole else [NIGHT] * bool(night) + [DAY] * bool(day)


def _refuse_the_rest(rest: str) -> None:
    if PEOPLE.search(rest):
        raise Refused(
            "Numbers of customers and anything about single customers are not shown, to protect "
            "their privacy."
        )
    if re.search(r"\bstores?\b", rest):
        raise Refused("Single stores are not answered here. The Explore page shows them.")
    unknown = [word for word in re.findall(r"[^\s|]+", rest) if word not in FILLER]
    if unknown:
        # Letters and digits only, so that nothing typed can become a link or a picture.
        words = [re.sub(r"[^\w₹%-]", "", word)[:20] for word in unknown[:5]]
        named = ", ".join(f"“{word}”" for word in words if word)
        raise Refused(
            f"I do not understand {named or 'the signs in it'}, so I give no figure rather than a "
            "wrong one."
        )


def _joined(before: Spec, new: Spec) -> Spec:
    """A follow-up such as "and in Mumbai?" keeps what it does not change."""
    figure = {"metric": new.metric, "official": new.official, "topic": new.topic}
    changes = figure if any(figure.values()) else {}
    names = ("city", "hours", "weeks", "group", "by", "extreme")
    changes |= {name: getattr(new, name) for name in names if getattr(new, name) is not None}
    chosen = {views.BY_CITY: new.city, BY_PERIOD: new.hours, views.BY_HOURS: new.hours}
    chosen |= {views.BY_GROUP: new.group, BY_WEEK: new.weeks}
    if new.by is None and chosen.get(before.by) is not None:
        changes |= {"by": None, "extreme": None}
    return replace(before, **changes)


def _complete(spec: Spec) -> Spec:
    """The filters that were not named, and what cannot be combined."""
    filters = (spec.city, spec.group, spec.by, spec.extreme, spec.weeks, spec.hours)
    if spec.topic or spec.official:
        # The official ones are fixed. Any filter but the one they have would be ignored.
        allowed = _fits_official(spec) if spec.official else spec.hours in (None, NIGHT, DAY)
        others = (spec.city, spec.group, spec.weeks) if spec.topic else ()
        if not allowed or any(others) or (spec.topic and (spec.by or spec.extreme)):
            raise Refused("This figure exists only as a whole, without other filters.")
        return spec
    if spec.metric is None:
        known = "a filter, but no figure" if any(filters) else "no figure"
        raise Refused(
            f"I found {known} in the question. Name one, such as orders, average order value, "
            "margin or on-time rate."
        )
    if spec.extreme and not spec.by:
        raise Refused("Say what to compare, such as “which city” or “which week”.")
    if spec.by == views.BY_HOURS and spec.hours in NIGHT_HOURS:
        raise Refused("Please ask for one hour, or for all of them “by hour”.")
    by_night = spec.metric in (MARGIN, "repeat_rate_pct") or spec.by == views.BY_GROUP
    return replace(
        spec,
        city=spec.city or ALL_CITIES,
        hours=spec.hours or (NIGHT if by_night else ALL_HOURS),
        weeks=spec.weeks or SINCE_LAUNCH,
        group=spec.group or EVERYONE,
    )


def _fits_official(spec: Spec) -> bool:
    """Only the filters that the official question has itself, or none."""
    weeks = ALL_WEEKS if spec.official in (1, 10, 11) else SINCE_LAUNCH
    by = {2: views.BY_CITY, 9: BY_PERIOD, 12: views.BY_GROUP}.get(spec.official)
    hours = {3: (NIGHT,), 9: (NIGHT, DAY), 12: (NIGHT,)}.get(spec.official, ())
    return (
        spec.city is None
        and spec.extreme is None
        and spec.weeks in (None, weeks)
        and spec.by in (None, by)
        and spec.hours in (None, *hours)
        and (spec.group is None or spec.official == 12)
    )


# --- From a choice to an answer ------------------------------------------------------------------


def reply(question: str, results: views.Saved, before: Spec | None = None) -> Reply:
    """The answer to one question. A question that is not understood gets a reason instead."""
    asked = _plain(question)
    for number, entry in results.answers.items():
        if asked == _plain(entry["question"]):  # word for word, also with its long explanation
            return _official(number, results, Spec(official=number))
    try:
        spec = interpret(question, before)
    except Refused as reason:
        return Reply(str(reason))
    if spec.topic:
        return Reply("This has a page of its own.", spec=spec, page=spec.topic)
    if spec.official:
        return _official(spec.official, results, spec)
    return _explored(spec, results)


def _official(number: int, results: views.Saved, spec: Spec) -> Reply:
    entry = results.answers[number]
    return Reply(
        entry["answer"],
        f"Official question {number}: {entry['question']}",
        notes=[entry["definition"], *([entry["note"]] if entry["note"] else [])],
        spec=spec,
    )


def _explored(spec: Spec, results: views.Saved) -> Reply:
    choice = Choice(spec.city, spec.hours, *spec.weeks, spec.group)
    metric = METRICS[spec.metric]
    without = views.BY_HOURS if spec.by == BY_PERIOD else "Weeks" if spec.by == BY_WEEK else ""
    named = views.describe(choice, without or spec.by or "")
    understood = f"{metric.name}{f', by {spec.by.lower()}' if spec.by else ''} · {named}"
    rows = _rows(spec, choice, results)
    text = _headline(spec, rows)
    notes = (
        [
            f"{metric.numerator}. Divided by: {metric.denominator[0].lower()}"
            f"{metric.denominator[1:]}."
        ]
        if metric.bottom
        else [f"{metric.numerator}."]
    )
    notes += views.reasons(rows, spec.metric)
    if spec.group != EVERYONE or spec.by == views.BY_GROUP:
        notes.append(NOT_THE_EFFECT)
    if number := _official_number(spec):
        entry = results.answers[number]
        notes.append(f"Official answer to question {number}: {entry['answer']}.")
        notes += [entry["note"]] if entry["note"] else []
    return Reply(text, understood, _table(spec, rows), notes, spec)


def _rows(spec: Spec, choice: Choice, results: views.Saved) -> list[tuple[str, Result]]:
    if spec.by is None:
        return [("Result", explore(results.tables, choice))]
    if spec.by == BY_WEEK:
        return [(f"Week {week}", found) for week, found in views.by_week(results.tables, choice)]
    if spec.by == BY_PERIOD:
        return [
            (views.HOUR_NAMES[hours], explore(results.tables, replace(choice, hours=hours)))
            for hours in (NIGHT, DAY)
        ]
    return views.compare(results.tables, choice, spec.by)


def _headline(spec: Spec, rows: list[tuple[str, Result]]) -> str:
    name = METRICS[spec.metric].name
    values = [(getattr(result, spec.metric), row, result) for row, result in rows]
    known = [value for value in values if value[0] is not None]
    if spec.by is None:
        result = rows[0][1]
        if result.status != SHOWN:
            return result.status
        said = f"{name}: {views.value_text(spec.metric, result)}"
        if spec.metric == MARGIN and result.margin_per_order is None:
            said += f". {METRICS[DIRECT].name}: {views.value_text(DIRECT, result)}"
        return said
    if not spec.extreme:
        return f"{name}, by {spec.by.lower()}"
    if len(known) < len(values):
        return "Some of the values are not shown, so I cannot say which is the highest or lowest."
    pick = max if spec.extreme == HIGHEST else min
    value, row, result = pick(known, key=lambda entry: entry[0])
    shown = views.value_text(spec.metric, result)
    ties = [name for _, name, other in known if views.value_text(spec.metric, other) == shown]
    return f"{spec.extreme}: {' and '.join(ties)}, {shown}"


def _table(spec: Spec, rows: list[tuple[str, Result]]) -> pd.DataFrame | None:
    if spec.by is None:
        return None
    shown = list(dict.fromkeys([*([DIRECT] if spec.metric == MARGIN else []), spec.metric]))
    shown += ["orders"] if spec.metric != "orders" else []
    return pd.DataFrame(
        [
            {spec.by: name}
            | {METRICS[metric].name: views.value_text(metric, result) for metric in shown}
            for name, result in rows
        ]
    )


def _official_number(spec: Spec) -> int | None:
    """The official question with exactly this choice, if there is one."""
    if spec.city != ALL_CITIES or spec.group != EVERYONE:
        return None
    if (spec.metric, spec.hours, spec.weeks, spec.by) == ("orders", ALL_HOURS, ALL_WEEKS, None):
        return 1
    if spec.weeks != SINCE_LAUNCH:
        return None
    if spec.by == BY_PERIOD:
        return {"gmv_per_order": 4, "on_time_pct": 5, MARGIN: 6}.get(spec.metric)
    if spec.hours != NIGHT:
        return None
    return {(MARGIN, views.BY_CITY): 7, ("repeat_rate_pct", None): 8}.get((spec.metric, spec.by))
