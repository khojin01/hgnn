import argparse
from pathlib import Path
from typing import Any

import torch


REQUIRED_KEYS = ["raw_text", "x", "category_names", "y", "hyperedge_index"]


def get_value(obj: Any, key: str) -> Any:
    if hasattr(obj, "keys"):
        return obj[key]
    return getattr(obj, key)


def has_key(obj: Any, key: str) -> bool:
    if hasattr(obj, "keys"):
        return key in obj
    return hasattr(obj, key)


def summarize_value(value: Any) -> str:
    if isinstance(value, torch.Tensor):
        return f"Tensor shape={tuple(value.shape)} dtype={value.dtype}"
    if isinstance(value, list):
        if not value:
            return "list len=0"
        first = value[0]
        if isinstance(first, str):
            preview = first[:60].replace("\n", " ")
            return f"list len={len(value)} sample='{preview}...'"
        return f"list len={len(value)} sample_type={type(first).__name__}"
    return type(value).__name__


def validate_file(path: Path) -> tuple[list[str], list[str]]:
    messages: list[str] = []
    issues: list[str] = []

    obj = torch.load(path, map_location="cpu", weights_only=False)
    messages.append(f"[FILE] {path.name}")

    for key in REQUIRED_KEYS:
        if not has_key(obj, key):
            issues.append(f"missing required key: {key}")
            continue
        value = get_value(obj, key)
        messages.append(f"  - {key}: {summarize_value(value)}")

    if issues:
        return messages, issues

    raw_text = get_value(obj, "raw_text")
    x = get_value(obj, "x")
    y = get_value(obj, "y")
    category_names = get_value(obj, "category_names")
    hyperedge_index = get_value(obj, "hyperedge_index")

    num_nodes_from_text = len(raw_text)
    num_nodes_from_x = len(x)
    num_nodes_from_y = len(y)

    if num_nodes_from_text != num_nodes_from_x:
        issues.append(
            f"raw_text/x length mismatch: {num_nodes_from_text} vs {num_nodes_from_x}"
        )
    if num_nodes_from_y != num_nodes_from_x:
        issues.append(f"y/x length mismatch: {num_nodes_from_y} vs {num_nodes_from_x}")

    if not isinstance(hyperedge_index, torch.Tensor):
        issues.append(f"hyperedge_index must be Tensor, got {type(hyperedge_index).__name__}")
    elif hyperedge_index.ndim != 2 or hyperedge_index.shape[0] != 2:
        issues.append(f"invalid hyperedge_index shape: {tuple(hyperedge_index.shape)}")
    elif hyperedge_index.numel() > 0:
        node_min = int(hyperedge_index[0].min().item())
        node_max = int(hyperedge_index[0].max().item())
        edge_min = int(hyperedge_index[1].min().item())
        edge_max = int(hyperedge_index[1].max().item())

        messages.append(f"  - node_index_range: {node_min}..{node_max}")
        messages.append(f"  - hyperedge_index_range: {edge_min}..{edge_max}")
        messages.append(f"  - num_classes: {len(category_names)}")

        if node_min < 0:
            issues.append(f"negative node index: {node_min}")
        if edge_min < 0:
            issues.append(f"negative hyperedge index: {edge_min}")
        if node_max >= num_nodes_from_x:
            issues.append(
                f"node index out of range: max={node_max}, num_nodes={num_nodes_from_x}"
            )

    if isinstance(y, torch.Tensor) and y.numel() > 0:
        y_min = int(y.min().item())
        y_max = int(y.max().item())
        messages.append(f"  - label_range: {y_min}..{y_max}")
        if y_min < 0:
            issues.append(f"negative label index: {y_min}")
        if y_max >= len(category_names):
            issues.append(
                f"label index out of range: max={y_max}, num_classes={len(category_names)}"
            )

    return messages, issues


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Directory containing .pt dataset files",
    )
    args = parser.parse_args()

    dataset_dir = args.dataset_dir.resolve()
    pt_files = sorted(dataset_dir.glob("*.pt"))

    if not pt_files:
        print(f"No .pt files found in {dataset_dir}")
        return

    total_issues = 0
    for pt_file in pt_files:
        try:
            messages, issues = validate_file(pt_file)
            for message in messages:
                print(message)
            if issues:
                total_issues += len(issues)
                for issue in issues:
                    print(f"  [ISSUE] {issue}")
            else:
                print("  [OK] structure looks valid")
        except Exception as exc:
            total_issues += 1
            print(f"[FILE] {pt_file.name}")
            print(f"  [ISSUE] failed to load/validate: {exc}")
        print()

    if total_issues == 0:
        print("All dataset files passed validation.")
    else:
        print(f"Validation finished with {total_issues} issue(s).")


if __name__ == "__main__":
    main()
