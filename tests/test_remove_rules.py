"""Prove that scripts/remove_rules.py finds the rules and removes only one each time."""

import re
import runpy
from pathlib import Path

SCRIPT = runpy.run_path("scripts/remove_rules.py")
MIGRATION = """
create table door (color text not null, side text not null unique);
def downgrade
drop table door -- not null
"""


def test_each_copy_lacks_one_rule_and_keeps_the_way_back() -> None:
    copies = [each.text for each in SCRIPT["removals"]("0001.py", MIGRATION)]
    assert copies == [
        MIGRATION.replace("color text not null", "color text"),
        MIGRATION.replace("side text not null", "side text"),
        MIGRATION.replace(" unique", ""),
    ]


def test_every_kind_of_rule_is_found_in_the_migrations() -> None:
    migrations = "".join(
        file.read_text().split("def downgrade")[0]
        for file in Path(SCRIPT["MIGRATIONS"]).glob("*.py")
    )
    lost = [rule for rule in SCRIPT["RULES"] if not re.search(rule, migrations)]
    assert lost == []
