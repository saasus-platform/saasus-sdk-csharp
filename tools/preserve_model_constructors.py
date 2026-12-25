#!/usr/bin/env python3
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Sequence, Tuple


class TransformError(RuntimeError):
    pass


@dataclass(frozen=True)
class ParameterRule:
    name: str
    property_name: str
    replacement: Optional[str]
    description: str


@dataclass(frozen=True)
class ModelRule:
    file: str
    class_name: str
    parameters: Tuple[ParameterRule, ...]


def load_manifest(path: Path) -> List[ModelRule]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TransformError(f"failed to read {path}: {exc}") from exc

    if data.get("version") != 1:
        raise TransformError(f"{path}: unsupported manifest version")

    models = []
    seen_models = set()
    seen_parameters = set()
    for index, model in enumerate(data.get("models", [])):
        location = f"{path}: models[{index}]"
        if not isinstance(model.get("file"), str) or not model["file"]:
            raise TransformError(f"{location}: file must be a non-empty string")
        relative_file = PurePosixPath(model["file"])
        if (
            relative_file.is_absolute()
            or ".." in relative_file.parts
            or not relative_file.parts
            or relative_file.parts[0] != "generated"
        ):
            raise TransformError(f"{location}: file must be a relative path under generated/")
        if not isinstance(model.get("class"), str) or not re.fullmatch(
            r"[A-Za-z_][A-Za-z0-9_]*", model["class"]
        ):
            raise TransformError(f"{location}: class must be a C# class identifier")
        if model["file"] in seen_models:
            raise TransformError(f"{location}: duplicate model file {model['file']}")
        seen_models.add(model["file"])

        raw_parameters = model.get("parameters")
        if not isinstance(raw_parameters, list) or not raw_parameters:
            raise TransformError(f"{location}: parameters must be a non-empty list")

        parameters = []
        for parameter_index, parameter in enumerate(raw_parameters):
            parameter_location = f"{location}.parameters[{parameter_index}]"
            name = parameter.get("name")
            property_name = parameter.get("property")
            replacement = parameter.get("replacement")
            description = parameter.get("description", "")
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                raise TransformError(f"{parameter_location}: name must be a C# parameter identifier")
            if not isinstance(property_name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", property_name):
                raise TransformError(f"{parameter_location}: property must be a C# property identifier")
            if replacement is not None and not isinstance(replacement, str):
                raise TransformError(f"{parameter_location}: replacement must be a string")
            if not isinstance(description, str):
                raise TransformError(f"{parameter_location}: description must be a string")
            key = (model["file"], name)
            if key in seen_parameters:
                raise TransformError(f"{parameter_location}: duplicate parameter {name}")
            seen_parameters.add(key)
            parameters.append(ParameterRule(name, property_name, replacement, description))
        models.append(ModelRule(model["file"], model["class"], tuple(parameters)))
    return models


def skip_string_or_char(text: str, start: int) -> int:
    if text.startswith('@"', start):
        index = start + 2
        while index < len(text):
            if text[index] == '"':
                if index + 1 < len(text) and text[index + 1] == '"':
                    index += 2
                    continue
                return index + 1
            index += 1
        return len(text)

    quote = text[start]
    index = start + 1
    while index < len(text):
        if text[index] == "\\":
            index += 2
            continue
        if text[index] == quote:
            return index + 1
        index += 1
    return len(text)


def split_top_level_commas(text: str) -> List[str]:
    parts = []
    start = 0
    parentheses = brackets = braces = angles = 0
    index = 0
    while index < len(text):
        ch = text[index]
        if ch in ('"', "'") or text.startswith('@"', index):
            index = skip_string_or_char(text, index)
            continue
        if ch == "(":
            parentheses += 1
        elif ch == ")":
            parentheses -= 1
        elif ch == "[":
            brackets += 1
        elif ch == "]":
            brackets -= 1
        elif ch == "{":
            braces += 1
        elif ch == "}":
            braces -= 1
        elif ch == "<":
            angles += 1
        elif ch == ">":
            angles -= 1
        elif ch == "," and parentheses == brackets == braces == angles == 0:
            parts.append(text[start:index])
            start = index + 1
        index += 1

    parts.append(text[start:])
    return parts


def find_matching_parenthesis(text: str, open_index: int) -> int:
    depth = 0
    index = open_index
    while index < len(text):
        ch = text[index]
        if ch in ('"', "'") or text.startswith('@"', index):
            index = skip_string_or_char(text, index)
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    raise TransformError("constructor parameter list is not closed")


def parameter_name(parameter: str) -> str:
    before_default = parameter.split("=", 1)[0].strip()
    match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*$", before_default)
    if not match:
        raise TransformError(f"cannot parse constructor parameter: {parameter}")
    return match.group(1).lstrip("@")


def transform_body(lines: List[str], rule: ParameterRule, class_name: str) -> List[str]:
    output = []
    assignment_found = False
    index = 0
    assignment_pattern = re.compile(
        r"^(?P<indent>\s*)this\."
        + re.escape(rule.property_name)
        + r"\s*=\s*"
        + re.escape(rule.name)
        + r"\s*(?:\?\?\s*[^;]+)?;\s*$"
    )

    while index < len(lines):
        stripped = lines[index].strip()
        if (
            stripped == f'// to ensure "{rule.name}" is required (not null)'
            and index + 4 < len(lines)
            and lines[index + 1].strip() == f"if ({rule.name} == null)"
            and lines[index + 2].strip() == "{"
            and lines[index + 3].strip().startswith("throw new ArgumentNullException(")
            and lines[index + 4].strip() == "}"
        ):
            index += 5
            continue

        assignment = assignment_pattern.match(lines[index].rstrip("\r\n"))
        if assignment:
            assignment_found = True
            if rule.replacement is not None:
                output.append(
                    f"{assignment.group('indent')}this.{rule.property_name} = {rule.replacement};\n"
                )
            index += 1
            continue

        output.append(lines[index])
        index += 1

    if not assignment_found:
        raise TransformError(
            f"{class_name}: assignment for constructor parameter {rule.name} was not found"
        )
    return output


def transform_model(
    source: str, class_name: str, rules: Sequence[ParameterRule]
) -> Tuple[str, List[str], List[str]]:
    constructor_pattern = re.compile(
        r"^(?P<indent>[ \t]*)public\s+" + re.escape(class_name) + r"\s*\(",
        re.MULTILINE,
    )
    constructor_match = constructor_pattern.search(source)
    if not constructor_match:
        raise TransformError(f"{class_name}: public constructor was not found")

    lines = source.splitlines(keepends=True)
    constructor_index = source[: constructor_match.start()].count("\n")
    original_line = lines[constructor_index]
    line_body = original_line.rstrip("\r\n")
    line_ending = original_line[len(line_body):]
    open_index = constructor_match.end() - constructor_match.start() - 1
    close_index = find_matching_parenthesis(line_body, open_index)
    parameters = [part.strip() for part in split_top_level_commas(line_body[open_index + 1 : close_index])]
    names = [parameter_name(part) for part in parameters]
    rules_by_name: Dict[str, ParameterRule] = {rule.name: rule for rule in rules}
    present_names = [name for name in names if name in rules_by_name]
    if not present_names:
        return source, [], [rule.name for rule in rules]

    remaining = [part for name, part in zip(names, parameters) if name not in rules_by_name]
    lines[constructor_index] = (
        line_body[: open_index + 1] + ", ".join(remaining) + line_body[close_index:] + line_ending
    )

    body_open_index = constructor_index + 1
    indent = constructor_match.group("indent")
    if body_open_index >= len(lines) or lines[body_open_index] != indent + "{" + line_ending:
        raise TransformError(f"{class_name}: constructor body does not use the generated format")

    body_close_index = None
    for index in range(body_open_index + 1, len(lines)):
        if lines[index] == indent + "}" + line_ending:
            body_close_index = index
            break
    if body_close_index is None:
        raise TransformError(f"{class_name}: constructor body closing brace was not found")

    body = lines[body_open_index + 1 : body_close_index]
    for name in present_names:
        body = transform_body(body, rules_by_name[name], class_name)

    for name in present_names:
        if re.search(
            r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])",
            "".join(body),
        ):
            raise TransformError(f"{class_name}: constructor parameter {name} remains in the body")

    lines[body_open_index + 1 : body_close_index] = body

    parameter_documentation = re.compile(
        r"^\s*/// <param name=\"(" + "|".join(re.escape(name) for name in present_names) + r")\">.*</param>\s*$"
    )
    lines = [line for line in lines if not parameter_documentation.match(line.rstrip("\r\n"))]

    skipped = [rule.name for rule in rules if rule.name not in present_names]
    return "".join(lines), present_names, skipped


def apply_manifest(root: Path) -> List[Tuple[str, List[str], List[str]]]:
    manifest_path = root / "compatibility" / "model-constructors.json"
    results = []
    for model in load_manifest(manifest_path):
        path = root / model.file
        if not path.exists():
            results.append((model.file, [], [rule.name for rule in model.parameters]))
            continue
        try:
            source = path.read_text(encoding="utf-8")
            transformed, removed, skipped = transform_model(source, model.class_name, model.parameters)
            if transformed != source:
                path.write_text(transformed, encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise TransformError(f"failed to transform {path}: {exc}") from exc
        results.append((model.file, removed, skipped))
    return results


def main(argv: Sequence[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path.cwd().resolve()
    try:
        results = apply_manifest(root)
    except TransformError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for file, removed, skipped in results:
        if removed:
            print(f"{file}: froze constructor by removing {', '.join(removed)}")
        else:
            print(f"warning: {file}: no compatibility constructor parameters present")
        if skipped:
            print(f"{file}: skipped absent parameters {', '.join(skipped)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
