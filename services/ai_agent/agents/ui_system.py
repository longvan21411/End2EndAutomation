"""Conservative source candidates. Never simulate CSS cascade or evaluate JSX."""

import re
from collections import defaultdict

import tinycss2 as css
from psycopg.types.json import Jsonb

from ..git.providers import Unavailable
from ..rag import design, retrieve
from ..runner.broker import digest
from . import ui_profile

SKILLS = {
    "ui_design_system": "Inventory design conventions and deviations.",
    "ui_design_tokens": "Resolve static custom properties and propose token candidates.",
    "ui_layout_analysis": "Compare spacing, alignment and layer order.",
    "ui_color_analysis": "Compare literal foreground and background colors.",
    "ui_typography_analysis": "Compare type, line height and line length.",
    "ui_component_analysis": "Locate component variants and interactive selectors.",
}
GROUPS = {
    "ui_layout_analysis": "margin padding gap align-items justify-content z-index",
    "ui_color_analysis": "color background background-color border-color fill stroke",
    "ui_typography_analysis": "font-size font-weight line-height max-width letter-spacing",
}
VALUE = re.compile(r"(?:#[a-fA-F0-9]{3,8}|-?\d*\.?\d+(?:rem|em|px|ch|%)?|[a-z-]{1,40})")
VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*(.+))?\)")


def resolve(value, definitions, seen=()):
    if len(seen) >= 12:
        return None
    if VALUE.fullmatch(value):
        return value
    match = VAR.fullmatch(value)
    if not match or match[1] in seen:
        return None
    name, fallback = match.groups()
    if name in definitions:
        value = definitions[name]
    else:
        value = fallback
    return resolve(value.strip(), definitions, (*seen, name)) if value else None


def analyze(contents, skill, rules):
    facts = []
    components = []
    definitions = defaultdict(dict)
    unsupported = 0
    for path, text in sorted(contents.items()):
        if len(facts) >= 512 or len(components) >= 128:
            unsupported += 1
            break
        if not path.endswith(".css"):
            for match in re.finditer(r"<([A-Z]\w{0,50})\b([^<>]{0,500})>", text):
                if len(components) >= 128:
                    unsupported += 1
                    break
                props = match[2]
                components.append(
                    {
                        "path": path,
                        "line": text.count("\n", 0, match.start()) + 1,
                        "component": match[1],
                        "variants": re.findall(
                            r"""\b(?:variant|size)=['"]([\w-]{1,32})['"]""", props
                        ),
                        "states": re.findall(r"\b(disabled|checked|active|loading)\b", props),
                    }
                )
            continue
        try:
            for block in css.parse_stylesheet(text, skip_comments=True, skip_whitespace=True):
                if len(facts) >= 512:
                    unsupported += 1
                    break
                if block.type != "qualified-rule":
                    unsupported += 1
                    continue
                selector = css.serialize(block.prelude).strip()
                if not re.fullmatch(r"""[\w.#:\[\]="'> -]{1,100}""", selector):
                    unsupported += 1
                    continue
                states = re.findall(
                    r":(hover|focus-visible|focus|disabled|active|checked)\b", selector
                )
                if states and len(components) < 128:
                    components.append(
                        {
                            "path": path,
                            "line": block.source_line,
                            "component": selector,
                            "states": states,
                            "variants": [],
                        }
                    )
                for decl in css.parse_declaration_list(
                    block.content, skip_whitespace=True, skip_comments=True
                ):
                    if len(facts) >= 512:
                        unsupported += 1
                        break
                    if decl.type != "declaration" or not re.fullmatch(r"[\w-]{1,80}", decl.name):
                        unsupported += 1
                        continue
                    value = css.serialize(decl.value).strip()
                    if (
                        len(value) > 120
                        or not re.fullmatch(r"[\w.,#%() -]+", value)
                        or not (VALUE.fullmatch(value) or VAR.fullmatch(value))
                    ):
                        value = None
                    facts.append(
                        {
                            "path": path,
                            "line": decl.source_line,
                            "selector": selector,
                            "property": decl.name,
                            "value": value,
                        }
                    )
                    if decl.name.startswith("--"):
                        scope = definitions[path, selector]
                        scope[decl.name] = None if decl.name in scope else value
        except (RecursionError, ValueError, TypeError):
            unsupported += 1
    candidates = defaultdict(list)
    deviations = []
    rows = []
    for fact in facts:
        path, selector, name = fact["path"], fact["selector"], fact["property"]
        value = resolve(
            fact["value"] or "", definitions[path, ":root"] | definitions[path, selector]
        )
        if value is None:
            unsupported += 1
        if skill == "ui_component_analysis" or (
            skill in GROUPS and name not in GROUPS[skill].split()
        ):
            continue
        fact["resolved"] = value
        rows.append(fact)
        if not value:
            continue
        candidates[value].append(len(rows) - 1)
        rule = rules.get("css." + name)
        if rule and value not in rule["values"] and selector not in rule["exceptions"]:
            deviations.append({"rule": rule, "source": fact, "fingerprint": digest([rule, fact])})
    return {
        "facts": rows,
        "unsupported": unsupported,
        "deviations": deviations,
        "components": components if skill in {"ui_design_system", "ui_component_analysis"} else [],
        "proposed_tokens": [
            {
                "candidate": "--candidate-" + digest(value)[:10],
                "value": value,
                "fact_indices": indices,
            }
            for value, indices in sorted(candidates.items())
            if len(indices) > 1
        ],
    }


def scales(db, owner, agent, version):
    if not design.permitted(agent):
        return {}, "No assigned design guidance access."
    selected, notice = design.select(
        retrieve.design_rows(db, owner, agent, version), agent, "project", ""
    )
    rules = {}
    for row in sorted(selected, key=lambda r: str(r["document_id"])):
        key = row["design"]["rule"]
        if key.startswith("css."):
            values, _, exceptions = row["design"]["value"].partition("|")
            rules[key] = {
                "key": key,
                "version": row["version"],
                "document": str(row["document_id"]),
                "revision": row["revision"],
                "values": values.split(","),
                "exceptions": exceptions.split(","),
            }
    return rules, notice or (None if rules else "No approved project scales.")


def inspect(db, owner, subject, agent, request, config, skill, version):
    if skill not in SKILLS or not agent.can("ui_ux", skill):
        raise Unavailable
    profile, contents, snapshot = ui_profile.profile(db, owner, subject, agent, request, config)
    rules, notice = scales(db, owner, agent, version)
    report = analyze(contents, skill, rules)
    report.update(
        profile_id=profile["profile_id"],
        revision=snapshot.sha,
        skill=skill,
        version=1,
        limitations=[
            *profile["limitations"],
            "static_candidates_only",
            "cascade_and_images_unobserved",
        ],
        notice=notice,
    )
    fingerprint = digest(report)
    snapshot.check()
    if scales(db, owner, agent, version) != (rules, notice):
        raise Unavailable
    db.execute(
        """INSERT INTO ai_ui_design_systems(fingerprint,profile_id,report)
        VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""",
        (fingerprint, profile["profile_id"], Jsonb(report)),
    )
    return dict(report, fingerprint=fingerprint)
