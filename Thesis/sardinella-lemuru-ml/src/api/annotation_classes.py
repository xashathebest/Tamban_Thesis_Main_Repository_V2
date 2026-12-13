"""Explicit source compatibility; original IDs/names remain in provenance."""
from src.preprocessing.audit_v7_exports import SOURCE_CLASSES

COLORS = ("#30a277", "#5dc887", "#b0d862", "#398fce", "#8d9dec", "#67c5df",
          "#dc9e31", "#efc063", "#ee834d", "#c95169", "#df75b8", "#9d76cf")
ALIASES = {"Class_C_Body": "Grade_C_Body", "Class_C_Head": "Grade_C_Head", "Class_C_Tail": "Grade_C_Tail"}


def compatibility(categories):
    result = {}
    names = {name: i for i, name in SOURCE_CLASSES.items()}
    for row in categories:
        original = row["name"]
        canonical = ALIASES.get(original, original)
        if canonical not in names or row["id"] in result:
            raise ValueError(f"Unsupported or duplicate source category: {row}")
        result[row["id"]] = {"source_id": row["id"], "source_name": original,
                             "class_id": names[canonical], "class_name": canonical}
    return result


def palette():
    return [{"id": i, "name": name, "part": name.rsplit("_", 1)[1],
             "grade": "Rejected" if name.startswith("Rejected") else "Class " + name.split("_")[1],
             "color": COLORS[i]} for i, name in SOURCE_CLASSES.items()]
